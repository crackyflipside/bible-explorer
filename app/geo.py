"""Bible Explorer map backend (owned by the map work; other modules only call the documented entry points).
- Read-only queries over data/geo.sqlite (built by ontology/geo_build.py; open data only) and, for links to the private ESV Study Bible
  map images, data-private/ontology-esv.sqlite (ids/titles only, shown on this PC only, never copied into geo.sqlite or exports).
- Tile proxy /geo/tile/<layer>/<z>/<x>/<y>: layers come only from app/geo_config.json (no user-supplied URLs). Only tiles the user
  actually views are fetched; layers with cache=true keep them in data-private/tile-cache.sqlite with a size cap (oldest-used dropped).
- Distances are computed here (haversine on the best sites), never by the language model.
Entry points: Geo.handle(handler, path, get) for HTTP; Geo.evidence_for(question, refs=None, context_ids=None) for the Ask AI."""
import json, math, re, sqlite3, threading, time, urllib.request, urllib.error, datetime
from pathlib import Path
import refs as REFS

TIERS = ('certain', 'probable', 'possible', 'unknown')
def hav(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    x = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371.0088 * math.asin(math.sqrt(min(1, x)))
def bearing(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1])); y = math.sin(lo2 - lo1) * math.cos(la2)
    x = math.cos(la1) * math.sin(la2) - math.sin(la1) * math.cos(la2) * math.cos(lo2 - lo1); d = (math.degrees(math.atan2(y, x)) + 360) % 360
    return ['north', 'north-east', 'east', 'south-east', 'south', 'south-west', 'west', 'north-west'][int((d + 22.5) // 45) % 8]
def merc(lat, lon):
    x = lon * 20037508.34 / 180; y = math.log(math.tan((90 + lat) * math.pi / 360)) * 20037508.34 / math.pi; return x, y
def tile_bbox(z, x, y):
    n = 2 ** z; lon0 = x / n * 360 - 180; lon1 = (x + 1) / n * 360 - 180
    lat0 = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (y + 1) / n)))); lat1 = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n))))
    (x0, y0), (x1, y1) = merc(lat0, lon0), merc(lat1, lon1); return x0, y0, x1, y1

