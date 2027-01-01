"""Reference reader backend (private, single user): public-domain Bible dictionaries (data/reference.sqlite, open data) + on-demand Wikipedia (app/wiki.py),
entity <-> article links with provenance, link-outs to copyrighted sites (never fetched, never cached), and attributed evidence for the Ask panel.
Routes: /api/ref/{sources,entity,entry,key,search,verse,find}  /api/wiki/{article,search}.  No ESV text here; nothing is sent anywhere except the one-article Wikipedia fetches."""
import json, re, sqlite3, threading, urllib.parse, zlib
from pathlib import Path
import wiki as WIKI

TAGS = re.compile(r'<[^>]+>')
OLD_WARN = 'Reference works from 1865-1915: dated scholarship and the authors\' own views, to be read as interpretation, not as settled fact.'

def ptext(html): return re.sub(r'\s+', ' ', TAGS.sub(' ', html.replace('<br>', '\n').replace('</p>', '\n'))).strip()
def plain_html(blob): return zlib.decompress(blob).decode('utf-8')

class Ref:
    def __init__(self, db_path, cache_dir, cfg_path, geo_db=None):
        self.path = Path(db_path); self.cfg = json.load(open(cfg_path)) if cfg_path and Path(cfg_path).exists() else {}
        self.wiki = WIKI.WikiReader(cache_dir); self.geo_db = geo_db; self.local = threading.local()
    def available(self): return self.path.is_file()
    def q(self, sql, a=()):
        c = getattr(self.local, 'c', None)
        if c is None:
            c = sqlite3.connect('file:%s?mode=ro' % self.path, uri=True, check_same_thread=False); c.row_factory = sqlite3.Row; self.local.c = c
        return c.execute(sql, a).fetchall()
    # ---- sources / coverage
    def sources(self):
        rows = [dict(r) for r in self.q("select id,name,kind,author,year,license,url,about,version,file,sha256,attribution,label,n_entries,n_refs,n_linked_entities from source where kind in ('dictionary','encyclopedia','names','topical','topic')")]
        meta = {r['k']: r['v'] for r in self.q('select k,v from meta')}
        cov = json.loads(meta.get('coverage') or '{}')
        return {'available': True, 'sources': rows, 'coverage': cov, 'warning': OLD_WARN, 'wikipedia': {'license': 'CC BY-SA 4.0', 'license_url': 'https://creativecommons.org/licenses/by-sa/4.0/', 'cache': self.wiki.stats(), 'links': cov.get('wikipedia_total'),
                'note': 'Wikipedia text is fetched one article at a time when you open it, cached locally (size-capped), shown with attribution. Nothing is downloaded in bulk.'},
                'built': meta.get('built'), 'version': meta.get('version'), 'tabs': self.cfg.get('tabs') or ['wikipedia', 'easton', 'smith', 'isbe', 'hitchcock', 'nave', 'torrey']}
    # ---- entities
    def entity(self, oid=None, name=None, etype=None):
        r = None
        if oid: r = self.q('select * from entity where id=?', (oid,))
        if not r and name:
            nm = name.strip().lower(); rows = self.q('select * from entity where lower(label)=? ' + ('and type=? ' if etype else '') + 'order by mentions desc limit 1', (nm, etype) if etype else (nm,))
            r = rows
        if not r and oid and ':' in oid:        # entity without any link rows: still give the name and link-outs
            lab = self._onto_label(oid)
            if lab: return self._card({'id': oid, 'type': oid.split(':')[0].capitalize(), 'label': lab, 'mentions': 0})
        if not r and name: return self._card({'id': oid or '', 'type': etype or '', 'label': name.strip(), 'mentions': 0})
        if not r: return {'error': 'unknown entity'}
        return self._card(dict(r[0]))
    def _onto_label(self, oid):
        try:
            c = sqlite3.connect('file:%s?mode=ro' % (self.path.parent / 'ontology.sqlite'), uri=True)
            r = c.execute('select label from object where id=?', (oid,)).fetchone(); c.close(); return r[0] if r else None
        except Exception: return None
    def _card(self, e):
        oid = e['id']; w = self.q('select * from wiki_link where object_id=?', (oid,)) if oid else []
        ents = self.q('''select l.entry_id, l.method, l.confidence, l.evidence, en.source_id, en.title, en.n_refs, s.name sname, s.year from entry_link l join entry en on en.id=l.entry_id join source s on s.id=en.source_id
                         where l.object_id=? order by case en.source_id when 'isbe' then 1 when 'easton' then 2 when 'smith' then 3 when 'tyndale' then 4 when 'cathen' then 5 when 'schaffd' then 6 when 'amtract' then 7 when 'nave' then 8 when 'hitchcock' then 9 when 'torrey' then 10 else 11 end, l.confidence desc, en.id''', (oid,)) if oid else []
        out = {'id': oid, 'type': e['type'], 'label': e['label'], 'mentions': e.get('mentions', 0), 'wikipedia': None, 'entries': [dict(r) for r in ents], 'linkouts': self.linkouts(e['label'], e['type'], oid), 'warning': OLD_WARN}
        if w:
            r = dict(w[0]); out['wikipedia'] = {k: r[k] for k in ('title', 'qid', 'url', 'kind', 'method', 'confidence', 'source_id', 'evidence', 'checked')}
        return out
    def linkouts(self, label, etype, oid=None):
        out = []; nm = re.sub(r'\s*\([^)]*\)|\s+\d+$', '', label or '').strip()
        if not nm: return out
        t = (etype or '').lower(); slug = re.sub(r'[^a-z0-9]+', '_', nm.lower()).strip('_')
        if slug and t in ('person', 'place', 'group', 'event', 'theme', ''):
            out.append({'name': 'BibleHub topical', 'url': 'https://biblehub.com/topical/%s/%s.htm' % (slug[0], slug), 'note': 'Nave, Easton, Smith and other works on BibleHub (copyrighted site: opens in your browser)'})
        if re.fullmatch(r"[A-Za-z]+", nm) and t in ('person', 'place', ''):
            out.append({'name': 'Bible Gateway encyclopedia', 'url': 'https://www.biblegateway.com/resources/encyclopedia-of-the-bible/' + nm, 'note': 'Zondervan Encyclopedia of the Bible (copyrighted: opens in your browser)'})
        if t == 'place':
            out.append({'name': 'BiblePlaces.com', 'url': 'https://www.bibleplaces.com/?s=' + urllib.parse.quote(nm), 'note': 'Photos and commentary (copyrighted: opens in your browser)'})
            ob = self._ob_id(oid)
            if ob: out.append({'name': 'OpenBible.info place page', 'url': 'https://www.openbible.info/geo/ancient/' + ob, 'note': 'Where the identification candidates came from (CC BY): opens in your browser'})
        return out
    def _ob_id(self, oid):
        if not oid or not self.geo_db or not Path(self.geo_db).is_file(): return None
        try:
            c = sqlite3.connect('file:%s?mode=ro' % self.geo_db, uri=True); r = c.execute('select ob_id from place where id=?', (oid,)).fetchone(); c.close()
            return r[0] if r and r[0] else None
        except Exception: return None
    # ---- entries
    def entry(self, eid):
        r = self.q('select e.*, s.name sname, s.year, s.author, s.license, s.attribution, s.label slabel, s.url surl, s.version sver from entry e join source s on s.id=e.source_id where e.id=?', (eid,))
        if not r: return {'error': 'unknown entry'}
        r = r[0]; links = self.q('select l.object_id, l.method, l.confidence, l.evidence, en.type, en.label from entry_link l join entity en on en.id=l.object_id where l.entry_id=? order by l.confidence desc limit 12', (eid,))
        return {'id': r['id'], 'source': r['source_id'], 'source_name': r['sname'], 'year': r['year'], 'author': r['author'], 'license': r['license'], 'attribution': r['attribution'], 'label': r['slabel'], 'source_url': r['surl'], 'version': r['sver'],
                'title': r['title'], 'key': r['key'], 'html': plain_html(r['html']), 'n_refs': r['n_refs'], 'entities': [dict(x) for x in links], 'warning': OLD_WARN}
    def by_key(self, source, key):
        k = re.sub(r'\s+', ' ', key or '').strip()
        rows = self.q('select id,title,key from entry where source_id=? and (upper(key)=upper(?) or upper(title)=upper(?)) order by id limit 5', (source, k, k))
        if not rows:
            k2 = re.sub(r'\s*\([^)]*\)|[.;,]+$', '', k).strip()
            rows = self.q("select id,title,key from entry where source_id=? and (upper(key) like upper(?) or upper(title) like upper(?)) order by length(key) limit 5", (source, k2 + '%', k2 + '%')) if k2 else []
        return {'entries': [dict(r) for r in rows]}
    def by_title(self, title, sources=None):
        k = re.sub(r'\s*\([^)]*\)', '', title or '').strip()
        rows = self.q('select e.id,e.title,e.source_id,s.name sname from entry e join source s on s.id=e.source_id where upper(e.title)=upper(?) or upper(e.key)=upper(?) order by e.id limit 30', (k, k))
        return [dict(r) for r in rows]
    def search(self, qs, source=None, limit=30):
        toks = re.findall(r"[A-Za-z0-9']{2,}", qs or '')[:8]
        if not toks: return {'results': []}
        fq = ' '.join('"%s"' % t.replace('"', '') for t in toks)
        sql = 'select rowid, bm25(entry_fts, 8.0, 1.0) sc from entry_fts where entry_fts match ? order by sc limit ?'
        try: rows = self.q(sql, (fq, 200))
        except sqlite3.OperationalError: return {'results': []}
        out = []
        for r in rows:
            e = self.q('select e.id,e.title,e.source_id,e.html,s.name sname,s.year from entry e join source s on s.id=e.source_id where e.id=?', (r['rowid'],))[0]
            if source and e['source_id'] != source: continue
            t = ptext(plain_html(e['html'])); lo = t.lower(); at = min([lo.find(x.lower()) for x in toks if lo.find(x.lower()) >= 0] or [0]); a = max(0, at - 60)
            out.append({'id': e['id'], 'title': e['title'], 'source': e['source_id'], 'source_name': e['sname'], 'year': e['year'], 'snippet': ('…' if a else '') + t[a:a + 200] + ('…' if len(t) > a + 200 else ''), 'score': round(-r['sc'], 2)})
            if len(out) >= limit: break
        return {'results': out, 'query': qs}
    def by_verse(self, osis, per=6):
        rows = self.q('select en.id,en.title,en.source_id,s.name sname,s.year from entry_ref r join entry en on en.id=r.entry_id join source s on s.id=en.source_id where r.osis=? order by case en.source_id when "isbe" then 1 when "easton" then 2 when "smith" then 3 when "tyndale" then 4 when "cathen" then 5 when "schaffd" then 6 when "amtract" then 7 when "nave" then 8 when "hitchcock" then 9 when "torrey" then 10 else 11 end, en.id limit 80', (osis,))
        by = {}
        for r in rows:
            by.setdefault(r['source_id'], []).append(dict(r))
        return {'osis': osis, 'sources': {k: v[:per] for k, v in by.items()}, 'warning': OLD_WARN}
    # ---- evidence for the Ask panel: attributed excerpts, flagged as interpretation (kind 'fact' items; the citation checker treats them like ontology facts)
    NAME_Q = re.compile(r'\b(name mean|meaning of (?:the )?name|means? the name|etymolog|what does .{1,40} mean|name of)\b', re.I)
    def evidence_for(self, question, entity_ids, max_items=4, char_cap=650):
        if not self.available() or not entity_ids: return []
        want_name = bool(self.NAME_Q.search(question or '')); items = []; seen = set()
        order = (['hitchcock'] if want_name else []) + ['isbe', 'easton', 'smith', 'tyndale', 'cathen', 'schaffd', 'amtract', 'nave', 'torrey'] + ([] if want_name else ['hitchcock'])   # BE-8 (the owner): ISBE, Easton, Smith, Nave, Hitchcock, Torrey; Hitchcock first only for name-meaning questions. BE-9: Tyndale (2023), Catholic Encyclopedia (1913, Catholic perspective), Schaff (1880), American Tract Society (1859) added after Smith
        for oid in entity_ids[:3]:
            rows = self.q('select l.entry_id, l.confidence, e.source_id, e.title from entry_link l join entry e on e.id=l.entry_id where l.object_id=? and l.confidence>=0.7', (oid,))
            by = {}
            for r in rows: by.setdefault(r['source_id'], r)
            for sid in order:
                r = by.get(sid)
                if not r or r['entry_id'] in seen or len(items) >= max_items: continue
                seen.add(r['entry_id']); e = self.entry(r['entry_id']); t = ptext(e['html'])
                if len(t) > char_cap:
                    cut = t.rfind('. ', 0, char_cap); t = t[:cut + 1 if cut > 250 else char_cap] + ' […]'
                items.append({'kind': 'fact', 'id': 'ref:%s:%d' % (sid, r['entry_id']), 'ref': '%s, "%s"' % (e['source_name'].split(' (')[0], e['title']), 'text': '%s (%s, %d; a dated reference work, read as interpretation): %s' % (e['title'], e['source_name'].split(' (')[0], e['year'], t),
                              'why': 'reference work: %s %d, entry "%s" (interpretation)' % (e['source_name'].split(' (')[0], e['year'], e['title']), 'source_ids': [sid], 'entry_id': r['entry_id']})
        return items
    # ---- BE-6: the question names a dictionary ("According to Nave's Topical Bible, ...") -> that dictionary's entry on the subject, even when no person/place entity was found
    DICT_NAMES = (('easton', r"\beaston"), ('smith', r"\bsmith'?s?\b(?=[^.?!]{0,40}\b(?:dictionary|bible))"), ('isbe', r"\bisbe\b|international standard bible"),
                  ('hitchcock', r"\bhitchcock"), ('nave', r"\bnave'?s?\b"), ('torrey', r"\btorrey"),
                  ('tyndale', r"\btyndale"), ('cathen', r"\bcatholic encyclopedia\b"), ('schaffd', r"\bschaff"), ('amtract', r"\bamerican tract\b|\bamtract\b"))   # BE-9
    def named_sources(self, question):
        q = question or ''
        return [sid for sid, pat in self.DICT_NAMES if re.search(pat, q, re.I)]
    def named_evidence(self, question, entity_ids, keywords, max_items=3, char_cap=900):
        """Entries of the dictionaries the question names, matched by exact entry title against the question's entities (people, places, themes...) and keywords
        (with simple plural/verb endings: 'pray' -> 'prayer'). Nothing is guessed: only an exact title match is used."""
        srcs = self.named_sources(question)
        if not self.available() or not srcs: return []
        cands = []
        for oid in entity_ids or []:
            r = self.q('select label from entity where id=?', (oid,))
            if r: cands.append(r[0]['label'])
        generic = {'time', 'times', 'day', 'days', 'people', 'life', 'thing', 'things', 'word', 'words', 'way', 'ways', 'man', 'men', 'year', 'years'}
        for k in keywords or []:
            k = k.lower().strip()
            if k in generic or (k.endswith('s') and k[:-1] in generic): continue
            if len(k) < 3 or k in ('easton', 'smith', 'isbe', 'hitchcock', 'nave', 'torrey', 'dictionary', 'topical', 'bible', 'encyclopedia', 'names', 'says', 'according'): continue
            cands += [k, k + 'e', k[:-1] if k.endswith('s') else k, k + 'r' if k.endswith('e') else k, k + 'er' if not k.endswith('e') else k]
        items, seen = [], set()
        for sid in srcs:
            for c in dict.fromkeys(x for x in cands if x):
                rows = self.q('select id,title from entry where source_id=? and (upper(title)=upper(?) or upper(key)=upper(?)) order by id limit 1', (sid, c, c))
                if not rows or rows[0]['id'] in seen: continue
                seen.add(rows[0]['id']); e = self.entry(rows[0]['id']); t = ptext(e['html'])
                if len(t) > char_cap:
                    cut = t.rfind('. ', 0, char_cap); t = t[:cut + 1 if cut > 250 else char_cap] + ' […]'
                nm = e['source_name'].split(' (')[0]
                items.append({'kind': 'fact', 'id': 'ref:%s:%d' % (sid, e['id']), 'ref': '%s, "%s"' % (nm, e['title']), 'text': '%s (%s, %d; a dated reference work, read as interpretation): %s' % (e['title'], nm, e['year'], t),
                              'why': 'reference work named in the question: %s %d, entry "%s" (interpretation)' % (nm, e['year'], e['title']), 'source_ids': [sid], 'entry_id': e['id']})
                if len(items) >= max_items: return items
        return items
    # ---- BE-10: Summary tab. Summaries are written once by Grok on the test machine (method grok_summary) or assembled from the entries' opening lines (extractive_lead);
    # stored in data/reference.sqlite (open data, no ESV). The text carries "(Source)" tags and verse references; they are turned into links here.
    SUMMARY_NOTE = {'grok_summary': 'Summary written by Grok from the dictionaries; check the verses. These are 19th and early 20th century works, so read them as interpretation.',
                    'extractive_lead': 'The opening lines of the dictionary entries, put together automatically (nobody has written a summary for this one yet). Check the verses and read the entries.'}
    def sq(self, sql, a=()):
        """data/summaries.sqlite (open data; separate file so a rebuild of reference.sqlite cannot drop it). Missing file/tables -> []"""
        f = self.path.parent / 'summaries.sqlite'
        if not f.is_file(): return []
        c = getattr(self.local, 'sc', None)
        if c is None:
            c = sqlite3.connect('file:%s?mode=ro' % f, uri=True, check_same_thread=False); c.row_factory = sqlite3.Row; self.local.sc = c
        try: return c.execute(sql, a).fetchall()
        except sqlite3.OperationalError: return []
    def _summary_tags(self):
        rows = self.sq('select id, tag, ord, style, name, year from summary_source order by ord')
        try: pass
        except Exception: pass
        if rows: return [dict(r) for r in rows]
        return [{'id': r['id'], 'tag': r['name'].split("'")[0].split(' ')[0], 'ord': i, 'style': '', 'name': r['name'], 'year': r['year']} for i, r in enumerate(self.q("select id,name,year from source where kind in ('dictionary','encyclopedia','names','topical','topic') order by year desc"))]
    REF_AT = re.compile(r'((?:[1-3]\s?)?[A-Za-z]{2,14})\.?\s+(\d{1,3}:\d{1,3}(?:\s*[-\u2013]\s*\d{1,3}(?::\d{1,3})?)?)')
    def summary_html(self, text, tags):
        import html as H, refs as REFS
        t = H.escape(text, quote=False); tagmap = {x['tag']: x for x in tags}
        if tagmap:
            alt = '|'.join(re.escape(k) for k in sorted(tagmap, key=len, reverse=True))
            def tg(m):
                parts = re.split(r'\s*[;,]\s*', m.group(1))
                return '(' + '; '.join('<a class="stag" data-src="%s" title="Open the %s tab">%s</a>' % (tagmap[p]['id'], H.escape(tagmap[p]['tag']), H.escape(p)) if p in tagmap else H.escape(p) for p in parts) + ')'
            t = re.sub(r'\(((?:%s)(?:\s*[;,]\s*(?:%s))*)\)' % (alt, alt), tg, t)
        def rf(m):
            try:
                if not REFS.book_of(m.group(1)): return m.group(0)
                b, c1, v1, c2, v2 = REFS.parse(m.group(1) + ' ' + m.group(2))
            except ValueError: return m.group(0)
            return '<a class="bref" data-osis="%s.%d.%d">%s</a>' % (b, c1, v1 or 1, m.group(0))
        parts = re.split(r'(<a [^>]*>.*?</a>)', t)
        return ''.join(p if p.startswith('<a ') else self.REF_AT.sub(rf, p) for p in parts)
    def summary(self, oid):
        import refs as REFS
        tags = self._summary_tags(); out = {'id': oid, 'available': False, 'sources': tags, 'warning': OLD_WARN}
        r = self.sq('select * from summaries where object_id=?', (oid,)) if oid else []
        if r:
            r = dict(r[0]); used = json.loads(r['sources'] or '[]'); verses = json.loads(r['verses'] or '[]')
            out.update({'available': True, 'method': r['method'], 'html': self.summary_html(r['text'], tags), 'text': r['text'], 'meaning': r['meaning'], 'caveat': r['caveat'], 'built': r['built'], 'version': r['version'],
                        'used': used, 'verses': [{'osis': o, 'label': REFS.label(o)} for o in verses[:12]], 'note': self.SUMMARY_NOTE.get(r['method'], '')})
            return out
        order = {x['id']: x['ord'] for x in tags}
        e = sorted(self.q('select l.entry_id, l.confidence, en.source_id from entry_link l join entry en on en.id=l.entry_id where l.object_id=?', (oid,)), key=lambda r: (-r['confidence'], order.get(r['source_id'], 99), r['entry_id']))[:1] if oid else []
        if e:
            en = self.entry(e[0]['entry_id']); t = ptext(en['html']); cut = t.rfind('. ', 0, 700); t = t[:cut + 1 if cut > 250 else 700]
            out.update({'method': 'best_entry', 'html': self.summary_html(t + ' (%s).' % next((x['tag'] for x in tags if x['id'] == en['source']), en['source']), tags), 'text': t, 'used': [], 'verses': [], 'meaning': None,
                        'best_entry': {'entry_id': en['id'], 'source': en['source'], 'title': en['title']}, 'note': 'No summary has been made for this one. This is the start of the best dictionary entry.', 'available': True})
        return out
    # ---- HTTP
    def handle(self, h, p, g):
        if p == '/api/wiki/article':
            d, code = self.wiki.article(g('title', '')); return h.out(code, d)
        if p == '/api/wiki/search': return h.out(200, self.wiki.search(g('q', '')))
        if not self.available(): return h.out(200, {'available': False, 'error': 'data/reference.sqlite is missing; run python3 ontology/ref_build.py'})
        if p == '/api/ref/sources': return h.out(200, self.sources())
        if p == '/api/ref/summary': return h.out(200, self.summary(g('id', '')))   # BE-10
        if p == '/api/ref/entity':
            d = self.entity(g('id'), g('name'), g('type')); return h.out(404 if d.get('error') else 200, d)
        if p == '/api/ref/entry':
            d = self.entry(int(g('id', 0) or 0)); return h.out(404 if d.get('error') else 200, d)
        if p == '/api/ref/topics':                   # BE-25b: topic browser (Nave's / Torrey's), by letter or filter
            src = g('source', 'nave') if g('source') in ('nave', 'torrey') else 'nave'; q = (g('q', '') or '').strip(); L = (g('letter', '') or '')[:1].upper()
            if q: rows = self.q("select id,title,n_refs from entry where source_id=? and title like ? order by title limit 400", (src, '%' + q + '%'))
            else: rows = self.q("select id,title,n_refs from entry where source_id=? and upper(substr(title,1,1))=? order by title limit 1500", (src, L or 'A'))
            return h.out(200, {'source': src, 'items': [dict(r) for r in rows]})
        if p == '/api/ref/key': return h.out(200, self.by_key(g('source', ''), g('q', '')))
        if p == '/api/ref/search': return h.out(200, self.search(g('q', ''), g('source')))
        if p == '/api/ref/verse': return h.out(200, self.by_verse(g('osis', '')))
        if p == '/api/ref/find':
            nm = g('q', '').strip(); rows = self.q('select id,type,label,mentions from entity where lower(label) like ? order by mentions desc limit 12', ('%' + nm.lower() + '%',)) if len(nm) >= 2 else []
            return h.out(200, {'entities': [dict(r) for r in rows], 'entries': self.by_title(nm)[:12] if len(nm) >= 2 else []})
        return h.out(404, {'error': 'unknown reference api'})
