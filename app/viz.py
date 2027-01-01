"""BE-27: data for the graphics views (cross-reference arcs, curated quotation/fulfilment arcs, passage network, people-places network,
family lineage, word / theme / topic heatmaps). Read-only over the open databases in data/. No ESV text is returned here: verse labels only
(the UI fetches display text through /api/vtext, which already applies the ESV rules)."""
import json, sqlite3, threading
from collections import defaultdict
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / 'data'
_lock = threading.Lock()
_C = {}

def _db(name):
    c = sqlite3.connect('file:%s?mode=ro' % (DATA / name).as_posix(), uri=True, check_same_thread=False)
    c.row_factory = sqlite3.Row
    return c

def _bible():
    with _lock:
        if 'bible' in _C: return _C['bible']
        b = _db('bible.sqlite')
        books = [dict(r) for r in b.execute('select osis, name, testament, chapters from book order by rowid')] if _has_cols(b, 'book', ('osis', 'name')) else []
        ords, chap = {}, {}
        chapters = []          # [book, chapter, first_ord, n_verses]
        for r in b.execute('select osis, book, chapter, ord from verse order by ord'):
            ords[r['osis']] = r['ord']; k = (r['book'], r['chapter'])
            if k not in chap: chap[k] = len(chapters); chapters.append([r['book'], r['chapter'], r['ord'], 0])
            chapters[chap[k]][3] += 1
        total = max(ords.values()) if ords else 1
        _C['bible'] = dict(books=books, ords=ords, chap=chap, chapters=chapters, total=total)
        return _C['bible']

def _has_cols(c, t, cols):
    have = {r[1] for r in c.execute('pragma table_info(%s)' % t)}
    return all(x in have for x in cols)

def _ck(osis):
    p = osis.split('.')
    return (p[0], int(p[1])) if len(p) >= 2 and p[1].isdigit() else None

def books_meta():
    B = _bible(); out = []
    by = defaultdict(lambda: [10 ** 9, 0, 0])
    for bk, ch, o, n in B['chapters']:
        e = by[bk]; e[0] = min(e[0], o); e[1] = max(e[1], o + n - 1); e[2] = max(e[2], ch)
    names = {x['osis']: x for x in B['books']}
    for bk, (a, z, nch) in sorted(by.items(), key=lambda kv: kv[1][0]):
        m = names.get(bk, {})
        out.append({'osis': bk, 'name': m.get('name', bk), 'testament': m.get('testament', 'OT' if a < 23146 else 'NT'), 'start': a, 'end': z, 'chapters': nch})
    return {'books': out, 'total': B['total'], 'chapters': [[c[0], c[1], c[2], c[3]] for c in B['chapters']]}

# ---------- cross-reference arcs (OpenBible.info, CC BY) ----------
def _xref_rows():
    with _lock:
        if 'xr' in _C: return _C['xr']
    B = _bible(); b = _db('bible.sqlite'); rows = []
    for fr, to, v in b.execute('select from_osis, to_start, votes from xref'):
        a = B['ords'].get(fr); z = B['ords'].get(to)
        if a and z: rows.append((a, z, v))
    with _lock: _C['xr'] = rows
    return rows

