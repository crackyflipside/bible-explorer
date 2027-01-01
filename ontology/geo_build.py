#!/usr/bin/env python3
"""Build data/geo.sqlite: reconciled geolocation for every ontology Place, alternates, areas/lines, journeys and an
offline Natural Earth basemap. Open data only (no ESV material, so no private part is needed).
Inputs (pinned, see LICENSES.md and data-src/geo/SHA256SUMS):
  data/ontology.sqlite (places, occurs_in, events, people) - read only, never modified
  data-src/openbible-geocoding-<commit>.tar.gz (CC BY 4.0), data-src/geo/pleiades-places-*.csv.gz (CC BY 3.0),
  data-src/geo/ne_*.geojson (Natural Earth, public domain), ontology/geo/*.json (curated attributions, journeys, grok matches).
Run: python3 ontology/geo_build.py   (~20 s). Writes data/geo.sqlite atomically and ontology/geo/coverage.{json,md}."""
import csv, gzip, hashlib, io, json, math, os, re, sqlite3, sys, tarfile, time, collections
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / 'data-src'; GEO = ROOT / 'ontology' / 'geo'
OUT = ROOT / 'data' / 'geo.sqlite'
VERSION = 'geo-1.0.0'
OB_TGZ = SRC / 'openbible-geocoding-7eb18a5ee62f27b9b93bd6689ea272d76dd23b8f.tar.gz'
PLEI = SRC / 'geo' / 'pleiades-places-2026-12-08.csv.gz'
NE_COMMIT = 'ca96624a56bd078437bca8184e78163e5039ad19'
sys.path.insert(0, str(ROOT / 'app')); from books import BY_OSIS as _BY
BOOK_NO = {k: v[0] for k, v in _BY.items()}
BBOX = (-12.0, 5.0, 62.0, 50.0)       # lon0, lat0, lon1, lat1: Mediterranean + Ancient Near East

def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def strip(s): return re.sub(r'<[^>]+>', '', s or '').strip()
def hav(a, b):
    R = 6371.0; la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    x = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * R * math.asin(math.sqrt(min(1, x)))
def lonlat(s):
    if not s: return None
    lo, la = s.split(',')[:2]; return (round(float(la), 6), round(float(lo), 6))

def in_poly(ll, g):
    """True if (lon, lat) is inside a Polygon/MultiPolygon outer ring (ray casting)."""
    x, y = ll[0], ll[1]
    polys = [g['coordinates']] if g['type'] == 'Polygon' else g['coordinates']
    for poly in polys:
        ring, inside = poly[0], False
        for i in range(len(ring)):
            x1, y1 = ring[i][0], ring[i][1]; x2, y2 = ring[i - 1][0], ring[i - 1][1]
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / ((y2 - y1) or 1e-12) + x1: inside = not inside
        if inside: return True
    return False

# ---------- geometry simplification (Douglas-Peucker, pure Python) ----------
def dp(pts, tol):
    if len(pts) < 3: return pts
    keep = [False] * len(pts); keep[0] = keep[-1] = True; st = [(0, len(pts) - 1)]
    while st:
        i, j = st.pop(); ax, ay = pts[i]; bx, by = pts[j]; dx, dy = bx - ax, by - ay; L = dx * dx + dy * dy; best, bi = -1, -1
        for k in range(i + 1, j):
            px, py = pts[k]
            if L == 0: d = (px - ax) ** 2 + (py - ay) ** 2
            else:
                t = max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / L)); d = (px - ax - t * dx) ** 2 + (py - ay - t * dy) ** 2
            if d > best: best, bi = d, k
        if best > tol * tol: keep[bi] = True; st += [(i, bi), (bi, j)]
    return [p for p, k in zip(pts, keep) if k]
def simp_geom(g, tol, nd=4):
    t = g['type']; r = lambda ring: [[round(x, nd), round(y, nd)] for x, y in dp([tuple(p[:2]) for p in ring], tol)]
    if t == 'LineString': c = r(g['coordinates']); return {'type': t, 'coordinates': c} if len(c) >= 2 else None
    if t == 'MultiLineString': c = [x for x in (r(l) for l in g['coordinates']) if len(x) >= 2]; return {'type': t, 'coordinates': c} if c else None
    if t == 'Polygon': c = [x for x in (r(l) for l in g['coordinates']) if len(x) >= 4]; return {'type': t, 'coordinates': c} if c else None
    if t == 'MultiPolygon':
        c = [pp for pp in ([x for x in (r(l) for l in poly) if len(x) >= 4] for poly in g['coordinates']) if pp]; return {'type': t, 'coordinates': c} if c else None
    return None
