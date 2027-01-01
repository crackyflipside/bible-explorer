"""BE-10: "Ask local AI" under the Summary tab. Entity-scoped evidence for the existing Ask pipeline (ai.py): ALL of this entity's linked dictionary entries
(question-relevant passages, within a token budget), its key verses (from the summary and from the references inside the entries), ontology facts (through the planner
entity), and ESV Study Bible notes about it when the private db is present. The citation checker, modes and streaming are the normal ones (ai.py ENTITY HOOK).
Sources are picked up from the reference db, so newly imported encyclopedias take part with no code change. Open data only here; Study Bible notes come from the private db at ask time."""
import re, json, sqlite3
import refs

TAGS = re.compile(r'<[^>]+>')
STOPW = set('a an the of in on at to for and or but is was were are be been who what when where why how did does do about tell me his her their its it this that these those with from by as which whom give list say says said'.split())
def paras(html):
    t = html.replace('<br>', '\n').replace('</p>', '\n').replace('</div>', '\n'); t = TAGS.sub('', t)
    out = []
    for ln in t.split('\n'):
        ln = re.sub(r'\s+', ' ', ln).strip()
        if ln: out.append(ln)
    return out

class EntityAsk:
    def __init__(self, ref, geo, retriever, store, cfg=None):
        self.ref, self.geo, self.ret, self.s = ref, geo, retriever, store; self.c = cfg or {}
    def ok(self): return bool(self.ref and self.ref.available())
    # ---- resolve the entity the UI names
    def resolve(self, ent):
        if not isinstance(ent, dict) or not self.ok(): return None
        oid = str(ent.get('id') or '')[:80]
        card = self.ref.entity(oid or None, ent.get('label') or ent.get('name'), ent.get('type') or None)
        if card.get('error'): return None
        return {'id': card['id'] or oid, 'label': card['label'], 'type': (card.get('type') or ent.get('type') or '').lower(), 'card': card}
    def entries(self, oid):
        rows = self.ref.q('select l.entry_id, l.confidence, e.source_id, e.title from entry_link l join entry e on e.id=l.entry_id where l.object_id=?', (oid,)) if oid else []
        order = {x['id']: x['ord'] for x in self.ref._summary_tags()}      # source order from the summary config (new sources are picked up automatically)
        hi = [r for r in rows if r['confidence'] >= 0.8]; use = hi or rows
        return sorted(use, key=lambda r: (order.get(r['source_id'], 99), -r['confidence'], r['entry_id'])), not hi
    def _summary_row(self, oid):
        r = self.ref.sq('select verses, method from summaries where object_id=?', (oid,))
        return r[0] if r else None
    # ---- key verses: the summary's verses first, then the references that occur most in this entity's entries
    def key_verses(self, oid, limit=24):
        out = []; r = self._summary_row(oid)
        if r:
            for o in json.loads(r['verses'] or '[]'):
                if o not in out and self._exists(o): out.append(o)
        cnt = {}; first = {}
        ents, _ = self.entries(oid)
        for e in ents[:9]:
            for i, ln in enumerate(paras(self.ref.entry(e['entry_id'])['html'])):
                for b, c1, v1, c2, v2 in refs.find_refs(ln, limit=30):
                    o = '%s.%d.%d' % (b, c1, v1 or 1)
                    if self._exists(o): cnt[o] = cnt.get(o, 0) + 1; first.setdefault(o, len(first))
        for o in sorted(cnt, key=lambda o: (-cnt[o], first[o])):
            if o not in out: out.append(o)
            if len(out) >= limit: break
        return out[:limit]
    def _exists(self, o):
        try: return bool(self.s.q('select 1 from verse where osis=?', o))
        except Exception: return True
    def label(self, oid):
        r = self.ref.q('select label from entity where id=?', (oid,)); return r[0]['label'] if r else oid
    # ---- plan: the entity joins the planner's entities so ontology edges are gathered; its name joins the keywords
    def shape_plan(self, plan, ent):
        e = {'id': ent['id'], 'label': ent['label'], 'type': ent['type'] or 'person'}
        plan['entities'] = [e] + [x for x in plan.get('entities') or [] if x.get('id') != e['id']]
        words = [w.lower() for w in re.findall(r"[A-Za-z]{3,}", ent['label'])]
        plan['keywords'] = list(dict.fromkeys(words + list(plan.get('keywords') or [])))
        plan.setdefault('why', []).append('entity ask: %s' % ent['label'])
        return plan
    # ---- evidence items
    @staticmethod
    def _terms(q): return [w[:6] for w in (t.lower() for t in re.findall(r"[A-Za-z]{3,}", q or '')) if w not in STOPW]
    def _pick(self, ps, terms, cap):
        """opening paragraph(s) plus the passages that best match the question, in entry order, within `cap` characters"""
        if not ps: return ''
        chunks = []; cur = ''
        for ln in ps:                       # windows of ~700 chars at paragraph ends
            if len(cur) + len(ln) > 700 and cur: chunks.append(cur); cur = ''
            cur = (cur + ' | ' + ln) if cur else ln
        if cur: chunks.append(cur)
        sc = []
        for i, ch in enumerate(chunks):
            lo = ch.lower(); sc.append((sum(lo.count(t) for t in terms), i))
        take = {0}; used = len(chunks[0])
        for s, i in sorted(sc, key=lambda x: (-x[0], x[1])):
            if s <= 0 or i in take: continue
            if used + len(chunks[i]) > cap: continue
            take.add(i); used += len(chunks[i])
        for i in range(1, len(chunks)):          # fill any room left with the following text, in order
            if i in take or used + len(chunks[i]) > cap: continue
            if len(take) >= 1 and used >= cap * 0.6: break
            take.add(i); used += len(chunks[i])
        out = ''; last = -1
        for i in sorted(take):
            out += (' […] ' if out and i != last + 1 else (' ' if out else '')) + chunks[i]; last = i
        if len(out) > cap + 200: out = out[:cap + 200].rsplit(' ', 1)[0] + ' […]'
        if len(take) < len(chunks): out += ' […]'
        return out
    def evidence(self, ent, question, tok_budget=3600):
        """-> (items, meta). items are 'fact' lines (the same shape as the REF HOOK's, so citation checking treats them alike)."""
        oid = ent['id']; ents, low = self.entries(oid); items = []; terms = self._terms(question) + self._terms(ent['label'])[:0]
        if not ents: return items, {'entries': 0, 'low_confidence_links': low}
        per = max(900, min(2600, int(tok_budget * 3.6 / max(1, len(ents)))))
        for r in ents[:9]:
            e = self.ref.entry(r['entry_id']); ps = paras(e['html'])
            cap = per if r['source_id'] not in ('hitchcock',) else 300
            t = self._pick(ps, terms, cap); nm = e['source_name'].split(' (')[0]
            items.append({'kind': 'fact', 'id': 'ref:%s:%d' % (r['source_id'], r['entry_id']), 'ref': '%s, "%s"' % (nm, e['title']),
                          'text': '%s (%s, %d; a dated reference work, read as interpretation): %s' % (e['title'], nm, e['year'], t),
                          'why': 'reference work: %s %d, entry "%s" (interpretation)' % (nm, e['year'], e['title']), 'source_ids': [r['source_id']], 'entry_id': r['entry_id'], 'entity_scoped': True})
        return items, {'entries': len(items), 'low_confidence_links': low}
    def study_notes(self, ent, question, n=3):
        """ESV Study Bible notes about this entity (private db, only if present). Returns note items in the normal pack shape."""
        if not self.geo or not self.s.has_esv(): return []
        try: d = self.geo.place_study(ent['id'], limit=40)
        except Exception: return []
        terms = self._terms(question); notes = [x for x in d.get('notes') or [] if not str(x.get('kind', '')).startswith('outline')]
        notes.sort(key=lambda x: -sum((x.get('text') or '').lower().count(t) for t in terms))
        out = []
        for x in notes[:n]:
            it = self.ret.note_item(x['id'], 'ESV Study Bible note about %s' % ent['label'])
            if it: out.append(it)
        return out