def xref_arcs(level='chapter', min_votes=5, book='', limit=60000):
    """level=chapter: arcs between chapters (counts aggregated, sorted by count). With book=X: verse-level arcs from that book."""
    B = _bible(); rows = _xref_rows(); min_votes = int(min_votes or 0); limit = max(100, min(int(limit or 60000), 150000))
    ch_of = {}
    for i, (bk, ch, o, n) in enumerate(B['chapters']):
        for k in range(o, o + n): ch_of[k] = i
    if book:
        bm = next((x for x in books_meta()['books'] if x['osis'] == book), None)
        if not bm: return {'error': 'unknown book'}
        arcs = [(a, z, v) for a, z, v in rows if v >= min_votes and (bm['start'] <= a <= bm['end'] or bm['start'] <= z <= bm['end'])]
        arcs.sort(key=lambda t: -t[2]); n_all = len(arcs); arcs = arcs[:limit]
        return {'level': 'verse', 'book': book, 'min_votes': min_votes, 'total': n_all, 'shown': len(arcs), 'arcs': [x for t in arcs for x in t],
                'source': 'Cross references: OpenBible.info (CC BY), mostly from the Treasury of Scripture Knowledge; votes are OpenBible users\' helpfulness votes.'}
    agg = defaultdict(int)
    for a, z, v in rows:
        if v >= min_votes:
            i, j = ch_of.get(a), ch_of.get(z)
            if i is None or j is None or i == j: continue
            if i > j: i, j = j, i
            agg[(i, j)] += 1
    items = sorted(agg.items(), key=lambda kv: -kv[1]); n_all = len(items); items = items[:limit]
    out = []
    for (i, j), n in items:
        ci, cj = B['chapters'][i], B['chapters'][j]
        out += [ci[2] + ci[3] / 2, cj[2] + cj[3] / 2, n]
    return {'level': 'chapter', 'min_votes': min_votes, 'total': n_all, 'shown': len(items), 'arcs': out,
            'source': 'Cross references: OpenBible.info (CC BY), mostly from the Treasury of Scripture Knowledge. Arcs join chapters; thickness/brightness = number of cross references with at least the chosen votes.'}

# ---------- ontology links ----------
_RELS = ('parent_of', 'spouse_of', 'sibling_of', 'participant_in', 'occurred_at', 'born_at', 'died_at', 'member_of', 'located_at', 'quotes', 'fulfills', 'parallel_to', 'alludes_to', 'prefigures', 'disciple_of', 'prophet_to', 'succeeded_by', 'rules_over')
def _onto():
    with _lock:
        if 'onto' in _C: return _C['onto']
    o = _db('ontology.sqlite'); objs = {}
    for r in o.execute("select id, type, label, props, confidence from object where type in ('Person','Place','Event','Prophecy','Group','Covenant','Theme')"):
        objs[r['id']] = {'id': r['id'], 'type': r['type'], 'label': r['label'], 'props': r['props'] or '', 'confidence': r['confidence']}
    edges = []; adj = defaultdict(list)
    q = 'select src, rel, dst, ref_start, ref_end, source_id, method, confidence, attribution, note from edge where rel in (%s)' % ','.join('?' * len(_RELS))
    for r in o.execute(q, _RELS):
        e = dict(r); k = len(edges); edges.append(e); adj[e['src']].append(k); adj[e['dst']].append(k)
    themes = {r['id']: r['label'] for r in o.execute("select id, label from object where type='Theme'")}
    D = dict(objs=objs, edges=edges, adj=adj, themes=themes)
    with _lock: _C['onto'] = D
    return D

def _vlabel(v):
    v = v.replace('verse:', '')
    return v

