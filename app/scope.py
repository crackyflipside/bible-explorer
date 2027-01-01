"""Context filter for the Ask panel: extra chapters/books the user adds as context, beyond the open chapter.
A scope is {'mode': 'add' | 'only', 'items': [{'spec': ..., 'label': ...}]}.
  mode 'add'  = the chosen passages are added as candidate evidence (search still covers the whole Bible)
  mode 'only' = every search (planner refs, keyword, Strong's, semantic, notes, articles, ontology, geo) is restricted to the chosen scope
Specs: a typed reference ('Romans 9-11', 'Hebrews', 'Gen 12-22', 'Isaiah 53'), a group ('group:gospels', 'group:pentateuch', 'group:ot', 'group:nt', 'group:bible'),
'quick:book' (whole book of the open chapter), 'quick:author' (books by the same author as the open book, from ontology author_of edges, attribution shown),
'quick:parallel' (parallel passages of the open chapter: ontology parallel_to edges + the strongest OpenBible cross references).
Saved per conversation in conversations.sqlite (private, local)."""
import json, re
import refs
from books import BY_OSIS, ALIASES

GROUPS = {
    'gospels': ('All Gospels', ['Matt', 'Mark', 'Luke', 'John']),
    'pentateuch': ('Pentateuch', ['Gen', 'Exod', 'Lev', 'Num', 'Deut']),
    'ot': ('Old Testament', [b[1] for b in BY_OSIS.values() if b[3] == 'OT']),
    'nt': ('New Testament', [b[1] for b in BY_OSIS.values() if b[3] == 'NT']),
    'bible': ('Whole Bible', [b[1] for b in BY_OSIS.values()]),
}
GROUP_WORDS = {'gospels': 'gospels', 'all gospels': 'gospels', 'the gospels': 'gospels', 'pentateuch': 'pentateuch', 'torah': 'pentateuch',
               'ot': 'ot', 'old testament': 'ot', 'nt': 'nt', 'new testament': 'nt', 'bible': 'bible', 'whole bible': 'bible', 'all': 'bible'}
QUICK = {'quick:book': 'Whole book', 'quick:author': "Same author's books", 'quick:parallel': 'Parallel passages'}

def bname(b): return BY_OSIS[b][2]