def gbbox(g):
    xs, ys = [], []
    def walk(c):
        if not c: return
        if isinstance(c[0], (int, float)): xs.append(c[0]); ys.append(c[1])
        else:
            for k in c: walk(k)
    walk(g['coordinates']); return (min(xs), min(ys), max(xs), max(ys)) if xs else None
def inter(b, B=BBOX): return b and not (b[2] < B[0] or b[0] > B[2] or b[3] < B[1] or b[1] > B[3])

# ---------- tiers ----------
TIER_RULES = ('certain: OpenBible top score >= 500 and no rival above 20% of it; probable: top >= 250 and no rival above 60%; '
              'possible: any other located identification, a single-source Theographic point, or a Grok name match; unknown: no coordinates.')
def tier_from(s1, s2):
    if s1 >= 500 and s2 < 0.2 * s1: return 'certain'
    if s1 >= 250 and s2 < 0.6 * s1: return 'probable'
    return 'possible'
TIER_RADIUS = {'certain': 1500, 'probable': 4000, 'possible': 12000}
REGION_T = {'region', 'mountain range', 'natural area', 'people group', 'valley', 'mountain ridge', 'field'}
LINE_T = {'river', 'wadi', 'road'}
WATER_T = {'body of water'}

def main():
    t0 = time.time()
    onto = sqlite3.connect('file:%s?mode=ro' % (ROOT / 'data' / 'ontology.sqlite'), uri=True)
    # --- OpenBible geocoding ---
    names = {}
    with tarfile.open(OB_TGZ) as tf:           # one sequential pass (random access into a .tar.gz re-decompresses from the start)
        for m in tf:
            if not m.isfile(): continue
            k = Path(m.name).name if '/geometry/' in m.name else m.name.split('/', 1)[-1]
            if k.startswith('data/') or (k.endswith('.geojson') and k[0] == 'a' and '.' not in k[:-8]): names[k] = tf.extractfile(m).read()
    rd = lambda k: names[k]
    A = {}; 
    for l in rd('data/ancient.jsonl').decode().splitlines(): a = json.loads(l); A[a['id']] = a
    M = {json.loads(l)['id']: json.loads(l) for l in rd('data/modern.jsonl').decode().splitlines()}
    OBS = {json.loads(l)['id']: json.loads(l) for l in rd('data/source.jsonl').decode().splitlines()}
    # --- Pleiades ---
    P = {}
    with gzip.open(PLEI, 'rt', encoding='utf-8') as f:
        for r in csv.DictReader(f):
            pid = r['path'].rsplit('/', 1)[-1] if r.get('path') else r['id']
            if r.get('reprLat') and r.get('reprLong'):
                P[pid] = {'id': pid, 'title': r['title'], 'lat': float(r['reprLat']), 'lon': float(r['reprLong']), 'precision': r['locationPrecision'], 'types': r['featureTypes'], 'periods': r['timePeriodsKeys']}
    curated = json.loads((GEO / 'curated_attributions.json').read_text())
    gm_path = GEO / 'grok_matches.jsonl'
    grok = [json.loads(l) for l in gm_path.read_text().splitlines() if l.strip()] if gm_path.exists() else []
    grok_all = {g['place_id']: g for g in grok}; grok = {g['place_id']: g for g in grok if g.get('accept')}

    tmp = OUT.with_suffix('.tmp'); tmp.unlink(missing_ok=True); db = sqlite3.connect(tmp)
    db.executescript('''
    create table meta(k text primary key, v text);
    create table source(id text primary key, name text, license text, url text, about text, version text, file text, sha256 text, attribution text);
    create table place(id text primary key, label text, kind text, feature_type text, lat real, lon real, tier text, score integer, precision_m integer,
      modern_name text, disputed integer, n_candidates integer, ob_id text, pleiades_id text, pleiades_km real, theographic_km real, mentions integer, note text,
      coord_source_id text, coord_method text, tier_source_id text, tier_method text, modern_source_id text, confidence real, version text);
    create table candidate(id text primary key, place_id text, rank integer, label text, modern_name text, lat real, lon real, score integer, km_from_best real,
      is_best integer, attribution text, votes text, source_id text, method text, confidence real, version text, note text);
    create table geometry(place_id text, role text, geojson text, source_id text, method text, version text, note text);
    create table place_verse(place_id text, osis text, book text, chapter integer, verse integer, ord integer);
    create table place_link(place_id text, other_id text, other_type text, label text, rel text, n integer, ref text, sort text);
    create table journey(id text primary key, label text, person text, color text, stops text, note text, source_id text, method text, attribution text, version text);
    create table basemap(layer text primary key, geojson text, source_id text, note text);
    create table grok_match(place_id text, target text, target_id text, lat real, lon real, accepted integer, reason text, method text, version text);
    ''')
    # --- sources ---
    for r in onto.execute("select id,name,license,url,about,version,file,sha256,attribution from source where id in ('src:openbible-geo','src:theographic')"): db.execute('insert into source values (?,?,?,?,?,?,?,?,?)', r)
    ne_files = sorted((SRC / 'geo').glob('ne_*.geojson'))
    srcs = [
      ('src:pleiades', 'Pleiades gazetteer of ancient places (places CSV dump)', 'CC BY 3.0 (US)', 'https://atlantides.org/downloads/pleiades/dumps/pleiades-places-latest.csv.gz', 'https://pleiades.stoa.org', 'dump fetched 2026-12-08', PLEI.name, sha(PLEI), 'Pleiades: R. Bagnall et al. (eds.), Pleiades, https://pleiades.stoa.org, CC BY 3.0.'),
      ('src:natural-earth', 'Natural Earth vector data (land, coastline, rivers, lakes, countries, seas, regions)', 'Public domain', 'https://github.com/nvkelso/natural-earth-vector', 'https://www.naturalearthdata.com', 'commit ' + NE_COMMIT, ', '.join(f.name for f in ne_files), hashlib.sha256(b''.join(sha(f).encode() for f in ne_files)).hexdigest(), 'Made with Natural Earth. Free vector and raster map data @ naturalearthdata.com.'),
      ('src:geo-curated', 'Bible Explorer curated geo notes (attributions of disputed sites, journey stops)', 'project-internal', None, 'ontology/geo/*.json', VERSION, None, None, 'Curated by Grok from the verse text and general scholarly literature; interpretation, verify before quoting.'),
      ('src:geo-rules', 'Bible Explorer geo reconciliation rules', 'project-internal', None, 'ontology/geo_build.py', VERSION, None, None, TIER_RULES),
      ('src:grok-match', 'Grok name matching to gazetteer entries (no coordinates invented)', 'project-internal', None, 'ontology/geo/grok_matches.jsonl', VERSION, None, None, 'Grok matched a name to an existing gazetteer entry; the coordinates are the gazetteer\'s.')]
    db.executemany('insert into source values (?,?,?,?,?,?,?,?,?)', srcs)
    # --- ontology places ---
    mentions = dict(onto.execute("select src, count(distinct dst) from edge where rel='occurs_in' and src like 'place:%' group by src"))
    places = [(i, l, s, json.loads(p or '{}'), src) for i, l, s, p, src in onto.execute("select id,label,subtype,props,source_id from object where type='Place'")]
    rows, cands, geoms, gm_rows = [], [], [], []
    for pid, label, sub, props, psrc in places:
        ob = A.get((props.get('openbible') or {}).get('id'))
        tg = (float(props['latitude']), float(props['longitude'])) if props.get('latitude') and props.get('longitude') else None
        types = set(ob['types']) if ob else set()
        ft = (sub or '') or ','.join(sorted(types))
        lt = ft.lower()
        kind = 'water' if types & WATER_T or 'water' in lt and 'river' not in lt else 'line' if types & LINE_T or 'river' in lt else 'region' if types & REGION_T or 'region' in lt else 'point'
        C = []   # candidate dicts
        cur = curated.get(ob['friendly_id'], {}) if ob else {}
        if ob:
            for k, idf in enumerate(ob['identifications']):
                res = sorted(idf.get('resolutions') or [], key=lambda r: -(r.get('best_path_score') or 0))
                ll = lonlat(res[0].get('lonlat')) if res else None
                name = strip(idf.get('description')); modern = M.get(res[0].get('modern_basis_id')) if res else None
                tags = (idf.get('votes') or {}).get('tags') or {}
                bits = []
                for tg_, lab in (('authority_traditional', 'tradition before 1800'), ('authority_usually', 'scholars usually'), ('authority_scholar', 'one scholar'), ('authority_preserved', 'name preserved'), ('authority_old', 'formerly popular'), ('confidence_yes', 'certain'), ('confidence_likely', 'likely'), ('confidence_possible', 'possible'), ('confidence_unlikely', 'unlikely'), ('confidence_no', 'rejected')):
                    if tags.get(tg_): bits.append('%s ×%d' % (lab, tags[tg_]))
                att = 'OpenBible.info synthesis of %d source votes%s' % ((idf.get('score') or {}).get('vote_count') or 0, (': ' + ', '.join(bits)) if bits else '')
                if name in cur: att = cur[name] + ' · ' + att
                prec = ((modern or {}).get('precision') or {}).get('meters') or idf.get('geometry_radius_meters')
                C.append({'label': name, 'modern': (modern or {}).get('friendly_id') or name, 'll': ll, 'score': (idf.get('score') or {}).get('time_total') or 0,
                          'att': att, 'votes': tags, 'src': 'src:openbible-geo', 'method': 'open-data import' + (' + curated attribution' if name in cur else ''), 'prec': prec,
                          'note': ('; '.join(x for x in [idf.get('comment') or '', ('special: ' + json.dumps(idf['special'])) if idf.get('special') else ''] if x)) or None,
                          'modern_src': ((modern or {}).get('coordinates_source') or {}).get('type')})
        note = None; tier_m = 'rule'; coord_m = None; coord_src = None
        located = [c for c in C if c['ll']]
        best = max(located, key=lambda c: c['score']) if located else None
        if best is None and tg:
            best = {'label': 'Theographic placement', 'modern': props.get('comment') or label, 'll': tg, 'score': 0, 'att': 'Theographic Bible Metadata (Robert Rouse)', 'votes': {}, 'src': 'src:theographic', 'method': 'open-data import', 'prec': None, 'note': props.get('precision')}
            C.append(best)
        pl = None
        if ob:
            plid = ((ob.get('linked_data') or {}).get('s2428ed') or {}).get('id')
            if plid and str(plid).split('/')[-1] in P: pl = P[str(plid).split('/')[-1]]
        gmatch = grok.get(pid); pl_m = 'open-data link (OpenBible.info linked_data)'
        if gmatch and not pl and gmatch.get('role') == 'corroboration':
            pl = {'id': gmatch['target_id'], 'title': gmatch['target'], 'lat': gmatch['lat'], 'lon': gmatch['lon'], 'precision': 'see Pleiades'}; pl_m = 'grok_match'
        if best is None and gmatch and gmatch.get('role') == 'coordinates':
            best = {'label': gmatch['target'], 'modern': gmatch['target'], 'll': (gmatch['lat'], gmatch['lon']), 'score': 0, 'att': 'Grok name match to %s %s (%s)' % (gmatch['gazetteer'], gmatch['target_id'], gmatch['reason']), 'votes': {}, 'src': gmatch['source_id'], 'method': 'grok_match', 'prec': gmatch.get('precision_m'), 'note': gmatch.get('note')}
            C.append(best)
        g_ = grok_all.get(pid)
        if g_: gm_rows.append((pid, g_.get('target'), g_.get('target_id'), g_.get('lat'), g_.get('lon'), 1 if g_.get('accept') else 0, g_['reason'], 'grok_match', VERSION))
        # theographic / pleiades as attributed alternates when they disagree with the best site
        tg_km = pl_km = None
        if best and tg and best['src'] != 'src:theographic':
            tg_km = round(hav(best['ll'], tg), 2)
            if tg_km > 5: C.append({'label': 'Theographic placement', 'modern': props.get('comment') or label, 'll': tg, 'score': 0, 'att': 'Theographic Bible Metadata (Robert Rouse): its own placement, %.0f km from the best site' % tg_km, 'votes': {}, 'src': 'src:theographic', 'method': 'open-data import', 'prec': None, 'note': None})
        if best and pl:
            pl_km = round(hav(best['ll'], (pl['lat'], pl['lon'])), 2)
            if pl_km > 5 and kind == 'point': C.append({'label': 'Pleiades: ' + pl['title'], 'modern': pl['title'], 'll': (round(pl['lat'], 6), round(pl['lon'], 6)), 'score': 0, 'att': 'Pleiades gazetteer place %s (precision: %s), %s' % (pl['id'], pl['precision'], 'matched by Grok: ' + gmatch['reason'] if pl_m == 'grok_match' else 'linked by OpenBible.info'), 'votes': {}, 'src': 'src:pleiades', 'method': pl_m, 'prec': None, 'note': None})
        # tier
        special = (props.get('openbible') or {}).get('best_identification') or ''
        # an unlocated reading ("not a place", "unknown location", "not a proper name") that outscores every located site wins: do not map it
        unloc = [c for c in C if not c['ll'] and c['src'] == 'src:openbible-geo']
        top_unloc = max(unloc, key=lambda c: c['score']) if unloc else None
        if best is not None and best['src'] == 'src:openbible-geo' and top_unloc and top_unloc['score'] > best['score']:
            note = 'OpenBible.info sources mostly read this as: %s (score %d vs %d for the best located site %s); located sites kept as alternates' % (top_unloc['label'], top_unloc['score'], best['score'], best['label'])
            best['is_alt_only'] = True; best = None
        if best is None and note:
            tier = 'unknown'
        elif best is None:
            tier = 'unknown'; note = special or ('no coordinates in any source' + ('; ' + props['comment'] if props.get('comment') else ''))
        elif best['src'] == 'src:openbible-geo':
            s1 = best['score']; s2 = max([c['score'] for c in located if c is not best and hav(c['ll'], best['ll']) > 3] + [top_unloc['score'] if top_unloc else 0, 0])
            tier = tier_from(s1, s2); tier_m = 'rule (OpenBible score %d, top rival %d)' % (s1, s2)
        elif best['src'] == 'src:theographic':
            tier = 'probable' if pl_km is not None and pl_km < 5 else 'possible'; tier_m = 'rule (single source: Theographic%s)' % (', agrees with Pleiades' if tier == 'probable' else '')
        else: tier = 'possible'; tier_m = 'rule (grok_match)'
        if best: coord_m, coord_src = best['method'], best['src']
        rival = [c for c in located if best and c is not best and c['score'] >= max(80, 0.25 * best['score']) and hav(c['ll'], best['ll']) > 3]
        disputed = 1 if rival or (cur and len([c for c in C if c['label'] in cur and c['ll']]) >= 2) else 0
        # geometry (areas / lines) from OpenBible's per-place GeoJSON
        prec = best['prec'] if best else None
        if ob and ob.get('geojson_file') and ob['geojson_file'] in names and kind != 'point':
            try:
                gj = json.loads(rd(ob['geojson_file']))
                buf_keep = None   # buffer-style files (Point features 'm<id>.<radius>m' + one circle per candidate): pick the circle nearest the best site
                polys_ = [f2 for f2 in gj.get('features', []) if 'Polygon' in ((f2.get('geometry') or {}).get('type') or '')]
                if best and len(polys_) > 1 and any(re.fullmatch(r'm\w+\.\d+m', str((f2.get('properties') or {}).get('id', ''))) for f2 in gj['features']):
                    def _c(f2):
                        bb = gbbox(f2['geometry']); return ((bb[1] + bb[3]) / 2, (bb[0] + bb[2]) / 2)
                    buf_keep = (min(polys_, key=lambda f2: (not in_poly((best['ll'][1], best['ll'][0]), f2['geometry']), hav(_c(f2), best['ll']))))
                for ftr in gj.get('features', []):
                    g = ftr.get('geometry') or {}
                    if g.get('type') in (None, 'Point', 'MultiPoint'): continue
                    if g['type'] == 'MultiPolygon' and (ftr.get('properties') or {}).get('role') == 'isobands' or ((ftr.get('properties') or {}).get('min_confidence') is not None and g['type'] == 'MultiPolygon'):
                        pr = ftr['properties']; polys = g['coordinates']
                        for role, poly in (('area_outer', polys[0]), ('area_core', polys[-1])):
                            sg = simp_geom({'type': 'Polygon', 'coordinates': poly}, 0.004)
                            if sg: geoms.append((pid, role, json.dumps(sg, separators=(',', ':')), 'src:openbible-geo', 'open-data import (simplified)', VERSION, 'confidence %s%%' % (pr.get('min_confidence') if role == 'area_outer' else pr.get('max_confidence'))))
                        continue
                    if 'Polygon' in g['type'] and best and buf_keep is not None and ftr is not buf_keep:
                        continue   # OpenBible draws one buffer per candidate site: keep only the buffer around the best site (alternates stay as points)
                    sg = simp_geom(g, 0.003 if 'Line' in g['type'] else 0.004)
                    if sg: geoms.append((pid, 'line' if 'Line' in sg['type'] else 'area', json.dumps(sg, separators=(',', ':')), 'src:openbible-geo', 'open-data import (simplified; OSM-derived geometry, ODbL)' if ob.get('geometry_credit') == 'osm' else 'open-data import (simplified)', VERSION, None))
            except Exception as ex: print('geometry fail', pid, ex, file=sys.stderr)
        if best and not prec:
            gb = [gbbox(json.loads(g[2])) for g in geoms if g[0] == pid]
            if gb and kind != 'point': b = gb[0]; prec = int(hav((b[1], b[0]), (b[3], b[2])) * 500)
            else: prec = TIER_RADIUS.get(tier)
        if best and kind in ('region',) and not any(g[0] == pid for g in geoms): note = ((note + '; ') if note else '') + 'region shown as a centroid'
        located_all = [c for c in C if c['ll']]
        rows.append((pid, label, kind, ft, best['ll'][0] if best else None, best['ll'][1] if best else None, tier, best['score'] if best else None, int(prec) if prec else None,
                     best['modern'] if best else None, disputed, len(located_all), ob['id'] if ob else None, pl['id'] if pl else None, pl_km, tg_km, mentions.get(pid, 0), note,
                     coord_src, coord_m, 'src:geo-rules', tier_m, coord_src, {'certain': 0.95, 'probable': 0.75, 'possible': 0.45}.get(tier, 0.0), VERSION))
        for k, c in enumerate(sorted(C, key=lambda c: (c is not best, -c['score']))):
            cands.append(('%s#c%d' % (pid, k), pid, k, c['label'], c['modern'], c['ll'][0] if c['ll'] else None, c['ll'][1] if c['ll'] else None, c['score'],
                          round(hav(c['ll'], best['ll']), 2) if c['ll'] and best else None, 1 if c is best else 0, c['att'], json.dumps(c['votes']) if c['votes'] else None,
                          c['src'], c['method'], 0.9 if c['src'] != 'src:grok-match' else 0.6, VERSION, c.get('note')))
    db.executemany('insert into place values (%s)' % ','.join('?' * 25), rows)
    db.executemany('insert into candidate values (%s)' % ','.join('?' * 17), cands)
    db.executemany('insert into geometry values (?,?,?,?,?,?,?)', geoms)
    db.executemany('insert into grok_match values (?,?,?,?,?,?,?,?,?)', gm_rows)
    # --- verses, events, people per place (materialised from the ontology for fast map queries) ---
    pv = set()
    for src, dst in onto.execute("select src, dst from edge where rel='occurs_in' and src like 'place:%'"):
        o = dst[6:]; b, c_, v = o.split('.')[:3]; pv.add((src, o, b, int(c_), int(v), BOOK_NO.get(b, 99) * 1000000 + int(c_) * 1000 + int(v)))
    db.executemany('insert into place_verse values (?,?,?,?,?,?)', sorted(pv, key=lambda r: (r[0], r[5])))
    lab = dict(onto.execute("select id,label from object where type in ('Event','Person')"))
    edate = {i: (json.loads(p or '{}').get('startDate') or '') for i, p in onto.execute("select id, props from object where type='Event'")}
    links = collections.Counter(); refs = {}
    for ev, pl_ in onto.execute("select src,dst from edge where rel='occurred_at' and dst like 'place:%'"):
        links[(pl_, ev, 'Event', 'occurred_at')] += 1
    for pr, ev in onto.execute("select src,dst from edge where rel='participant_in' and src like 'person:%'"):
        pass
    part = collections.defaultdict(set)
    for pr, ev in onto.execute("select src,dst from edge where rel='participant_in' and src like 'person:%'"): part[ev].add(pr)
    for (pl_, ev, t, r), n in list(links.items()):
        for pr in part.get(ev, ()): links[(pl_, pr, 'Person', 'participant at an event here')] += 1
    for pr, rel, pl_ in onto.execute("select src,rel,dst from edge where rel in ('born_at','died_at') and dst like 'place:%'"): links[(pl_, pr, 'Person', rel)] += 1
    db.executemany('insert into place_link values (?,?,?,?,?,?,?,?)', [(pl_, o, t, lab.get(o, o), r, n, None, edate.get(o, '')) for (pl_, o, t, r), n in links.items()])
    # --- journeys ---
    J = json.loads((GEO / 'journeys.json').read_text())['journeys']; prow = {r[0]: r for r in rows}
    for j in J:
        stops = []
        for s in j['stops']:
            if isinstance(s, dict) and 'auto_range' in s:
                a_, b_ = s['auto_range']; bk = a_.split('.')[0]; ch = int(a_.split('.')[1]); v0, v1 = int(a_.split('.')[2]), int(b_.split('.')[2])
                seen = {x['place'] for x in stops}
                for v in range(v0, v1 + 1):
                    hits = [r[0] for r in db.execute('select place_id from place_verse where book=? and chapter=? and verse=? order by place_id', (bk, ch, v))]
                    for h in hits:
                        if h not in seen and not h.startswith('place:wilderness'): stops.append({'place': h, 'ref': '%s.%d.%d' % (bk, ch, v), 'auto': True}); seen.add(h)
                continue
            stops.append({'place': s[0], 'ref': s[1]})
        for s in stops:
            r = prow.get(s['place']); s['label'] = r[1] if r else s['place']
            s['lat'], s['lon'], s['tier'], s['disputed'] = (r[4], r[5], r[6], r[10]) if r else (None, None, 'unknown', 0)
        pts = [(s['lat'], s['lon']) for s in stops if s['lat'] is not None]
        km = round(sum(hav(pts[i], pts[i + 1]) for i in range(len(pts) - 1)), 1)
        db.execute('insert into journey values (?,?,?,?,?,?,?,?,?,?)', (j['id'], j['label'], j.get('person'), j.get('color'), json.dumps(stops), (j.get('note') or '') + (' ' if j.get('note') else '') + 'Straight lines between stops: about %s km in total (a sketch, not the real route).' % km,
                   'src:geo-curated', 'curated (stops from the cited verses)', 'Reconstruction by Grok from the verse text; coordinates from OpenBible.info/Theographic', VERSION))
    # --- Natural Earth basemap (clipped to the Bible lands, simplified) ---
    def ne(name, tol, keep=lambda p: True, props=()):
        fc = json.loads((SRC / 'geo' / (name + '.geojson')).read_text()); out = []
        for f in fc['features']:
            g = f.get('geometry');
            if not g or not inter(gbbox(g)) or not keep(f['properties']): continue
            sg = simp_geom(g, tol, 3)
            if sg: out.append({'type': 'Feature', 'properties': {k.lower(): (f['properties'].get(k) if f['properties'].get(k) is not None else f['properties'].get(k.upper())) for k in props}, 'geometry': sg})
        return {'type': 'FeatureCollection', 'features': out}
    B = {'land': ne('ne_50m_land', 0.02), 'coast': ne('ne_10m_coastline', 0.006),
         'lakes': ne('ne_10m_lakes', 0.004, props=('name',)), 'rivers': ne('ne_10m_rivers_lake_centerlines', 0.004, props=('name', 'scalerank')),
         'countries': ne('ne_50m_admin_0_countries', 0.02, props=('name',)),
         'seas': ne('ne_10m_geography_marine_polys', 0.05, props=('name', 'scalerank')), 'regions': ne('ne_10m_geography_regions_polys', 0.05, keep=lambda p: (p.get('featurecla') or p.get('FEATURECLA') or '') in ('Desert', 'Peninsula', 'Range/mtn', 'Plateau', 'Plain', 'Basin'), props=('name', 'featurecla', 'scalerank'))}
    for k, v in B.items(): db.execute('insert into basemap values (?,?,?,?)', (k, json.dumps(v, separators=(',', ':')), 'src:natural-earth', 'clipped to lon %s..%s lat %s..%s, simplified' % (BBOX[0], BBOX[2], BBOX[1], BBOX[3])))
    db.executescript('''create index pv_bc on place_verse(book, chapter); create index pv_p on place_verse(place_id, ord); create index pv_o on place_verse(osis); create index c_p on candidate(place_id);
      create index g_p on geometry(place_id); create index pl_p on place_link(place_id); create index pl_o on place_link(other_id);''')
    db.executemany('insert into meta values (?,?)', [('version', VERSION), ('built_at', time.strftime('%Y-%m-%d %H:%M %Z')), ('tier_rules', TIER_RULES),
        ('ontology_version', (onto.execute("select group_concat(v, ' + ') from meta where k in ('build','fixes')").fetchone() or ['?'])[0]), ('note', 'Open data only; no ESV material. Rebuild after any ontology change: python3 ontology/geo_build.py')])
    db.commit()
    cov = coverage(db); db.execute('insert into meta values (?,?)', ('coverage', json.dumps(cov))); db.commit(); db.execute('vacuum'); db.close()
    os.replace(tmp, OUT)
    (GEO / 'coverage.json').write_text(json.dumps(cov, indent=1))
    write_md(cov)
    print('geo.sqlite %.1f MB in %.1f s' % (OUT.stat().st_size / 1e6, time.time() - t0)); print(json.dumps({k: cov[k] for k in ('places', 'mentions')}, indent=1))