def curated_links(rels='quotes,fulfills,parallel_to,alludes_to'):
    D = _onto(); B = _bible(); want = set(x for x in rels.split(',') if x in ('quotes', 'fulfills', 'parallel_to', 'alludes_to'))   # prefigures (5 person-to-person typology links) has no verse pair to draw
    out = []
    for e in D['edges']:
        if e['rel'] not in want: continue
        a = B['ords'].get(_vlabel(e['src'])) if e['src'].startswith('verse:') else B['ords'].get(e['ref_start'] or '')
        if e['dst'].startswith('verse:'): z = B['ords'].get(_vlabel(e['dst'])); dl = _vlabel(e['dst'])
        else:
            ob = D['objs'].get(e['dst'], {}); z = None; dl = ob.get('label', e['dst'])
            try: pr = json.loads(ob.get('props') or '{}')
            except Exception: pr = {}
            for k in ('promise', 'ref', 'osis'):
                v = pr.get(k)
                if isinstance(v, list) and v: v = v[0]
                if isinstance(v, str) and B['ords'].get(v.split('-')[0]): z = B['ords'][v.split('-')[0]]; dl = dl + ' (' + v + ')'; break
        if not a or not z: continue
        sl = _vlabel(e['src']) if e['src'].startswith('verse:') else (D['objs'].get(e['src'], {}).get('label', e['src']) + ' (' + (e['ref_start'] or '') + ')')
        out.append({'a': a, 'z': z, 'rel': e['rel'], 'from': sl, 'to': dl, 'src_osis': _vlabel(e['src']) if e['src'].startswith('verse:') else (e['ref_start'] or ''),
                    'source': e['source_id'], 'method': e['method'], 'confidence': e['confidence'], 'attribution': e['attribution'], 'note': e['note']})
    return {'links': out, 'source': 'Curated links in the app ontology (Grok extraction, checked; some corrections). Each link shows its source, method and confidence. Fulfilment and typology links are interpretations, not statements of the text.'}

# ---------- passage network (cross references, n hops) ----------
def xref_net(osis, hops=2, min_votes=10, per_node=8, max_nodes=160):
    B = _bible(); b = _db('bible.sqlite')
    hops = max(1, min(int(hops or 2), 3)); min_votes = int(min_votes or 0); per_node = max(2, min(int(per_node or 8), 20)); max_nodes = max(20, min(int(max_nodes or 160), 400))
    if osis not in B['ords']: return {'error': 'unknown verse'}
    nodes = {osis: 0}; edges = {}; frontier = [osis]
    for h in range(1, hops + 1):
        nxt = []
        for v in frontier:
            rows = b.execute('select to_start, votes from xref where from_osis=? and votes>=? order by votes desc limit ?', (v, min_votes, per_node if h > 1 else per_node * 2)).fetchall()
            for to, vt in rows:
                if to not in B['ords']: continue
                if to not in nodes:
                    if len(nodes) >= max_nodes: continue
                    nodes[to] = h; nxt.append(to)
                k = tuple(sorted((v, to))); edges[k] = max(edges.get(k, 0), vt)
        frontier = nxt
    # links among the found nodes too (so clusters show)
    ids = list(nodes)
    for i in range(0, len(ids), 300):
        ch = ids[i:i + 300]
        for fr, to, vt in b.execute('select from_osis, to_start, votes from xref where votes>=? and from_osis in (%s)' % ','.join('?' * len(ch)), [min_votes] + ch):
            if to in nodes and fr != to: k = tuple(sorted((fr, to))); edges[k] = max(edges.get(k, 0), vt)
    return {'center': osis, 'nodes': [{'id': k, 'hop': h, 'book': k.split('.')[0], 'ord': B['ords'][k]} for k, h in nodes.items()],
            'edges': [[a, z, v] for (a, z), v in edges.items()], 'source': 'Cross references: OpenBible.info (CC BY). Line thickness = votes.'}