class Scopes:
    entity_resolver = None; entity_label = None      # BE-10: set by ai.py: entity id -> key verse ids / label (the Summary tab's entity-scoped ask)
    def __init__(self, store):
        self.s = store; self._book_ids = {}
    # ---- books / ids
    def book_ids(self, b):
        if b not in self._book_ids: self._book_ids[b] = [r['osis'] for r in self.s.q('select osis from verse where book=? order by ord', b)]
        return self._book_ids[b]
    def open_book(self, open_ref):
        if not open_ref: return None
        m = re.match(r'^([1-3]?[A-Za-z]+)\.', str(open_ref))
        if m and m.group(1) in BY_OSIS: return m.group(1)
        try: return refs.parse(str(open_ref))[0]
        except ValueError:
            return ALIASES.get(re.sub(r'[\s.]', '', str(open_ref)).lower())
    def open_chapter_ids(self, open_ref):
        if not open_ref: return []
        try: ids = self.s.resolve(str(open_ref))
        except Exception: return []
        if ids:
            b, c = ids[0].split('.')[:2]
            return [r['osis'] for r in self.s.q('select osis from verse where book=? and chapter=? order by ord', b, int(c))]
        return []
    # ---- parsing one spec -> list of (start_osis, end_osis, label)
    def resolve_spec(self, spec, open_ref=None):
        spec = str(spec or '').strip()
        if not spec: raise ValueError('empty context')
        low = spec.lower()
        if low.startswith('group:'):
            g = low[6:]
            if g not in GROUPS: raise ValueError('unknown group "%s"' % spec)
            return [(self.book_ids(b)[0], self.book_ids(b)[-1], bname(b)) for b in GROUPS[g][1] if self.book_ids(b)]
        if low.startswith('quick:'):
            return self.quick(low, open_ref)[0]
        if low.startswith('entity:'):          # BE-10: 'entity:person:aaron' = the key verses of that person/place/group (from its dictionary summary and entries)
            ids = self.entity_resolver(spec[7:]) if self.entity_resolver else []
            if not ids: raise ValueError('No key verses are recorded for "%s".' % spec[7:])
            return [(o, o, None) for o in ids]
        if low in GROUP_WORDS:
            return self.resolve_spec('group:' + GROUP_WORDS[low], open_ref)
        b = ALIASES.get(re.sub(r'[\s.]', '', spec).lower())
        if b: ids = self.book_ids(b); return [(ids[0], ids[-1], bname(b))]
        try: ids = self.s.resolve(spec)
        except ValueError as ex: raise ValueError(str(ex))
        if not ids: raise ValueError('No verses found for "%s".' % spec[:60])
        return [(ids[0], ids[-1], None)]
    def label_for(self, spec, open_ref=None):
        low = str(spec).lower()
        if low.startswith('group:'): return GROUPS[low[6:]][0]
        if low.startswith('quick:'): return self.quick(low, open_ref)[1]
        if low.startswith('entity:'): return 'About ' + (self.entity_label(spec[7:]) if self.entity_label else spec[7:])
        rs = self.resolve_spec(spec, open_ref)
        if len(rs) == 1:
            a, z, lab = rs[0]
            if lab: return lab
            return self.span(a, z)
        return ', '.join(self.span(a, z) for a, z, _ in rs)
    def span(self, a, z):
        if a == z: return refs.label(a)
        ab, ac, av = a.split('.'); zb, zc, zv = z.split('.')
        first = self.book_ids(ab)[0]; last = self.book_ids(zb)[-1]
        if ab == zb and a == first and z == last: return bname(ab)
        if ab == zb and ac == zc and a == self.chapter_first(ab, ac) and z == self.chapter_last(ab, ac): return '%s %s' % (bname(ab), ac)
        if ab == zb and a == self.chapter_first(ab, ac) and z == self.chapter_last(zb, zc): return '%s %s–%s' % (bname(ab), ac, zc)
        return refs.span_label(a, z)
    def chapter_first(self, b, c): return self.s.q('select osis from verse where book=? and chapter=? order by ord limit 1', b, int(c))[0]['osis']
    def chapter_last(self, b, c): return self.s.q('select osis from verse where book=? and chapter=? order by ord desc limit 1', b, int(c))[0]['osis']
    # ---- quick picks that depend on the open chapter
    def quick(self, q, open_ref):
        b = self.open_book(open_ref)
        if not b: raise ValueError('Open a chapter first to use this quick pick.')
        if q == 'quick:book':
            ids = self.book_ids(b); return [(ids[0], ids[-1], bname(b))], 'Whole book: %s' % bname(b), None
        if q == 'quick:author':
            books, who = self.author_books(b)
            if not books: raise ValueError('No other books are linked to the author of %s.' % bname(b))
            return [(self.book_ids(x)[0], self.book_ids(x)[-1], bname(x)) for x in books], "Same author: " + ', '.join(bname(x) for x in books), who
        if q == 'quick:parallel':
            rs = self.parallels(open_ref)
            if not rs: raise ValueError('No parallel passages are recorded for this chapter.')
            return rs, 'Parallel passages: ' + ', '.join(self.span(a, z) for a, z, _ in rs), None
        raise ValueError('unknown quick pick')
    def author_books(self, b):
        """books sharing an author with b (ontology author_of, disputed links skipped). Returns ([books incl. b], attribution text)."""
        if not self.s.onto_ok(): return [], None
        auth = {}
        for r in self.s.q("select e.src, e.dst, e.props, e.attribution, o.label from onto.edge e join onto.object o on o.id=e.src where e.rel='author_of'"):
            bk = r['dst'].split(':')[-1].split('.')[0]
            st = (json.loads(r['props'] or '{}') or {}).get('status')
            if st == 'disputed': continue
            auth.setdefault(r['src'], {'name': r['label'], 'books': set(), 'att': set()})
            auth[r['src']]['books'].add(bk)
            if r['attribution']: auth[r['src']]['att'].add(r['attribution'])
        cands = [a for a in auth.values() if b in a['books'] and len(a['books']) > 1]
        if not cands: return [], None
        best = max(cands, key=lambda a: len(a['books']))
        order = list(BY_OSIS)
        books = sorted((x for x in best['books'] if x in BY_OSIS), key=order.index)
        att = 'Author in the ontology: %s. Attribution is recorded per book (accepted, traditional or disputed); see the ontology card.' % best['name']
        return books, att
    def parallels(self, open_ref, max_n=6):
        ch = self.open_chapter_ids(open_ref)
        if not ch: return []
        chs = set(ch); out = []
        def add(a, z):
            if not a or a in chs: return
            try: lo = self.s.q('select ord from verse where osis=?', a)[0]['ord']
            except Exception: return
            for x in out:
                if x[0] <= lo <= x[1] or a.split('.')[:2] == x[2].split('.')[:2]: return
            z = z if z and self.s.q('select 1 from verse where osis=?', z) else a
            zlo = self.s.q('select ord from verse where osis=?', z)[0]['ord']
            out.append((lo, max(lo, zlo), a, z))
        if self.s.onto_ok():
            vids = ['verse:' + o for o in ch]; ph = ','.join('?' * len(vids))
            for r in self.s.q("select src, dst, ref_start, ref_end, props from onto.edge where rel='parallel_to' and (src in (%s) or dst in (%s))" % (ph, ph), *vids, *vids):
                p = json.loads(r['props'] or '{}') or {}
                if r['src'][6:] in chs: add(r['dst'][6:], p.get('target_end'))
                else: add(r['ref_start'] or r['src'][6:], r['ref_end'])
        votes = {}
        for o in ch:
            for x in self.s.xrefs(o, 20, 4)['items']:
                votes[(x['to'], x.get('to_end') or x['to'])] = votes.get((x['to'], x.get('to_end') or x['to']), 0) + x['votes']
        for (a, z), _ in sorted(votes.items(), key=lambda kv: -kv[1]):
            if len(out) >= max_n: break
            add(a, z)
        out.sort(key=lambda x: x[0])
        return [(a, z, None) for _, _, a, z in out[:max_n]]
    # ---- whole scope
    def normalize(self, raw):
        """request/saved scope -> {'mode', 'items':[{'spec','label'}]} or None"""
        if not raw: return None
        if isinstance(raw, str): raw = {'items': [x for x in re.split(r'[;,]', raw) if x.strip()]}
        if isinstance(raw, list): raw = {'items': raw}
        mode = 'only' if str(raw.get('mode') or 'add').lower() in ('only', 'only_within', 'restrict') else 'add'
        items = []
        for it in raw.get('items') or []:
            spec = it.get('spec') if isinstance(it, dict) else it
            if spec and str(spec).strip(): items.append({'spec': str(spec).strip()[:80]})
        return {'mode': mode, 'items': items[:20]} if items else None
    def build(self, raw, open_ref=None):
        """-> scope dict with resolved verse id set, or None"""
        sc = self.normalize(raw)
        if not sc: return None
        ids, items, notes, errors = set(), [], [], []
        for it in sc['items']:
            try:
                rs = self.resolve_spec(it['spec'], open_ref); lab = self.label_for(it['spec'], open_ref)
                if str(it['spec']).lower() == 'quick:author':
                    a = self.quick('quick:author', open_ref)[2]
                    if a: notes.append(a)
            except (ValueError, IndexError) as ex:
                errors.append(str(ex)); continue
            mine = set()
            for a, z, _ in rs: mine.update(self.range_ids(a, z))
            ids |= mine; items.append({'spec': it['spec'], 'label': lab, 'verses': len(mine)})
        if not items: return {'mode': sc['mode'], 'items': [], 'ids': set(), 'errors': errors, 'notes': notes, 'empty': True}
        return {'mode': sc['mode'], 'items': items, 'ids': ids, 'errors': errors, 'notes': notes,
                'label': ('Only within: ' if sc['mode'] == 'only' else 'Added context: ') + '; '.join(i['label'] for i in items)}
    def range_ids(self, a, z):
        o = {r['osis']: r['ord'] for r in self.s.q('select osis, ord from verse where osis in (?, ?)', a, z)}
        if a not in o or z not in o: return [a]
        return [r['osis'] for r in self.s.q('select osis from verse where ord between ? and ? order by ord', min(o[a], o[z]), max(o[a], o[z]))]
    def quick_picks(self, open_ref):
        out = []
        for q, name in QUICK.items():
            try:
                rs, lab, att = self.quick(q, open_ref)
                out.append({'spec': q, 'name': name, 'label': lab, 'available': True, 'attribution': att})
            except ValueError as ex: out.append({'spec': q, 'name': name, 'available': False, 'reason': str(ex)})
        for g, (lab, _) in GROUPS.items(): out.append({'spec': 'group:' + g, 'name': lab, 'label': lab, 'available': True})
        return out