def coverage(db):
    q = lambda s, *a: db.execute(s, a).fetchall()
    T = ('certain', 'probable', 'possible', 'unknown')
    pl = dict(q('select tier, count(*) from place group by tier')); mn = dict(q('select p.tier, count(*) from place_verse v join place p on p.id=v.place_id group by p.tier'))
    return {'places': {'total': sum(pl.values()), **{t: pl.get(t, 0) for t in T}, 'with_coords': sum(pl.get(t, 0) for t in T[:3]), 'disputed': q('select count(*) from place where disputed=1')[0][0],
                       'with_area_or_line': q('select count(distinct place_id) from geometry')[0][0], 'regions_as_centroid': q("select count(*) from place where kind='region' and lat is not null and id not in (select place_id from geometry)")[0][0],
                       'pleiades_linked': q('select count(*) from place where pleiades_id is not null')[0][0], 'grok_match': q("select count(*) from place where coord_method='grok_match'")[0][0]},
            'mentions': {'total': sum(mn.values()), **{t: mn.get(t, 0) for t in T}, 'with_coords': sum(mn.get(t, 0) for t in T[:3])},
            'top_missing': [dict(id=i, label=l, mentions=m, note=n) for i, l, m, n in q("select id,label,mentions,note from place where lat is null order by mentions desc limit 25")],
            'top_possible': [dict(id=i, label=l, mentions=m) for i, l, m in q("select id,label,mentions from place where tier='possible' order by mentions desc limit 15")]}