# ---------- people, places, events network ----------
def entity_net(oid, max_nodes=120):
    D = _onto(); objs, edges, adj = D['objs'], D['edges'], D['adj']
    if oid not in objs: return {'error': 'unknown id'}
    keep = ('participant_in', 'occurred_at', 'born_at', 'died_at', 'member_of', 'located_at', 'parent_of', 'spouse_of', 'sibling_of', 'disciple_of', 'prophet_to', 'succeeded_by', 'rules_over')
    nodes = {oid: 0}; out = []; seen = set()
    def walk(n, depth):
        for k in adj.get(n, []):
            e = edges[k]
            if e['rel'] not in keep or k in seen: continue
            other = e['dst'] if e['src'] == n else e['src']
            if other not in objs: continue
            if other not in nodes:
                if len(nodes) >= max_nodes: continue
                nodes[other] = depth
            seen.add(k); out.append(k)
    walk(oid, 1)
    # second ring: through events, add their places and other participants; through places, the events there
    for n, d in list(nodes.items()):
        if d == 1 and objs[n]['type'] in ('Event', 'Place'): walk(n, 2)
    ids = set(nodes)
    for n in list(ids):
        for k in adj.get(n, []):
            e = edges[k]
            if k not in seen and e['rel'] in keep and e['src'] in ids and e['dst'] in ids: seen.add(k); out.append(k)
    def unc(o): return (o.get('confidence') is not None and o['confidence'] < 1)
    return {'center': oid,
            'nodes': [{'id': n, 'label': objs[n]['label'], 'type': objs[n]['type'], 'ring': d, 'uncertain': unc(objs[n])} for n, d in nodes.items()],
            'edges': [{'a': edges[k]['src'], 'z': edges[k]['dst'], 'rel': edges[k]['rel'], 'source': edges[k]['source_id'], 'method': edges[k]['method'], 'confidence': edges[k]['confidence']} for k in out],
            'source': 'Theographic Bible Metadata (CC BY-SA 4.0) and app ontology edges; each link shows its source, method and confidence. Dashed = confidence below 1.'}

def entity_search(q, types='Person,Place,Event'):
    D = _onto(); q = (q or '').strip().lower(); ts = set(types.split(','))
    if not q: return []
    hits = [o for o in D['objs'].values() if o['type'] in ts and o['label'].lower().startswith(q)]
    hits.sort(key=lambda o: (len(o['label']), o['label'])); return [{'id': o['id'], 'label': o['label'], 'type': o['type']} for o in hits[:30]]

# ---------- family lineage ----------
def lineage(oid, up=3, down=3, spouses=True, max_nodes=400):
    D = _onto(); objs, edges, adj = D['objs'], D['edges'], D['adj']
    if oid not in objs or objs[oid]['type'] != 'Person': return {'error': 'unknown person'}
    up = max(0, min(int(up), 40)); down = max(0, min(int(down), 40)); max_nodes = max(20, min(int(max_nodes), 1200))
    gen = {oid: 0}; links = {}
    def rel_edges(n, rel):
        for k in adj.get(n, []):
            if edges[k]['rel'] == rel: yield k, edges[k]
    def add(n, g):
        if n in gen or n not in objs or len(gen) >= max_nodes: return False
        gen[n] = g; return True
    fr = [oid]
    for g in range(1, up + 1):
        nx = []
        for n in fr:
            for k, e in rel_edges(n, 'parent_of'):
                if e['dst'] == n:
                    if add(e['src'], -g): nx.append(e['src'])
                    if e['src'] in gen: links[k] = e
        fr = nx
    fr = [oid]
    for g in range(1, down + 1):
        nx = []
        for n in fr:
            for k, e in rel_edges(n, 'parent_of'):
                if e['src'] == n:
                    if add(e['dst'], g): nx.append(e['dst'])
                    if e['dst'] in gen: links[k] = e
        fr = nx
    if spouses:
        for n in list(gen):
            for k, e in rel_edges(n, 'spouse_of'):
                o = e['dst'] if e['src'] == n else e['src']
                add(o, gen[n])
                if o in gen: links[k] = e
    # parent links among included people (e.g. the spouse who is also a parent of an included child)
    for n in list(gen):
        for k, e in rel_edges(n, 'parent_of'):
            if e['src'] in gen and e['dst'] in gen: links[k] = e
    def P(n):
        o = objs[n]; pr = o['props']
        try: d = json.loads(pr or '{}')
        except Exception: d = {}
        unc = any(w in pr.lower() for w in ('uncertain', 'possibly', 'probably', 'identif'))
        return {'id': n, 'label': o['label'], 'gen': gen[n], 'uncertain': unc, 'gender': d.get('gender') or '', 'birth': d.get('birthYear'), 'death': d.get('deathYear')}
    return {'center': oid, 'truncated': len(gen) >= max_nodes, 'people': [P(n) for n in gen],
            'links': [{'a': e['src'], 'z': e['dst'], 'rel': e['rel'], 'confidence': e['confidence'], 'source': e['source_id'], 'method': e['method'], 'note': e['note']} for e in links.values()],
            'source': 'Theographic Bible Metadata family links (CC BY-SA 4.0) and app ontology edges. Dashed and "?" = a link with confidence below 1 or an identification the source gives as uncertain. Same-name people are kept apart.'}