class TileCache:
    def __init__(self, path, max_mb):
        self.path = Path(path); self.max = int(max_mb) * 1024 * 1024; self.lock = threading.Lock(); self._db = None; self.size = None
    def db(self):
        if self._db is None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._db = sqlite3.connect(str(self.path), check_same_thread=False, timeout=10)
            self._db.execute('create table if not exists tile(k text primary key, data blob, ctype text, fetched real, used real, n integer)')
            self._db.execute('create index if not exists tile_used on tile(used)')
        return self._db
    def get(self, k):
        with self.lock:
            r = self.db().execute('select data, ctype from tile where k=?', (k,)).fetchone()
            if r: self.db().execute('update tile set used=? where k=?', (time.time(), k)); self.db().commit()
            return r
    def put(self, k, data, ctype):
        with self.lock:
            d = self.db(); d.execute('insert or replace into tile values (?,?,?,?,?,?)', (k, data, ctype, time.time(), time.time(), len(data)))
            if self.size is None: self.size = d.execute('select coalesce(sum(n),0) from tile').fetchone()[0]
            else: self.size += len(data)
            if self.size > self.max:                      # drop the least recently used tenth
                tot = 0; cut = []
                for kk, n in d.execute('select k, n from tile order by used limit 5000'):
                    cut.append((kk,)); tot += n
                    if tot > self.max // 10: break
                d.executemany('delete from tile where k=?', cut); self.size -= tot
            d.commit()
    def stats(self):
        try:
            with self.lock: n, s = self.db().execute('select count(*), coalesce(sum(n),0) from tile').fetchone()
            return {'tiles': n, 'mb': round(s / 1048576, 1), 'cap_mb': self.max // 1048576}
        except Exception as ex: return {'error': type(ex).__name__}

class Geo:
    def __init__(self, geo_db, cfg_path, private_dir, store, onto_esv_db=None):
        self.path = Path(geo_db); self.cfg = json.loads(Path(cfg_path).read_text(encoding='utf-8')); self.store = store
        self.onto_esv = Path(onto_esv_db) if onto_esv_db else None; self.local = threading.local(); self.sig = None
        tc = self.cfg.get('tile_cache') or {}
        self.cache = TileCache(Path(private_dir) / tc.get('file', 'tile-cache.sqlite'), tc.get('max_mb', 400))
        self.sem = threading.Semaphore(int(tc.get('max_parallel', 4))); self.offline_until = 0.0; self.layers = {}
        for L in (self.cfg.get('bases') or []) + (self.cfg.get('overlays') or []) + ([self.cfg['elevation']] if self.cfg.get('elevation') else []):
            if L.get('enabled', True) and L.get('type') != 'offline': self.layers[L['id']] = L
        self._names = None
    # ---------- db ----------
    def available(self): return self.path.exists()
    def db(self):
        st = self.path.stat(); sig = (st.st_size, st.st_mtime)
        c = getattr(self.local, 'c', None)
        if c is None or getattr(self.local, 'sig', None) != sig:       # reopen when geo.sqlite is replaced (same swap rule as store.py)
            c = sqlite3.connect('file:%s?mode=ro' % self.path, uri=True, check_same_thread=False); c.row_factory = sqlite3.Row
            self.local.c, self.local.sig = c, sig; self._names = None
        return c
    def q(self, sql, *a): return [dict(r) for r in self.db().execute(sql, a)]
    def esv_media(self, pid):
        """Private: ESV Study Bible map images that depict this place (ids + titles only; the images stay in the private gallery)."""
        if not self.onto_esv or not self.onto_esv.exists(): return []
        try:
            c = sqlite3.connect('file:%s?mode=ro' % self.onto_esv, uri=True)
            rows = c.execute("select o.id, o.label, o.subtype from edge e join object o on o.id=e.src where e.rel='depicts' and e.dst=? and o.type='Media' order by o.id limit 24", (pid,)).fetchall()
            c.close()
            out = []
            for i, l, k in rows:   # BE-8: say whether an image file exists, else give the chart's table text
                img, tt = None, None
                try:
                    x = self.store.q("select image, table_text from esv.media where id=?", i)
                    if x: img, tt = x[0]['image'], x[0]['table_text']
                except Exception: pass
                out.append({'id': i, 'title': l, 'kind': k, 'has_image': bool(img), 'table_text': (tt or '')[:4000] if not img else None})
            return out
        except Exception: return []
    def place_study(self, pid, limit=40):
        """BE-8: private ESV Study Bible material tied to a place: study notes that mention it (ontology-esv 'mentions' edges),
        articles whose text names it, and maps/images that depict it. Local only; nothing leaves this PC."""
        out = {'id': pid, 'available': False, 'notes': [], 'articles': [], 'media': self.esv_media(pid)}
        r = self.q('select label from place where id=?', pid) if pid.startswith('place:') else []
        label = r[0]['label'] if r else None
        if not label:   # BE-8: people and groups too (reference reader Study Bible tab)
            for get in (self._onto, lambda: sqlite3.connect('file:%s?mode=ro' % self.onto_esv, uri=True) if self.onto_esv and self.onto_esv.exists() else None):
                try:
                    c = get()
                    if c is None: continue
                    x = c.execute('select label from object where id=?', (pid,)).fetchone()
                    if x: label = x[0]; break
                except Exception: pass
        label = label or pid.split(':', 1)[-1].replace('-', ' ').title()
        out['label'] = label
        if not self.store.has_esv(): return out
        out['available'] = True
        note_ids = []
        if self.onto_esv and self.onto_esv.exists():
            try:
                c = sqlite3.connect('file:%s?mode=ro' % self.onto_esv, uri=True)
                note_ids = [x[0] for x in c.execute("select distinct e.src from edge e join object o on o.id=e.src where e.rel='mentions' and e.dst=? and o.type='StudyNote'", (pid,))]
                c.close()
            except Exception: note_ids = []
        if note_ids:
            ph = ','.join('?' * len(note_ids))
            rows = self.store.q("""select n.id, n.start_osis, n.end_osis, case n.kind when 'study' then 'study-note' when 'outline' then 'outline-' || coalesce(n.level, 1) else n.kind end kind, n.title, n.text
                                   from esv.study_note n where n.id in (%s)""" % ph, *note_ids)
            vs = [x['osis'] for x in self.q('select osis from place_verse where place_id=?', pid)] if pid.startswith('place:') else []
            vset = set(vs)
            for n in rows:
                n['range'] = REFS.span_label(n['start_osis'], n['end_osis'])
                n['covers_place_verse'] = n['start_osis'] in vset
            rows.sort(key=lambda n: (not n['covers_place_verse'], n['kind'].startswith('outline'), n['start_osis']))
            out['notes'] = rows[:limit]; out['notes_total'] = len(rows)
        name = re.sub(r'\s*\(.*\)\s*$', '', label).strip()
        try:
            arts = self.store.article_search(name, 15) if name else []
        except Exception: arts = []
        out['articles'] = [{'id': a.get('article_id') or a['id'], 'section_id': a['id'], 'title': a['title'], 'snip': a.get('snip')} for a in arts]
        out['label_searched'] = name
        return out
    # ---------- queries ----------
    PCOLS = 'id,label,kind,feature_type,lat,lon,tier,score,precision_m,modern_name,disputed,n_candidates,mentions,note,coord_source_id,coord_method'
    def meta(self):
        m = {r['k']: r['v'] for r in self.q('select k, v from meta')}
        cfg = {k: v for k, v in self.cfg.items() if k not in ('user_agent',)}
        cfg['bases'] = [b for b in self.cfg['bases'] if b.get('enabled', True)]; cfg['overlays'] = [o for o in self.cfg['overlays'] if o.get('enabled', True)]
        for L in cfg['bases'] + cfg['overlays'] + [cfg['elevation']]: L = L; L.pop('url', None) if False else None
        return {'available': True, 'version': m.get('version'), 'built_at': m.get('built_at'), 'tier_rules': m.get('tier_rules'), 'coverage': json.loads(m.get('coverage') or '{}'),
                'sources': self.q('select * from source'), 'config': cfg, 'tile_cache': self.cache.stats(), 'offline': time.time() < self.offline_until,
                'journeys': [{'id': j['id'], 'label': j['label'], 'color': j['color']} for j in self.q('select id,label,color from journey')]}
    def all_places(self):
        return self.q('select %s from place order by mentions desc' % self.PCOLS)
    def chapter_ids(self, ref):
        ids = self.store.resolve(ref); return ids
    def places_for(self, ref=None, names=None, book=None, era=None, person=None, q=None, limit=400):
        where, args, counts = [], [], None
        if ref:
            ids = self.store.resolve(ref)[:2000]
            if not ids: return []
            rows = self.q('select place_id, count(*) n, min(chapter*1000+verse) f from place_verse where osis in (%s) group by place_id' % ','.join('?' * len(ids)), *ids)
            counts = {r['place_id']: (r['n'], r['f']) for r in rows}
        elif book or era:
            spans = [(book, 1, 999)] if book else [tuple(s) for s in (self.cfg.get('eras', {}).get(era) or {}).get('spans', [])]
            counts = {}
            for b, c0, c1 in spans:
                for r in self.q('select place_id, count(*) n from place_verse where book=? and chapter between ? and ? group by place_id', b, c0, c1):
                    counts[r['place_id']] = (counts.get(r['place_id'], (0, 0))[0] + r['n'], 0)
        if person:
            vs = [r[0][6:] for r in self._onto().execute("select dst from edge where rel='occurs_in' and src=?", (person,))]
            links = {r['place_id'] for r in self.q('select place_id from place_link where other_id=?', person)}
            pc = {}
            for i in range(0, len(vs), 800):
                ch = vs[i:i + 800]
                for r in self.q('select place_id, count(*) n from place_verse where osis in (%s) group by place_id' % ','.join('?' * len(ch)), *ch): pc[r['place_id']] = pc.get(r['place_id'], 0) + r['n']
            for l in links: pc[l] = pc.get(l, 0) + 1
            counts = {k: (v, 0) for k, v in pc.items() if counts is None or k in counts}
        if names:
            ids = set()
            for n in names:
                ids |= self.resolve_name(n)
            counts = {i: (1, 0) for i in ids} if counts is None else {i: v for i, v in counts.items() if i in ids}
        if q:
            ql = '%' + q.strip().lower() + '%'
            rows = self.q('select id from place where lower(label) like ? or lower(modern_name) like ? or id like ? limit 200', ql, ql, '%' + q.strip().lower().replace(' ', '-') + '%')
            counts = {r['id']: (1, 0) for r in rows} if counts is None else {k: v for k, v in counts.items() if k in {r['id'] for r in rows}}
        if counts is None: return self.all_places()[:limit]
        if not counts: return []
        ids = list(counts)[:3000]; out = []
        for i in range(0, len(ids), 800):
            ch = ids[i:i + 800]; out += self.q('select %s from place where id in (%s)' % (self.PCOLS, ','.join('?' * len(ch))), *ch)
        for p in out: p['here'], p['first'] = counts[p['id']]
        out.sort(key=lambda p: (p['first'] or 0, -p['here'])) if ref else out.sort(key=lambda p: -p['here'])
        return out[:limit]
    def _onto(self):
        c = getattr(self.local, 'onto', None)
        if c is None:
            c = sqlite3.connect('file:%s?mode=ro' % (self.path.parent / 'ontology.sqlite'), uri=True, check_same_thread=False); self.local.onto = c
        return c
    def names_index(self):
        if self._names is None:
            idx = {}
            for r in self.db().execute('select id, label, mentions from place'):
                k = re.sub(r'\s+\d+$', '', r['label']).lower(); idx.setdefault(k, []).append((r['mentions'] or 0, r['id']))
            try:
                for i, n in self._onto().execute("select object_id, name from alias where object_id like 'place:%'"): idx.setdefault(n.lower(), []).append((0, i))
            except Exception: pass
            self._names = {k: [i for _, i in sorted(v, reverse=True)] for k, v in idx.items()}
        return self._names
    def resolve_name(self, n):
        n = (n or '').strip().lower(); ix = self.names_index()
        if n in ix: return set(ix[n][:3])
        if n.startswith('place:'): return {n}
        return set(ix.get(re.sub(r'^(the |mount |city of )', '', n), [])[:3])
    def place(self, pid, verse_limit=80):
        r = self.q('select * from place where id=?', pid)
        if not r: return None
        p = r[0]
        p['candidates'] = self.q('select * from candidate where place_id=? order by rank', pid)
        for c in p['candidates']: c['votes'] = json.loads(c['votes']) if c['votes'] else None
        p['geometry'] = [dict(g, geojson=json.loads(g['geojson'])) for g in self.q('select * from geometry where place_id=?', pid)]
        vs = [x['osis'] for x in self.q('select osis from place_verse where place_id=? order by ord', pid)]
        p['verse_count'] = len(vs)
        pt = self.store.preferred_texts(vs[:verse_limit]) if vs else {}      # BE-8: ESV, KJV only where ESV is missing
        p['verses'] = [{'osis': o, 'label': REFS.label(o), 'text': pt[o][0][:220] if o in pt else '', 'translation': pt[o][1] if o in pt else ''} for o in vs[:verse_limit]]
        p['verse_translation'] = '+'.join(dict.fromkeys(v['translation'] for v in p['verses'] if v['translation'])) or ('ESV' if self.store.has_esv() else 'KJV')
        p['people'] = self.q("select other_id id, label, rel, n from place_link where place_id=? and other_type='Person' order by n desc limit 40", pid)
        p['events'] = self.q("select other_id id, label, sort from place_link where place_id=? and other_type='Event' order by sort limit 40", pid)
        p['esv_media'] = self.esv_media(pid)
        p['journeys'] = [j['id'] for j in self.q('select id, stops from journey') if pid in j['stops']]
        p['sources'] = {s['id']: s for s in self.q('select id,name,license,attribution from source')}
        return p
    def journeys(self, person=None):
        out = []
        for j in self.q('select * from journey'):
            j['stops'] = json.loads(j['stops'])
            if person and j['person'] != person: continue
            pts = [(s['lat'], s['lon']) for s in j['stops'] if s['lat'] is not None]
            j['km'] = round(sum(hav(pts[i], pts[i + 1]) for i in range(len(pts) - 1)), 1); out.append(j)
        return out
    def geometry(self, ids=None, kind=None):
        if ids: return [dict(g, geojson=json.loads(g['geojson'])) for g in self.q('select place_id, role, geojson, source_id, method, note from geometry where place_id in (%s)' % ','.join('?' * len(ids)), *ids)]
        return [dict(g, geojson=json.loads(g['geojson'])) for g in self.q("select g.place_id, g.role, g.geojson, g.source_id, g.method, g.note from geometry g")]
    def basemap(self): return {r['layer']: json.loads(r['geojson']) for r in self.q('select layer, geojson from basemap')}
    def distance(self, a, b):
        A = self.best(a); B = self.best(b)
        if not A or not B: raise ValueError('Unknown place.')
        return self._dist(A, B)
    def best(self, name_or_id):
        ids = [name_or_id] if str(name_or_id).startswith('place:') else sorted(self.resolve_name(name_or_id))
        rows = [r for r in (self.q('select %s from place where id=?' % self.PCOLS, i)[0] for i in ids if self.q('select 1 from place where id=?', i)) if r['lat'] is not None]
        return max(rows, key=lambda r: r['mentions'] or 0) if rows else None
    def _dist(self, A, B):
        km = hav((A['lat'], A['lon']), (B['lat'], B['lon']))
        alts = []
        for P in (A, B):
            if P['disputed']:
                for c in self.q('select label, lat, lon, attribution from candidate where place_id=? and is_best=0 and lat is not null order by rank limit 3', P['id']):
                    O = B if P is A else A; alts.append({'place': P['label'], 'site': c['label'], 'km': round(hav((c['lat'], c['lon']), (O['lat'], O['lon'])), 1)})
        return {'a': A['label'], 'a_id': A['id'], 'b': B['label'], 'b_id': B['id'], 'km': round(km, 1), 'mi': round(km * 0.621371, 1), 'direction': bearing((A['lat'], A['lon']), (B['lat'], B['lon'])),
                'tiers': [A['tier'], B['tier']], 'alternates': alts, 'method': 'straight-line (great-circle) distance between the best sites in geo.sqlite; road distance is longer'}
    # ---------- AI evidence (documented entry point for the Ask planner) ----------
    MAP_WORDS = re.compile(r'\b(where|wh?ere\'?s|route|routes|road|journey|journeys|travel+ed|travel|went|go|going|walk|walked|sail|sailed|voyage|shipwreck\w*|wreck\w*|distance|far|miles?|km|kilomet|map|maps|region|located|location|near|north|south|east|west|border|between|from|to|city|town|mountain|mount|river|sea|lake|valley|land of|crossing)\b', re.I)
    JOURNEY_KEYS = [(re.compile(r'\babra(ha)?m\b', re.I), ['journey:abraham']), (re.compile(r'\bexodus|wilderness|moses|israelites\b', re.I), ['journey:exodus']),
                    (re.compile(r'\bpaul|saul of tarsus\b', re.I), ['journey:paul-1', 'journey:paul-2', 'journey:paul-3', 'journey:paul-rome'])]
    STOPW = {'god', 'lord', 'jesus', 'christ', 'israel', 'the', 'a', 'he', 'his', 'man', 'king', 'son', 'sons', 'people', 'land', 'city', 'sea', 'way', 'house', 'mount', 'holy', 'most', 'paul', 'abraham', 'moses', 'david', 'peter', 'john', 'mary', 'one', 'heaven'}
    def evidence_for(self, question, refs=None, context_ids=None, max_places=8):
        """Map facts for the Ask AI. Returns None when the question is not map-related; otherwise
        {'facts': [lines for the model], 'verses': [osis to add to Sources so the facts can be cited], 'card': {...map card for the UI...}}.
        Every number in 'facts' is computed here from geo.sqlite (never by the model). refs: optional osis ids from the planner;
        context_ids: the open chapter's osis ids (used only when the question names no place)."""
        if not self.available(): return None
        qn = question or ''
        mapq = bool(self.MAP_WORDS.search(qn)); found = []
        ix = self.names_index()
        for m in re.finditer(r"\b([A-Z][a-z'\-]+(?:[ \-][A-Z][a-z'\-]+)?)\b", qn):
            w = m.group(1).replace("'s", '')
            for cand in (w, w.split()[0]):
                if cand.lower() in self.STOPW: continue
                if cand.lower() in ix and cand not in found: found.append(cand); break
        jids = []
        if re.search(r'\b(journey|journeys|travel+ed|travels?|route|went|go|voyage|sail\w*|wander\w*|stations?|shipwreck\w*|wreck\w*)\b', qn, re.I):
            for rx, ids in self.JOURNEY_KEYS:
                if rx.search(qn): jids += ids
            if re.search(r'\b(shipwreck\w*|wreck\w*|malta|rome)\b', qn, re.I) and 'journey:paul-1' in jids: jids = ['journey:paul-rome']
        if not (mapq and (found or jids)) and not (found and re.search(r'\bwhere|how far|distance|map\b', qn, re.I)):
            return None
        places = []
        for n in found:
            b = self.best(n)
            if b and b['id'] not in [p['id'] for p in places]: places.append(b)
            elif not b:
                for i in self.resolve_name(n):
                    r = self.q('select %s from place where id=?' % self.PCOLS, i)
                    if r: places.append(r[0]); break
        journeys = [j for j in self.journeys() if j['id'] in jids]
        facts, verses = [], []
        def vref(pid, k=2):
            vs = [r['osis'] for r in self.q('select osis from place_verse where place_id=? order by ord limit ?', pid, k)]
            for o in vs:
                if o not in verses: verses.append(o)
            return vs
        for p in places[:max_places]:
            vs = vref(p['id'])
            cite = ', '.join('[%s]' % REFS.label(o) for o in vs)
            if p['lat'] is None:
                facts.append('PLACE %s: location unknown in the data (%s). Named in %s.' % (p['label'], p['note'] or 'no coordinates', cite)); continue
            line = 'PLACE %s: best site %s at %.4f N, %.4f E; confidence %s%s. Named in %s.' % (p['label'], p['modern_name'] or p['label'], p['lat'], p['lon'], p['tier'],
                    ' (OpenBible.info score %s)' % p['score'] if p['score'] else '', cite)
            if p['disputed']:
                alts = self.q('select label, attribution from candidate where place_id=? and is_best=0 and lat is not null order by score desc limit 3', p['id'])
                line += ' DISPUTED; other proposed sites: ' + '; '.join('%s (%s)' % (a['label'], a['attribution'].split(' · ')[0][:110]) for a in alts) + '.'
            facts.append(line)
        dists = []
        if re.search(r'\bhow far|distance|miles?|km|kilomet', qn, re.I) and len([p for p in places if p['lat'] is not None]) >= 2:
            L = [p for p in places if p['lat'] is not None]
            for i in range(len(L) - 1):
                d = self._dist(L[i], L[i + 1]); dists.append(d)
                facts.append('DISTANCE %s to %s: %.1f km (%.1f miles) in a straight line, %s (computed by the app from the best sites; actual roads were longer).%s' % (
                    d['a'], d['b'], d['km'], d['mi'], d['direction'], (' If a disputed site is used instead: ' + '; '.join('%s at %s: %.1f km' % (x['place'], x['site'], x['km']) for x in d['alternates'][:3]) + '.') if d['alternates'] else ''))
        for j in journeys:
            stops = [s for s in j['stops'] if s['lat'] is not None]
            for s in stops:
                if s['ref'] not in verses: verses.append(s['ref'])
            note = (j.get('note') or '').split('Straight lines')[0].strip()
            facts.append('JOURNEY %s (a reconstruction; straight lines between stops, about %.0f km): %s.%s' % (j['label'], j['km'], ' -> '.join('%s [%s]' % (s['label'], REFS.label(s['ref'])) for s in stops[:24]) + (' ...' if len(stops) > 24 else ''), (' Note: ' + note) if note else ''))
        if not facts: return None
        card = {'places': [{k: p[k] for k in ('id', 'label', 'lat', 'lon', 'tier', 'disputed', 'modern_name')} for p in places[:max_places]],
                'journeys': [{'id': j['id'], 'label': j['label'], 'color': j['color'], 'km': j['km'], 'stops': [{k: s[k] for k in ('place', 'label', 'lat', 'lon', 'ref', 'tier')} for s in j['stops']]} for j in journeys],
                'distances': dists, 'label': 'Map data: OpenBible.info (CC BY 4.0), Theographic (CC BY-SA 4.0), Pleiades (CC BY 3.0); distances computed by the app. Journey lines are reconstructions.'}
        return {'facts': facts, 'verses': verses[:24], 'card': card}
    # ---------- tile proxy ----------
    def tile_url(self, L, z, x, y, t=None):
        tp = L['type']
        if tp in ('xyz', 'terrarium', 'arcgis_tile'): return L['url'].replace('{z}', str(z)).replace('{x}', str(x)).replace('{y}', str(y)).replace('{s}', (L.get('subdomains') or 'a')[0])
        if tp == 'gibs':
            d = t if t and re.fullmatch(r'\d{4}-\d{2}-\d{2}', t) else (datetime.date.today() - datetime.timedelta(days=2)).isoformat()
            return L['url'].replace('{time}', d).replace('{z}', str(z)).replace('{x}', str(x)).replace('{y}', str(y))
        x0, y0, x1, y1 = tile_bbox(z, x, y)
        if tp == 'wms':
            return '%s?SERVICE=WMS&REQUEST=GetMap&VERSION=%s&LAYERS=%s&STYLES=&FORMAT=%s&CRS=EPSG:3857&WIDTH=256&HEIGHT=256&BBOX=%.1f,%.1f,%.1f,%.1f%s' % (
                L['url'], L.get('version', '1.3.0'), L['layers'], L.get('format', 'image/png'), x0, y0, x1, y1, '&TRANSPARENT=TRUE' if L.get('transparent') else '')
        if tp == 'arcgis_export':
            return '%s?bbox=%.1f,%.1f,%.1f,%.1f&bboxSR=3857&imageSR=3857&size=256,256&format=%s%s&f=image' % (L['url'], x0, y0, x1, y1, L.get('format', 'png'), '&transparent=true' if L.get('transparent') else '')
        raise ValueError('unknown layer type')
    def tile(self, lid, z, x, y, t=None):
        L = self.layers.get(lid)
        if not L: return None
        if not (0 <= z <= int(L.get('max_zoom', 18)) and 0 <= x < 2 ** z and 0 <= y < 2 ** z): return None
        key = '%s/%d/%d/%d%s' % (lid, z, x, y, '/' + t if L['type'] == 'gibs' and t else '')
        if L.get('cache'):
            hit = self.cache.get(key)
            if hit: return hit[0], hit[1], 'cache'
        if time.time() < self.offline_until: return None
        url = self.tile_url(L, z, x, y, t)
        tc = self.cfg.get('tile_cache') or {}
        with self.sem:
            try:
                req = urllib.request.Request(url, headers={'User-Agent': self.cfg.get('user_agent', 'BibleExplorer')})
                with urllib.request.urlopen(req, timeout=float(tc.get('timeout_s', 8))) as r:
                    data = r.read(4 * 1024 * 1024); ct = r.headers.get('Content-Type', 'image/png').split(';')[0]
            except urllib.error.HTTPError: return None
            except Exception: self.offline_until = time.time() + float(tc.get('offline_backoff_s', 30)); return None
        if not ct.startswith('image/'): return None
        if L.get('cache'): self.cache.put(key, data, ct)
        return data, ct, 'net'
    # ---------- HTTP ----------
    def handle(self, h, p, g):
        if p.startswith('/geo/tile/'):
            m = re.fullmatch(r'/geo/tile/([a-z0-9_]+)/(\d+)/(\d+)/(\d+)(?:\.\w+)?', p)
            if not m: return h.out(404, {'error': 'bad tile path'})
            r = self.tile(m.group(1), int(m.group(2)), int(m.group(3)), int(m.group(4)), g('t'))
            if not r: return h.out(404, {'error': 'tile unavailable'})
            return h.out(200, r[0], r[1], api=False, extra=(('X-Tile-Source', r[2]),))
        if not self.available(): return h.out(200, {'available': False, 'error': 'data/geo.sqlite is missing; run python3 ontology/geo_build.py'})
        if p == '/api/geo/meta': return h.out(200, self.meta())
        if p == '/api/geo/basemap': return h.out(200, self.basemap())
        if p == '/api/geo/places':
            names = [n for n in (g('names') or '').split(',') if n.strip()] or None
            return h.out(200, {'places': self.places_for(g('ref'), names, g('book'), g('era'), g('person'), g('q'), min(int(g('limit', 2000)), 2000)), 'tiers': TIERS})
        if p == '/api/geo/place':
            r = self.place(g('id', '')); return h.out(200 if r else 404, r or {'error': 'unknown place'})
        if p == '/api/geo/journeys': return h.out(200, {'journeys': self.journeys(g('person')), 'label': 'Reconstructions: stops chosen from the cited verses; straight lines are a sketch, not the real route.'})
        if p == '/api/geo/place-study': return h.out(200, self.place_study(g('id', '')))   # BE-8: private Study Bible notes/articles/media for a place
        if p == '/api/geo/geometry':
            ids = [i for i in (g('ids') or '').split(',') if i][:200]; return h.out(200, {'geometry': self.geometry(ids or None)})
        if p == '/api/geo/distance': return h.out(200, self.distance(g('a', ''), g('b', '')))
        if p == '/api/geo/people':
            ql = '%' + (g('q') or '').strip().lower() + '%'
            rows = self._onto().execute("select o.id, o.label from object o where o.type='Person' and lower(o.label) like ? limit 40", (ql,)).fetchall()
            n = {r['other_id']: r['n'] for r in self.q("select other_id, sum(n) n from place_link where other_type='Person' group by other_id")}
            return h.out(200, {'people': sorted([{'id': i, 'label': l, 'n': n.get(i, 0)} for i, l in rows], key=lambda x: -x['n'])[:20]})
        if p == '/api/geo/evidence': return h.out(200, self.evidence_for(g('q', ''), None, None) or {'map_related': False})
        return h.out(404, {'error': 'unknown geo api'})