def write_md(c):
    P, Mn = c['places'], c['mentions']
    L = ['# Geolocation coverage (%s)' % VERSION, '', '| Tier | Places | Verse place-mentions |', '|---|---|---|']
    for t in ('certain', 'probable', 'possible', 'unknown'): L.append('| %s | %d (%.1f%%) | %d (%.1f%%) |' % (t, P[t], 100 * P[t] / P['total'], Mn[t], 100 * Mn[t] / max(1, Mn['total'])))
    L += ['| **with coordinates** | **%d / %d (%.1f%%)** | **%d / %d (%.1f%%)** |' % (P['with_coords'], P['total'], 100 * P['with_coords'] / P['total'], Mn['with_coords'], Mn['total'], 100 * Mn['with_coords'] / max(1, Mn['total'])), '',
          'Disputed (alternates kept): %d · areas/lines: %d · regions as centroid only: %d · Pleiades-linked: %d · grok_match: %d' % (P['disputed'], P['with_area_or_line'], P['regions_as_centroid'], P['pleiades_linked'], P['grok_match']), '',
          '## Most-mentioned places still without coordinates', '', '| Place | Mentions | Why |', '|---|---|---|'] + ['| %s (`%s`) | %d | %s |' % (x['label'], x['id'], x['mentions'], x['note'] or '') for x in c['top_missing']]
    (GEO / 'coverage.md').write_text('\n'.join(L) + '\n')
if __name__ == '__main__': main()