def lineage_path(a, z, max_depth=80):
    """shortest parent/child path between two people (e.g. Abraham -> David)."""
    D = _onto(); edges, adj = D['edges'], D['adj']
    if a not in D['objs'] or z not in D['objs']: return {'error': 'unknown person'}
    prev = {a: None}; fr = [a]
    for _ in range(max_depth):
        nx = []
        for n in fr:
            for k in adj.get(n, []):
                e = edges[k]
                if e['rel'] != 'parent_of': continue
                o = e['dst'] if e['src'] == n else e['src']
                if o not in prev: prev[o] = (n, k); nx.append(o)
        if z in prev: break
        fr = nx
        if not fr: break
    if z not in prev: return {'path': []}
    path = []; n = z
    while n is not None: path.append(n); p = prev[n]; n = p[0] if p else None
    return {'path': path[::-1]}

# ---------- heatmaps (counts per chapter) ----------
def _norm_strong(s):
    s = (s or '').strip().upper()
    if len(s) >= 2 and s[0] in 'GH' and s[1:].rstrip('ABCDEFGHIJKLMNOPQRSTUVWXYZ').isdigit():
        num = s[1:].rstrip('ABCDEFGHIJKLMNOPQRSTUVWXYZ'); suf = s[1 + len(num):]
        return s[0] + num.zfill(4) + suf
    return None

def word_heat(term):
    b = _db('bible.sqlite'); B = _bible(); st = _norm_strong(term)
    lem = None
    if st:
        lem = b.execute('select strong, lemma, translit, gloss from lemma where strong=? or strong like ? order by length(strong) limit 1', (st, st + '%')).fetchone()
    else:
        t = (term or '').strip()
        if not t: return {'error': 'type a Strong\'s number (e.g. G26, H2617) or a Hebrew/Greek word or gloss'}
        lem = b.execute('select strong, lemma, translit, gloss from lemma where lemma=? or translit=? limit 1', (t, t)).fetchone() or \
              b.execute("select strong, lemma, translit, gloss from lemma where lower(gloss)=lower(?) or lower(gloss) like lower(?) order by length(gloss) limit 1", (t, t + '%')).fetchone()
        st = lem['strong'] if lem else None
    if not st: return {'error': 'no Strong\'s number or lemma matched "%s"' % term}
    base = st.rstrip('ABCDEFGHIJKLMNOPQRSTUVWXYZ') if not st[-1].isdigit() else st
    counts = defaultdict(int); n = 0
    for (osis,) in b.execute('select osis from word where strong=? or strong like ?', (st, base + '%')):
        k = _ck(osis)
        if k and k in B['chap']: counts[B['chap'][k]] += 1; n += 1
    return {'term': term, 'strong': st, 'lemma': dict(lem) if lem else None, 'occurrences': n, 'cells': [[i, c] for i, c in sorted(counts.items())],
            'source': 'Hebrew/Greek words with Strong\'s numbers: STEPBible TAHOT/TAGNT (CC BY 4.0). Counts are occurrences of the word per chapter; they show where a word appears, not what it means.'}

def theme_heat(theme):
    D = _onto(); B = _bible()
    if theme not in D['themes']: return {'error': 'unknown theme', 'themes': [{'id': k, 'label': v} for k, v in sorted(D['themes'].items(), key=lambda kv: kv[1])]}
    o = _db('ontology.sqlite'); counts = defaultdict(int); n = 0
    for (src,) in o.execute("select src from edge where rel='has_theme' and dst=?", (theme,)):
        k = _ck(src.replace('verse:', ''))
        if k and k in B['chap']: counts[B['chap'][k]] += 1; n += 1
    return {'theme': theme, 'label': D['themes'][theme], 'verses': n, 'cells': [[i, c] for i, c in sorted(counts.items())],
            'source': 'Theme tags in the app ontology (Grok extraction, method and confidence on each tag). The tags are an interpretive aid, not Scripture.'}

def themes():
    D = _onto(); return [{'id': k, 'label': v} for k, v in sorted(D['themes'].items(), key=lambda kv: kv[1])]

def topic_heat(entry_id):
    r = _db('reference.sqlite'); B = _bible()
    e = r.execute('select id, source_id, title from entry where id=?', (int(entry_id),)).fetchone()
    if not e: return {'error': 'unknown topic'}
    counts = defaultdict(int); n = 0
    for bk, ch in r.execute('select book, chapter from entry_ref where entry_id=?', (e['id'],)):
        k = (bk, int(ch)) if ch is not None else None
        if k and k in B['chap']: counts[B['chap'][k]] += 1; n += 1
    nm = {'nave': "Nave's Topical Bible (1896)", 'torrey': "Torrey's New Topical Textbook (1897)"}.get(e['source_id'], e['source_id'])
    return {'topic': e['id'], 'title': e['title'], 'source_id': e['source_id'], 'refs': n, 'cells': [[i, c] for i, c in sorted(counts.items())],
            'source': nm + ', public domain. The verse list is the compiler\'s choice, not a complete or neutral index.'}

def topic_search(q, src=''):
    r = _db('reference.sqlite'); q = (q or '').strip()
    if not q: return []
    srcs = ('nave', 'torrey') if src not in ('nave', 'torrey') else (src,)
    rows = r.execute('select id, source_id, title, n_refs from entry where source_id in (%s) and title like ? order by n_refs desc limit 30' % ','.join('?' * len(srcs)), srcs + (q + '%',)).fetchall()
    return [dict(x) for x in rows]

def handle(p, g):
    """dispatch /api/viz/* ; returns (status, payload)"""
    try:
        if p == '/api/viz/books': return 200, books_meta()
        if p == '/api/viz/xref-arcs': return 200, xref_arcs(g('level', 'chapter'), int(g('min_votes', 5) or 0), g('book', '') or '', int(g('limit', 60000) or 60000))
        if p == '/api/viz/links': return 200, curated_links(g('rels', 'quotes,fulfills,parallel_to,alludes_to'))
        if p == '/api/viz/xref-net': return 200, xref_net(g('osis', ''), int(g('hops', 2) or 2), int(g('min_votes', 10) or 0), int(g('per_node', 8) or 8), int(g('max_nodes', 160) or 160))
        if p == '/api/viz/entity-net': return 200, entity_net(g('id', ''))
        if p == '/api/viz/entities': return 200, {'items': entity_search(g('q', ''), g('types', 'Person,Place,Event'))}
        if p == '/api/viz/lineage': return 200, lineage(g('id', ''), int(g('up', 3) or 0), int(g('down', 3) or 0), g('spouses', '1') != '0', int(g('max', 400) or 400))
        if p == '/api/viz/lineage-path': return 200, lineage_path(g('a', ''), g('z', ''))
        if p == '/api/viz/word-heat': return 200, word_heat(g('q', ''))
        if p == '/api/viz/theme-heat': return 200, theme_heat(g('id', ''))
        if p == '/api/viz/themes': return 200, {'items': themes()}
        if p == '/api/viz/topic-heat': return 200, topic_heat(g('id', '0') or 0)
        if p == '/api/viz/topics': return 200, {'items': topic_search(g('q', ''), g('source', ''))}
    except (ValueError, TypeError) as ex:
        return 400, {'error': 'bad parameter: %s' % ex}
    return 404, {'error': 'unknown viz endpoint'}

