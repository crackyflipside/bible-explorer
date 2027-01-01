"""Evidence gathering for the Ask panel: turns a plan (planner.py) and an answer mode (modes.py) into a budgeted evidence pack.
Sources: named ranges in full (ranked, never just the first 12 verses), Strong's occurrences, ontology edges (quotes, alludes_to, fulfills,
parallel_to, participant_in, parent_of, sibling_of, spouse_of, occurred_at, described_in, occurs_in), OpenBible cross references,
keyword search (book names are never keywords), semantic search (embed.py), and full-text + semantic search over ESV Study Bible notes and articles
(private db, PC only; labelled as Crossway's interpretation).
Pack items: {'kind': 'verse'|'note'|'article'|'fact'|'word'|'heading', 'id', 'ref', 'why', 'score', ...}. Verses carry KJV + WEB (+ ESV when the private import exists)."""
import json, re, time
import refs
from pathlib import Path
from embed import rrf
from store import STOP

def toks(s): return int(len(str(s)) / 3.6) + 1
def vid(o): return 'verse:' + o
def osis_of(v): return v[6:] if v.startswith('verse:') else v
def clean(s): return re.sub(r'\s+', ' ', s or '').strip()

class Retriever:
    def __init__(self, store, semantic=None, cfg=None):
        self.s = store; self.sem = semantic; self.c = cfg or {}; self._ord = {}
    # ---- small helpers
    def ord(self, osis):
        if osis not in self._ord:
            r = self.s.q('select ord from verse where osis=?', osis); self._ord[osis] = r[0]['ord'] if r else None
        return self._ord[osis]
    def range_all(self, a, z):
        lo, hi = self.ord(a), self.ord(z)
        if lo is None or hi is None: return [a]
        return [r['osis'] for r in self.s.q('select osis from verse where ord between ? and ? order by ord', lo, hi)]
    def priv(self, table):
        """schema holding a private table: the merged esv db first, then the separate ontology-esv db"""
        for sch, ok in (('esv', self.s.has_esv()), ('oesv', self.s.has_oesv())):
            if not ok: continue
            try:
                if self.s.q("select 1 from %s.sqlite_master where name=?" % sch, table): return sch
            except Exception: pass
        return None
    def fts(self, table_sql, terms, limit, extra='', args=()):
        rows = []
        if not terms: return rows
        for fq in ('"%s"' % ' '.join(terms), ' AND '.join(terms), ' OR '.join(terms)) if len(terms) > 1 else ('"%s"' % terms[0],):
            try: got = self.s.q(table_sql % (extra,), fq, *args, limit)
            except Exception: continue
            for r in got:
                if len(rows) < limit and r not in rows: rows.append(r)
            if len(rows) >= limit: break
        return rows
    # ---- gatherers; each returns ranked lists of verse ids (osis) or items
    def g_keyword(self, terms, books, testament=None, limit=40):
        if not terms: return []
        where, args = '', []
        if books: where = " and f.osis glob ?" if len(books) == 1 else ''; args = [books[0] + '.*'] if len(books) == 1 else []
        out = []
        for tr in ('WEB', 'KJV'):
            sql = "select f.osis from verse_fts f where verse_fts match ? and f.translation='%s'%%s order by bm25(verse_fts) limit ?" % tr
            for r in self.fts(sql, terms, limit, where, tuple(args)):
                if r['osis'] not in out and self._testament_ok(r['osis'], testament): out.append(r['osis'])
        return out
    def _testament_ok(self, osis, t):
        if not t: return True
        o = self.ord(osis); return o is not None and ((o >= 23146) if t == 'NT' else (o < 23146))
    def g_semantic(self, text, corpus='verses', k=30, books=None, testament=None):
        if not self.sem: return []
        allow = None
        if books or testament:
            bs = set(books or [])
            def allow(i, bs=bs, t=testament):
                o = i[6:] if i.startswith('verse:') else i
                if corpus == 'verses':
                    return (not bs or o.split('.')[0] in bs) and self._testament_ok(o, t)
                return True
        try: return [i for i, _ in self.sem.search(text, corpus, k, allow=allow)]
        except Exception as ex: self.sem_error = str(ex); return []
    def g_strongs(self, strongs, within=None, limit=400):
        if not strongs: return [], {}
        ph = ','.join('?' * len(strongs))
        rows = self.s.q('select osis, strong, surface, translit, gloss from word where strong in (%s) order by rowid' % ph, *strongs)
        occ = {}
        for r in rows: occ.setdefault(r['osis'], []).append(r)
        ids = list(occ)
        if within: ids = [o for o in ids if o in within] + [o for o in ids if o not in within]
        return ids[:limit], occ
    def word_cards(self, strongs):
        out = []
        for s in strongs:
            lx = self.s.q('select strong, lang, lemma, translit, gloss, definition from lemma where strong=?', s)
            if not lx: continue
            l = lx[0]; n = self.s.q('select count(*) n, count(distinct osis) v from word where strong=?', s)[0]
            gl = self.s.q('select gloss, count(*) n from word where strong=? group by gloss order by n desc limit 8', s)
            bk = self.s.q("select substr(osis, 1, instr(osis, '.') - 1) b, count(*) n from word where strong=? group by b order by n desc limit 8", s)
            d = clean(re.sub(r'<[^>]+>', ' ', l['definition'] or ''))[:500]
            text = '%s %s (%s), %s; gloss "%s". %d occurrences in %d verses. Glosses in context: %s. Most frequent in: %s. Lexicon: %s' % (
                s, l['lemma'], l['translit'], 'Hebrew' if l['lang'] == 'hbo' else 'Aramaic' if l['lang'] == 'arc' else 'Greek', l['gloss'], n['n'], n['v'],
                ', '.join('%s (%d)' % (g['gloss'], g['n']) for g in gl), ', '.join('%s %d' % (b['b'], b['n']) for b in bk), d)
            out.append({'kind': 'word', 'id': 'lemma:' + s, 'strong': s, 'ref': s, 'text': text, 'why': "Strong's lexicon card (STEPBible, CC BY)", 'source_ids': ['src:stepbible-tbesh' if s[0] == 'H' else 'src:stepbible-tbesg']})
        return out
    def g_edges(self, verse_ids, rels, both=True, limit=200):
        """ontology edges touching these verses -> [(other_osis, rel, this_osis, edge_row)]"""
        if not verse_ids: return []
        vids = [vid(o) for o in verse_ids]; out = []
        for sch in ('onto', 'oesv'):
            if (sch == 'onto' and not self.s.onto_ok()) or (sch == 'oesv' and not self.s.oesv_ok()): continue
            for i in range(0, len(vids), 400):
                chunk = vids[i:i + 400]; ph = ','.join('?' * len(chunk)); rp = ','.join('?' * len(rels))
                for e in self.s.q("select src, rel, dst, ref_start, ref_end, props, attribution, method, source_id, note from %s.edge where src in (%s) and rel in (%s) limit ?" % (sch, ph, rp), *chunk, *rels, limit):
                    if e['dst'].startswith('verse:'):
                        tgt_end = (json.loads(e['props'] or '{}') or {}).get('target_end') or osis_of(e['dst'])
                        out.append((osis_of(e['dst']), e['rel'], osis_of(e['src']), e, tgt_end))
                    elif e['dst'].startswith('prophecy:'): out.append((e['dst'], e['rel'], osis_of(e['src']), e, None))
                if both:
                    for e in self.s.q("select src, rel, dst, ref_start, ref_end, props, attribution, method, source_id, note from %s.edge where dst in (%s) and rel in (%s) limit ?" % (sch, ph, rp), *chunk, *rels, limit):
                        if e['src'].startswith('verse:'): out.append((osis_of(e['src']), e['rel'], osis_of(e['dst']), e, e['ref_end'] or osis_of(e['src'])))
        return out
    def entity_facts(self, ent, max_rel=30):
        """A short card for one ontology object + its related verse ids (ranked)."""
        oid = ent['id']; facts, verses = [], []
        o = self.s.q('select id, type, label, subtype, props, source_id, method from onto.object where id=?', oid)
        if not o: return facts, verses
        o = o[0]; p = json.loads(o['props'] or '{}')
        al = [a['name'] for a in self.s.q('select distinct name from onto.alias where object_id=? limit 6', oid)]
        lines = ['%s (%s%s)' % (o['label'], o['type'], ', ' + o['subtype'] if o['subtype'] else '')]
        if al: lines.append('also: ' + ', '.join(al))
        for k in ('description', 'claim', 'comment', 'promise', 'fulfilment', 'dates_note'):
            if p.get(k): lines.append('%s: %s' % (k, clean(str(p[k]))[:200]))
        rels = self.s.q("""select e.rel, e.src, e.dst, e.ref_start, e.ref_end, e.attribution, e.method, o2.label ol, o2.type ot, o2.id oid from onto.edge e
              join onto.object o2 on o2.id = case when e.src=? then e.dst else e.src end
              where (e.src=? or e.dst=?) and e.rel not in ('occurs_in','described_in','cross_references','has_theme','uses_divine_name','same_as') limit ?""", oid, oid, oid, max_rel)
        for r in rels:
            ref = (' [%s]' % refs.label(r['ref_start'])) if r['ref_start'] and r['ref_start'].count('.') == 2 else ''
            att = ' (attributed: %s)' % r['attribution'] if r['attribution'] else ''
            if r['src'] == oid: lines.append('%s %s%s%s' % (r['rel'].replace('_', ' '), r['ol'], ref, att))
            else: lines.append('%s %s this%s%s' % (r['ol'], r['rel'].replace('_', ' '), ref, att))
            if r['ref_start'] and r['ref_start'].count('.') == 2: verses.append(r['ref_start'])
        vrows = self.s.q("select dst from onto.edge where src=? and rel in ('occurs_in','described_in') order by rowid", oid)
        verses += [osis_of(r['dst']) for r in vrows if r['dst'].startswith('verse:')]
        facts.append({'kind': 'fact', 'id': oid, 'ref': o['label'], 'text': '; '.join(lines)[:1400], 'why': 'ontology card (%s; %s)' % (o['source_id'], o['method']),
                      'source_ids': [o['source_id']], 'related': [r['oid'] for r in rels]})
        return facts, list(dict.fromkeys(verses))
    def events_of(self, oid, limit=40):
        """events a person/place takes part in, ordered by Theographic start date when present"""
        rows = self.s.q("""select o.id, o.label, o.props from onto.edge e join onto.object o on o.id = e.dst where e.src=? and e.rel='participant_in'
                           union select o.id, o.label, o.props from onto.edge e join onto.object o on o.id = e.src where e.dst=? and e.rel='occurred_at' limit ?""", oid, oid, limit)
        def key(r):
            try: return float(json.loads(r['props'] or '{}').get('startDate') or 0)
            except Exception: return 0
        return sorted(rows, key=key)
    def event_card(self, eid):
        e = self.s.q('select id, label, props, source_id from onto.object where id=?', eid)
        if not e: return None, []
        e = e[0]; p = json.loads(e['props'] or '{}')
        vs = [osis_of(r['dst']) for r in self.s.q("select dst from onto.edge where src=? and rel in ('described_in','occurs_in') order by rowid", eid) if r['dst'].startswith('verse:')]
        places = [r['label'] for r in self.s.q("select o.label from onto.edge x join onto.object o on o.id=x.dst where x.src=? and x.rel='occurred_at'", eid)]
        who = [r['label'] for r in self.s.q("select o.label from onto.edge x join onto.object o on o.id=x.src where x.dst=? and x.rel='participant_in' limit 8", eid)]
        bits = [e['label']]
        if p.get('startDate'): bits.append('date (one reconstruction): %s' % p['startDate'])
        if places: bits.append('at ' + ', '.join(places))
        if who: bits.append('with ' + ', '.join(who))
        if vs: bits.append('passages: ' + ', '.join(self.spans(vs)[:6]))
        return {'kind': 'fact', 'id': eid, 'ref': e['label'], 'text': '; '.join(bits), 'why': 'ontology event (%s)' % e['source_id'], 'source_ids': [e['source_id']]}, vs
    def spans(self, ids):
        """canonical-order verse ids -> compact span labels"""
        ids = sorted(set(ids), key=lambda o: self.ord(o) or 0); out = []; start = prev = None
        for o in ids:
            if start and self.ord(o) == (self.ord(prev) or -9) + 1 and o.split('.')[0] == prev.split('.')[0]: prev = o; continue
            if start: out.append(refs.span_label(start, prev))
            start = prev = o
        if start: out.append(refs.span_label(start, prev))
        return out
    def g_family(self, oid):
        rows = self.s.q("""select e.rel, e.src, e.dst, e.props, e.ref_start, o.label sl, o2.label dl from onto.edge e join onto.object o on o.id=e.src join onto.object o2 on o2.id=e.dst
                           where (e.src=? or e.dst=?) and e.rel in ('parent_of','spouse_of','sibling_of') limit 80""", oid, oid)
        lines, kids = [], []
        for r in rows:
            role = (json.loads(r['props'] or '{}') or {}).get('role')
            lines.append('%s %s%s %s' % (r['sl'], r['rel'].replace('_', ' '), ' (%s)' % role if role else '', r['dl']))
            if r['rel'] == 'parent_of' and r['src'] == oid: kids.append(r['dst'])
        return lines, kids
    def notes_cover(self, osis, limit=3):
        sch = self.priv('study_note')
        if not sch: return []
        o = self.ord(osis)
        if o is None: return []
        return self.s.q("""select n.id, n.start_osis, n.end_osis, n.kind, n.title, n.text from %s.study_note n join verse s on s.osis = n.start_osis join verse e on e.osis = n.end_osis
                           where s.ord <= ? and e.ord >= ? and n.kind != 'outline' order by (e.ord - s.ord), n.id limit ?""" % sch, o, o, limit)
    def g_notes_fts(self, terms, limit=12):
        sch = self.priv('study_note_fts')
        if not sch or not terms: return []
        return [r['id'] for r in self.fts("select id from %s.study_note_fts where study_note_fts match ?%%s order by bm25(study_note_fts) limit ?" % sch, terms, limit)]
    def g_articles_fts(self, terms, limit=8):
        sch = self.priv('article_fts')
        if not sch or not terms: return []
        return [r['id'] for r in self.fts("select id from %s.article_fts where article_fts match ?%%s order by bm25(article_fts, 4.0, 1.0) limit ?" % sch, terms, limit)]
    def note_item(self, nid, why):
        sch = self.priv('study_note')
        r = self.s.q('select id, start_osis, end_osis, kind, title, text from %s.study_note where id=?' % sch, nid) if sch else []
        if not r: return None
        r = r[0]; rng = refs.span_label(r['start_osis'], r['end_osis']) if r['start_osis'] != r['end_osis'] else refs.label(r['start_osis'])
        txt = clean(r['text']); cap = int(self.c.get('note_chars', 1100)); txt = txt[:cap] + (' …' if len(txt) > cap else '')
        return {'kind': 'note', 'note': True, 'id': r['id'], 'nid': r['id'], 'ref': rng, 'range': rng, 'start': r['start_osis'], 'end': r['end_osis'], 'text': txt,
                'why': why, 'source_ids': ['esvsb']}
    def article_item(self, sec_id, why):
        sch = self.priv('article_section'); base = sec_id.split('~')[0]; part = int(sec_id.split('~')[1]) if '~' in sec_id else None
        r = self.s.q('select s.id, s.title st, s.text, a.title at, a.id aid from %s.article_section s join %s.article a on a.id=s.article_id where s.id=?' % (sch, sch), base) if sch else []
        if not r: return None
        r = r[0]; txt = clean(r['text']); cap = int(self.c.get('article_chars', 1400))
        if part is not None:
            parts, cur = [], ''
            for sent in re.split(r'(?<=[.!?])\s+', txt):
                if len(cur) + len(sent) > 1400 and cur: parts.append(cur); cur = ''
                cur += (' ' if cur else '') + sent
            if cur or not parts: parts.append(cur)
            txt = parts[min(part, len(parts) - 1)]
        txt = txt[:cap] + (' …' if len(txt) > cap else '')
        return {'kind': 'article', 'note': True, 'id': sec_id, 'article_id': r['aid'], 'ref': '%s: %s' % (clean(r['at']), clean(r['st'])), 'title': clean(r['at']), 'section': clean(r['st']),
                'text': txt, 'why': why, 'source_ids': ['esvsb']}
    def headings(self, ids):
        sch = self.priv('esv_heading')
        if not sch or not ids: return {}
        out = {}
        for i in range(0, len(ids), 500):
            ch = ids[i:i + 500]
            for r in self.s.q('select osis, text from %s.esv_heading where osis in (%s) order by seq' % (sch, ','.join('?' * len(ch))), *ch): out.setdefault(r['osis'], r['text'])
        return out
    def footnotes(self, ids):
        sch = self.priv('esv_footnote')
        if not sch or not ids: return {}
        out = {}
        for r in self.s.q('select osis, text from %s.esv_footnote where osis in (%s)' % (sch, ','.join('?' * len(ids))), *ids): out.setdefault(r['osis'], []).append(clean(r['text'])[:200])
        return out
    def places_in(self, ids):
        out = {}
        for i in range(0, len(ids), 500):
            ch = ids[i:i + 500]
            for r in self.s.q('select pv.osis, p.name from place_verse pv join place p on p.id = pv.place_id where pv.osis in (%s)' % ','.join('?' * len(ch)), *ch):
                out.setdefault(r['osis'], []).append(r['name'])
        return out

    # ---- the pack
    FAMILY = re.compile(r'\b(?:sons?|daughters?|children|mothers?|fathers?|wi(?:fe|ves)|brothers?|sisters?|genealog\w*|descendants?|family|tribes?|parents?)\b', re.I)
    def nt_start(self):
        if not hasattr(self, '_nt'): self._nt = self.ord('Matt.1.1') or 23146
        return self._nt
    def _testament_ok(self, osis, t):
        if not t: return True
        o = self.ord(osis); return o is not None and ((o >= self.nt_start()) if t == 'NT' else (o < self.nt_start()))
    def _ords(self, ids):
        ids = list(ids); out = {}
        for i in range(0, len(ids), 500):
            ch = ids[i:i + 500]
            for r in self.s.q('select osis, ord from verse where osis in (%s)' % ','.join('?' * len(ch)), *ch): out[r['osis']] = r['ord']
        return out
    def _scope_ords(self, sids):
        return sorted(self._ords(sids).values())
    def notes_in_scope(self, note_ids, sids, _=None):
        """study notes whose verse range overlaps the scope"""
        import bisect
        sch = self.priv('study_note')
        if not sch or not note_ids: return []
        so = self._scope_ords(sids); keep = set()
        for i in range(0, len(note_ids), 400):
            ch = note_ids[i:i + 400]
            for r in self.s.q("""select n.id, s.ord so, e.ord eo from %s.study_note n join verse s on s.osis=n.start_osis join verse e on e.osis=n.end_osis
                                 where n.id in (%s)""" % (sch, ','.join('?' * len(ch))), *ch):
                j = bisect.bisect_left(so, r['so'])
                if j < len(so) and so[j] <= r['eo']: keep.add(r['id'])
        return [n for n in note_ids if n in keep]
    def articles_in_scope(self, sec_ids, sids):
        """article sections linked (article_link) to a verse in the scope"""
        import bisect
        sch = self.priv('article_link')
        if not sch or not sec_ids: return []
        so = self._scope_ords(sids); keep = set()
        for i in range(0, len(sec_ids), 300):
            ch = sec_ids[i:i + 300]
            for r in self.s.q("""select l.section_id sid, s.ord so, e.ord eo from %s.article_link l join verse s on s.osis=l.to_start join verse e on e.osis = coalesce((select osis from verse where osis = l.to_end), (select v.osis from verse v where cast(substr(substr(l.to_start, instr(l.to_start, '.') + 1), instr(substr(l.to_start, instr(l.to_start, '.') + 1), '.') + 1) as integer) = 1 and cast(substr(substr(l.to_end, instr(l.to_end, '.') + 1), instr(substr(l.to_end, instr(l.to_end, '.') + 1), '.') + 1) as integer) < 999 and substr(l.to_end, 1, instr(l.to_end, '.') - 1) = substr(l.to_start, 1, instr(l.to_start, '.') - 1) and cast(substr(substr(l.to_end, instr(l.to_end, '.') + 1), 1, instr(substr(l.to_end, instr(l.to_end, '.') + 1), '.') - 1) as integer) = cast(substr(substr(l.to_start, instr(l.to_start, '.') + 1), 1, instr(substr(l.to_start, instr(l.to_start, '.') + 1), '.') - 1) as integer) and cast(substr(substr(l.to_end, instr(l.to_end, '.') + 1), instr(substr(l.to_end, instr(l.to_end, '.') + 1), '.') + 1) as integer) >= cast(substr(substr(l.to_start, instr(l.to_start, '.') + 1), 1, instr(substr(l.to_start, instr(l.to_start, '.') + 1), '.') - 1) as integer) and v.book = substr(l.to_end, 1, instr(l.to_end, '.') - 1) and v.chapter = cast(substr(substr(l.to_end, instr(l.to_end, '.') + 1), instr(substr(l.to_end, instr(l.to_end, '.') + 1), '.') + 1) as integer) order by v.verse desc limit 1), (select v.osis from verse v where v.book = substr(l.to_end, 1, instr(l.to_end, '.') - 1) and v.chapter = cast(substr(substr(l.to_end, instr(l.to_end, '.') + 1), 1, instr(substr(l.to_end, instr(l.to_end, '.') + 1), '.') - 1) as integer) order by v.verse desc limit 1))
                                 where l.section_id in (%s)""" % (sch, ','.join('?' * len(ch))), *ch):
                j = bisect.bisect_left(so, r['so'])
                if j < len(so) and so[j] <= r['eo']: keep.add(r['sid'])
        return [n for n in sec_ids if n in keep]
    def facts_in_scope(self, facts, sids):
        """ontology facts: drop lines that point only to verses outside the scope (edge facts), keep cards"""
        out = []
        for f in facts:
            if f.get('small'):
                vs = [refs_o for refs_o in re.findall(r'verse:([\w.]+)', str(f.get('id', '')))]
                if vs and not any(v in sids for v in vs): continue
            out.append(f)
        return out

    def rank_within(self, question, ids, terms, plan):
        """ids (canonical order) ranked by relevance to the question: semantic + keyword (+ Strong's occurrences)."""
        if not ids: return []
        idset = set(ids); sem = []; kw = []
        if self.sem:
            try: sem = [i for i, _ in self.sem.search(question, 'verses', len(ids), only=ids)]
            except Exception: pass
        if terms:
            kw = [o for o in self.g_keyword(terms, None, None, 400) if o in idset]
        occ = [o for o in self.g_strongs(plan.get('strongs'))[0] if o in idset] if plan.get('strongs') else []
        r = [o for o, _ in rrf(sem, kw, occ, weights=[1.0, 1.0, 2.0])]
        return r + [o for o in ids if o not in set(r)]

    # ---- BE-23: topical seeds (hand-curated theme seeds + Nave/Torrey/dictionary topic verses ranked by meaning) and note -> explained verse
    _SEEDS = None
    def theme_seeds(self, question):
        if Retriever._SEEDS is None:
            try:
                import json
                Retriever._SEEDS = {k: v for k, v in json.loads((Path(self.s.path).parent / 'theme_seeds.json').read_text(encoding='utf-8')).items() if not k.startswith('_')}
            except Exception: Retriever._SEEDS = {}
        out = []
        for k, t in Retriever._SEEDS.items():
            if re.search(t['match'], question or '', re.I): out.append((k, t['verses']))
        return out
    TOPIC_SRCS = ('nave', 'torrey', 'easton', 'isbe', 'tyndale', 'smith', 'schaffd', 'amtract')
    def topic_verses(self, question, terms, k=40):
        """Verses the topical works (Nave, Torrey, the dictionaries) list under topics named by the question's words; ranked by how many works list
        the verse, how often it is cross-referenced, and how close it is in meaning to the question."""
        rp = Path(self.s.path).parent / 'reference.sqlite'
        if not rp.is_file() or not terms: return []
        try:
            import sqlite3, math
            c = sqlite3.connect('file:%s?mode=ro' % rp, uri=True)
            stems = {t.lower()[:6] for t in terms if len(t) >= 4}
            srcs = {}
            ph = ','.join('?' * len(self.TOPIC_SRCS))
            for st in stems:
                for eid, src, title in c.execute('select id, source_id, title from entry where source_id in (%s) and lower(title) like ?' % ph, (*self.TOPIC_SRCS, st + '%')):
                    if len(title.split()) > 2: continue
                    for (o,) in c.execute('select distinct osis from entry_ref where entry_id=?', (eid,)): srcs.setdefault(o, set()).add(src)
            c.close()
            if not srcs: return []
            ids = [o for o in srcs if self.ord(o) is not None]
            score = {}
            for i in range(0, len(ids), 500):
                ch = ids[i:i + 500]
                for r in self.s.q('select to_start o, sum(max(votes,0)) n from xref where to_start in (%s) group by to_start' % ','.join('?' * len(ch)), *ch): score[r['o']] = math.log1p(r['n'] or 0)
            cons = sorted(ids, key=lambda o: -(len(srcs[o]) + score.get(o, 0) / 2))
            sem = []
            if self.sem:
                try: sem = [i for i, _ in self.sem.search(question, 'verses', min(k * 2, len(ids)), only=ids)]
                except Exception: sem = []
            return [o for o, _ in rrf(cons[:k * 2], sem, weights=[1.0, 1.3])][:k]
        except Exception as ex:
            print('topic verses failed:', repr(ex), flush=True); return []
    def gather(self, question, plan, recipe, focus=(), budget=7000, translations=None, scope=None):
        """scope (app/scope.py): {'mode': 'add'|'only', 'ids': set(osis)}. 'only' restricts every gatherer to scope ids (plus the open chapter's focus verses);
        'add' adds the scope's verses as a ranked candidate list."""
        t0 = time.time(); R = recipe; stats = {}
        sids = set(scope['ids']) if scope and scope.get('ids') else None
        only = bool(sids) and scope.get('mode') == 'only'
        if only: focus = [o for o in focus or [] if o in sids]
        ok = (lambda o: (not only) or o in sids)
        testament = 'NT' if plan.get('nt_only') else 'OT' if plan.get('ot_only') else None
        books = plan.get('books') or []
        terms = [t for t in plan.get('keywords') or [] if t not in STOP][:10]
        ent_terms = [w for e in plan.get('entities') or [] for w in re.findall(r'[A-Za-z]{3,}', e['label'])][:6]
        forced, lists, why = list(plan.get('pinned') or []), [], {}     # forced = must-include verse ids in priority order (selected verse first); lists = (weight, ranked ids)
        def note_why(o, w):
            if o not in why: why[o] = w
        facts, words, notes_ids, article_ids, heads = [], [], [], [], {}
        # 1. named ranges (full), ranked inside when larger than the recipe's full-range cap
        range_ids_all = []
        for a, z, lab, n in plan.get('refs') or []:
            ids = self.range_all(a, z); range_ids_all += ids
            for o in ids: note_why(o, 'in %s (named in the question)' % lab)
            if len(ids) <= R.get('range_full', 40): forced += ids; continue
            ranked = []
            if self.sem:
                try: ranked = [i for i, _ in self.sem.search(question, 'verses', len(ids), only=ids)]
                except Exception as ex: stats['semantic_error'] = str(ex)
            kw = self.g_keyword(terms + ent_terms, None, None, 300) if (terms or ent_terms) else []
            kw = [o for o in kw if o in set(ids)]
            occ = []
            if plan.get('strongs'):
                occ = [o for o in self.g_strongs(plan['strongs'])[0] if o in set(ids)]
            pl = self.places_in(ids) if R.get('places') else {}
            places = [o for o in ids if o in pl]
            hd = list(self.headings(ids))
            r = rrf(ranked, kw, occ, places, hd, weights=[1.0, 1.0, 2.0, 2.0 if R.get('places') else 0, 0.6])
            top = [o for o, _ in r]
            top += [o for o in ids if o not in top]
            forced += top[:R.get('range_ranked', 40)]
            lists.append((R.get('w_range', 2.0), top))
        for o in plan.get('pinned') or []: note_why(o, 'selected in the reader')
        focus = [o for o in focus or [] if isinstance(o, str)]
        if focus:
            for o in focus[:R.get('focus_n', 8)]: note_why(o, 'open in the reader')
            lists.append((R.get('w_focus', 0.8), focus))
        # 2. Strong's occurrences + lexicon cards
        if plan.get('strongs'):
            words = self.word_cards(plan['strongs'][:4])
            occ_ids, occ = self.g_strongs(plan['strongs'], set(range_ids_all))
            self.occ = occ
            if range_ids_all:
                inr = [o for o in occ_ids if o in set(range_ids_all)]; forced = inr + [o for o in forced if o not in inr]
            # spread across the canon: rank occurrences by cross-reference centrality and semantic fit
            xc = {}
            for i in range(0, len(occ_ids), 500):
                ch = occ_ids[i:i + 500]
                for r in self.s.q('select from_osis, sum(votes) n from xref where from_osis in (%s) group by from_osis' % ','.join('?' * len(ch)), *ch): xc[r['from_osis']] = r['n']
            central = sorted(occ_ids, key=lambda o: -xc.get(o, 0))
            sem = []
            if self.sem:
                try: sem = [i for i, _ in self.sem.search(question, 'verses', 60, only=occ_ids)]
                except Exception as ex: stats['semantic_error'] = str(ex)
            byb, spread = {}, []
            for o in central:
                b = o.split('.')[0]
                if byb.get(b, 0) < 3: spread.append(o); byb[b] = byb.get(b, 0) + 1
            for o in occ_ids: note_why(o, 'contains %s' % '/'.join(sorted({w['strong'] for w in occ.get(o, [])})))
            lists.append((R.get('w_strongs', 3.0), rrf(central, sem, spread, weights=[1, 1, 1.5]) and [o for o, _ in rrf(central, sem, spread, weights=[1, 1, 1.5])]))
        # 3. ontology entities: cards, occurrence verses, family, events
        ent_verse_lists = []
        for e in (plan.get('entities') or [])[:4]:
            f, vs = self.entity_facts(e); facts += f
            if vs:
                for o in vs: note_why(o, '%s appears here (ontology)' % e['label'])
                ranked = vs
                if len(vs) > 20 and self.sem:
                    try: ranked = [i for i, _ in self.sem.search(question, 'verses', 40, only=vs)] + vs
                    except Exception: pass
                if books: ranked = [o for o in ranked if o.split('.')[0] in books] + [o for o in ranked if o.split('.')[0] not in books]
                ent_verse_lists.append(list(dict.fromkeys(ranked)))
                lists.append((R.get('w_entity', 2.0) * (1.5 if len(vs) <= 30 else 1.0 if len(vs) <= 200 else 0.4), list(dict.fromkeys(ranked))))
                if len(vs) <= R.get('entity_full', 12): forced += [o for o in vs if o not in forced]
            if e['id'].startswith('person:') and (self.FAMILY.search(question) or R.get('family')):
                lines, kids = self.g_family(e['id'])
                if lines: facts.append({'kind': 'fact', 'id': e['id'] + '#family', 'ref': e['label'] + ' (family)', 'text': '; '.join(lines[:40]), 'why': 'ontology family edges (Theographic)', 'source_ids': ['src:theographic']})
                if kids:                                      # verses where several of the children are named together (lists, genealogies)
                    ph = ','.join('?' * len(kids))
                    co = self.s.q("select dst, count(distinct src) n from onto.edge where src in (%s) and rel='occurs_in' group by dst having n >= 2 order by n desc, dst limit 40" % ph, *kids)
                    cov = [osis_of(r['dst']) for r in co]
                    for o in cov: note_why(o, 'several of %s\'s children are named together here' % e['label'])
                    forced += [o for o in cov[:R.get('cooc_n', 12)] if o not in forced]
                    lists.append((2.5, cov))
            if R.get('events') and (e['id'].startswith('person:') or e['id'].startswith('place:')):
                evs = self.events_of(e['id'])
                if books: evs = [x for x in evs if True]
                tl = []
                for ev in evs[:R.get('events_n', 30)]:
                    card, vs2 = self.event_card(ev['id'])
                    if not card: continue
                    tl.append(card['text'])
                    if vs2: note_why(vs2[0], 'first verse of the event "%s"' % ev['label']); forced.append(vs2[0])
                if tl: facts.append({'kind': 'fact', 'id': e['id'] + '#events', 'ref': e['label'] + ' (events in order)', 'text': ' → '.join(tl)[:2500], 'why': 'ontology events (Theographic; dates are one reconstruction)', 'source_ids': ['src:theographic']})
        # 4. quotation / fulfilment / parallel edges touching the named range, the focus, or the entity verses
        anchor = list(dict.fromkeys(range_ids_all + focus[:6]))
        if plan.get('quotes') or R.get('edges'):
            rels = ('quotes', 'alludes_to', 'fulfills', 'parallel_to') if plan.get('quotes') or R.get('edges') == 'all' else tuple(R.get('edges_rels', ('quotes', 'parallel_to')))
            ed = self.g_edges(anchor or [o for l in ent_verse_lists for o in l[:30]], rels)
            other = []
            for o, rel, this, e, end in ed:
                if not o.count('.') == 2: continue
                span = self.range_all(o, end) if end and end != o and end.count('.') == 2 else [o]
                lab = refs.span_label(span[0], span[-1])
                for x in span[:6]:
                    note_why(x, '%s %s (%s; %s%s)' % ('is quoted/related by' if this in anchor and rel != 'parallel_to' else rel.replace('_', ' '), refs.label(this), e['method'], e['source_id'],
                                                     '; attributed: ' + e['attribution'] if e.get('attribution') else ''))
                    if testament and not self._testament_ok(x, testament) and x not in anchor: continue
                    other.append(x)
                facts.append({'kind': 'fact', 'id': e.get('src', '') + '>' + e.get('dst', ''), 'ref': '%s %s %s' % (refs.label(this) if this.count('.') == 2 else this, rel, lab), 'text': '%s %s %s%s%s' % (
                    refs.label(osis_of(e['src'])) if e['src'].startswith('verse:') else e['src'], rel.replace('_', ' '), refs.label(osis_of(e['dst'])) if e['dst'].startswith('verse:') else e['dst'],
                    (' (%s)' % e['note']) if e.get('note') else '', ' [%s, %s%s]' % (e['method'], e['source_id'], '; ' + e['attribution'] if e.get('attribution') else '')), 'why': 'ontology edge', 'source_ids': [e['source_id']], 'small': True})
            other = list(dict.fromkeys(other))
            forced = [o for o in other if o not in anchor][:R.get('edges_forced', 30)] + [o for o in forced if o not in other] + [o for o in other if o in anchor]
            lists.append((3.0, other))
        # 5. harmony: events whose label matches the question, their passages, and the parallels/xrefs of their verses
        if R.get('harmony'):
            evs = self.match_events(question, plan)
            for ev in evs[:R.get('events_max', 2)]:
                card, vs = self.event_card(ev)
                if card: facts.append(card)
                for o in vs: note_why(o, 'passage of the event "%s"' % (card or {}).get('ref', ev))
                byb = {}
                for o in vs: byb.setdefault(o.split('.')[0], []).append(o)
                for b, l in byb.items():                  # per book: the chapter holding most of the event's verses (not a stray earlier mention)
                    byc = {}
                    for o in l: byc.setdefault(o.split('.')[1], []).append(o)
                    top = max(len(x) for x in byc.values())
                    for ch in byc.values():               # drop stray single-verse mentions when the book has a real account; keep every real account (Acts 9, 22, 26)
                        if len(ch) >= min(top, max(2, 0.3 * top)): forced += [o for o in ch[:R.get('per_account', 6)] if o not in forced]
                lists.append((3.0, vs))
            seeds = [o for o in forced[:6]] or [o for l in ent_verse_lists for o in l[:3]]
            ev_books = {o.split('.')[0] for o in forced}; ev_chaps = {tuple(o.split('.')[:2]) for o in forced}
            xr = []
            for a in seeds[:6]:
                for x in self.s.xrefs(a, 5, 6)['items']:
                    span = self.range_all(x['to'], x['to_end'])[:6]
                    if len(span) < 4:                 # an account is more than one verse: take a short window
                        nxt = self.s.q('select osis from verse where ord > ? and book = ? order by ord limit ?', self.ord(span[-1]) or 0, span[-1].split('.')[0], 4 - len(span))
                        span += [r['osis'] for r in nxt]
                    for y in span: xr.append(y); note_why(y, 'parallel/cross reference of %s (OpenBible votes %d)' % (refs.label(a), x['votes']))
                    if x['votes'] >= 15 and len(ev_chaps) < 3: forced += [y for y in span[:4] if y not in forced]   # events gave too few accounts: strong xrefs fill in
            for o, rel, this, e, end in self.g_edges(seeds[:20], ('parallel_to',)):
                if o.count('.') == 2: xr.append(o); note_why(o, 'parallel to %s (%s)' % (refs.label(this), e['method']))
            lists.append((2.0, list(dict.fromkeys(xr))))
        # 5b. BE-23 topical seeds: theme seed verses (forced when the question names the theme) + topical-work verses + their strongest cross references
        if not only:
            tseeds = []
            for k, vs in self.theme_seeds(question):
                vs = [o for o in vs if self.ord(o) is not None and (not testament or self._testament_ok(o, testament))]
                for o in vs: note_why(o, 'commonly cited verse for the theme "%s" (app theme seeds)' % k)
                tseeds += vs
            tseeds = list(dict.fromkeys(tseeds))
            if tseeds:
                lists.append((R.get('w_theme', 3.0), tseeds))
                if not plan.get('refs'): forced += [o for o in tseeds[:R.get('theme_forced', 10)] if o not in forced]
            tv = self.topic_verses(question, terms, R.get('k_topic', 30)) if (terms and not plan.get('refs')) else []
            if testament: tv = [o for o in tv if self._testament_ok(o, testament)]
            for o in tv: note_why(o, 'listed under this topic in Nave/Torrey/Bible dictionaries')
            if tv: lists.append((R.get('w_topic', 1.5), tv))
            xr2 = []
            for a in (tseeds[:3] + tv[:2]):
                for x in self.s.xrefs(a, 20, 3)['items']: xr2.append(x['to']); note_why(x['to'], 'strong cross reference of %s (OpenBible votes %d)' % (refs.label(a), x['votes']))
            if xr2: lists.append((0.7, list(dict.fromkeys(xr2))))
            stats['theme_seeds'] = len(tseeds); stats['topic_verses'] = len(tv)
        # 6. keyword + semantic over the whole Bible (book names are never keywords; scoped to named books when given)
        kw = self.g_keyword(terms + ([] if R.get('no_entity_kw') else ent_terms), books, testament, R.get('k_keyword', 30))
        for o in kw: note_why(o, 'keyword match')
        lists.append((R.get('w_keyword', 1.0) * (2.0 if books else 1.0), kw))
        sem = self.g_semantic(question, 'verses', R.get('k_semantic', 30), books, testament)
        for o in sem: note_why(o, 'similar in meaning (semantic search)')
        if sem: lists.append((R.get('w_semantic', 1.2), sem))
        stats['semantic'] = bool(sem)
        # 7. OpenBible cross references of the anchors
        if R.get('xrefs') and anchor:
            xr = []
            for a in (focus[:2] or anchor[:3]):
                for x in self.s.xrefs(a, 3, R.get('xrefs'))['items']: xr.append(x['to']); note_why(x['to'], 'cross reference of %s (OpenBible votes %d)' % (refs.label(a), x['votes']))
            lists.append((0.8, xr))
        # 7b. context filter (scope.py)
        scope_added = []
        if sids:
            if only:
                plan_refs_ids = set(range_ids_all)
                lists = [(w, [o for o in l if o in sids]) for w, l in lists]
                forced = [o for o in forced if o in sids]
                stats['scope_plan_refs_dropped'] = len([o for o in plan_refs_ids if o not in sids])
                # BE-6 fix: 'only' used to filter the candidate lists but never offered the scope's own verses, so a scope that shares no keyword with the
                # question (e.g. "future of Israel" within Romans 9-11) left almost no verses. Now the scope's verses, ranked by relevance, are a candidate list.
                scope_added = self.rank_within(question, sorted(sids, key=lambda o: self.ord(o) or 0), terms + ent_terms, plan)
                for o in scope_added[:R.get('scope_only_top', 40)]: note_why(o, 'in the context filter (only within)')
                lists.append((R.get('w_scope_only', 1.0), scope_added[:R.get('scope_only_top', 40)]))
            else:                                   # add: the scope's verses ranked by relevance become a candidate list
                scope_added = self.rank_within(question, sorted(sids, key=lambda o: self.ord(o) or 0), terms + ent_terms, plan)
                for o in scope_added[:R.get('scope_add_top', 12)]: note_why(o, 'in the added context')
                lists.append((R.get('w_scope', 2.0), scope_added))
        # 8. fuse
        fused = [o for o, _ in rrf(*[l for _, l in lists], weights=[w for w, _ in lists])]
        order = list(dict.fromkeys(forced + fused))
        if only: order = [o for o in order if o in sids]
        # 9. study notes and articles (private, PC): covering notes for the top verses + full-text + semantic
        if R.get('notes', 0) and self.priv('study_note'):
            cov = []
            for o in (forced[:R.get('note_anchor_n', 6)] or order[:4]):
                for n in self.notes_cover(o, 2): cov.append(n['id'])
            nt = self.g_notes_fts(terms + ent_terms + [w['strong'] for w in []], 10)
            ns = self.g_semantic(question, 'notes', 10) if self.sem else []
            notes_ids = [o for o, _ in rrf(cov, nt, ns, weights=[1.5, 1.0, 1.2])]
            if only: notes_ids = self.notes_in_scope(notes_ids, sids, list(sids))
        if R.get('articles', 0) and self.priv('article_section'):
            at = self.g_articles_fts(terms + ent_terms, 6)
            asem = self.g_semantic(question, 'articles', 6) if self.sem else []
            article_ids = [o for o, _ in rrf(at, asem, weights=[1.0, 1.2])]
            if only: article_ids = self.articles_in_scope(article_ids, sids)
        # 10. budget: word cards + facts first (capped), then verses / notes / articles by share
        trs = translations or (['ESV'] if self.s.has_esv() else ['KJV'])      # BE-8: ESV is the primary text for the AI; KJV only fills verses the ESV lacks (compare mode passes all four)
        out, used = [], 0
        def take(item, cap):
            nonlocal used
            t = toks(render(item))
            if used + t > cap: return False
            out.append(item); used += t; return True
        def render(i): return Retriever.line(i)
        for w in words: take(w, budget * 0.18)
        if only: facts = self.facts_in_scope(facts, sids)
        fcap = used + budget * R.get('facts_share', 0.22)
        for f in facts[:R.get('facts_n', 12) + 12]:
            if f.get('small') and sum(1 for x in out if x.get('small')) >= R.get('edge_facts_n', 12): continue
            take(f, fcap)
        verse_cap = used + budget * R.get('verse_share', 0.62)
        texts = self.texts(order[:R.get('max_verses', 160)], trs, plan.get('strongs'))
        nv = 0
        for o in order[:R.get('max_verses', 160)]:
            it = texts.get(o)
            if not it: continue
            it['why'] = why.get(o, 'ranked evidence'); it['score'] = round(1.0 / (1 + order.index(o)), 4)
            if take(it, verse_cap): nv += 1
            elif used > verse_cap - 30: break
        for nid in notes_ids[:R.get('notes', 0)]:
            n = self.note_item(nid, 'ESV Study Bible note (Crossway; interpretation)')
            if n: take(n, budget)
        # BE-26b: public-domain commentary on the first anchor verses (each labelled as that commentator's view)
        if R.get('notes', 0) and int(self.c.get('commentary_items', 2)):
            try:
                # BE-26b2: anchors = the pack verses whose commentary best matches the question (meaning similarity + shared words), not just the first verses
                cands = [i['id'] for i in out if i.get('kind', 'verse') == 'verse' and not i.get('note')][:40]
                foc = set(range_ids_all) | set(focus or []); qst = {w[:5] for w in re.findall(r"[a-z]{4,}", question.lower()) if w not in STOP}
                have = {o: self.s.commentary(o, 1500).get('items', []) for o in cands}; have = {o: v for o, v in have.items() if v}
                sim = {}
                if self.sem and have:
                    try: sim = dict(self.sem.search(question, 'verses', len(have) + 1, only=list(have)))
                    except Exception: sim = {}
                def asc(o):
                    ov = max((len(qst & {w[:5] for w in re.findall(r"[a-z]{4,}", c['text'].lower())}) for c in have[o]), default=0) / max(1, len(qst))
                    return sim.get(o, 0.0) + 0.6 * ov + (0.5 if o in set(range_ids_all) else (0.1 if o in foc else 0.0))   # a verse the question names counts first
                anchors = sorted(have, key=lambda o: -asc(o))[:int(self.c.get('commentary_anchors', 2))]
                cap = int(self.c.get('commentary_chars', 700))
                seen_cm = set()
                for o in anchors:
                    for cm in self.s.commentary(o, cap).get('items', [])[:int(self.c.get('commentary_items', 2))]:
                        if (cm['source_id'], cm['start_osis']) in seen_cm: continue
                        seen_cm.add((cm['source_id'], cm['start_osis']))
                        rng = refs.label(cm['start_osis']) if cm['start_osis'] == cm['end_osis'] else refs.span_label(cm['start_osis'], cm['end_osis'])
                        take({'kind': 'commentary', 'note': True, 'id': 'cm:%s:%s' % (cm['source_id'], cm['start_osis']), 'ref': rng, 'range': rng, 'start': cm['start_osis'], 'end': cm['end_osis'],
                              'author': cm['author'].split(' (')[0], 'work': cm['name'], 'text': clean(cm['text'])[:cap] + (' …' if cm.get('truncated') or len(cm['text']) > cap else ''), 'why': "public-domain commentary (the commentator's view)", 'source_ids': [cm['source_id']]}, budget)
            except Exception as ex: print('commentary retrieval skipped: %r' % ex, flush=True)
        # BE-23: every study note given is accompanied by the verse(s) it explains (start verse; the whole range when it is 3 verses or fewer)
        inpack = {i['id'] for i in out if i.get('kind', 'verse') == 'verse' and not i.get('note')}
        need = []
        for n in [i for i in out if i.get('kind') == 'note']:
            rng = self.range_all(n['start'], n['end']) if n.get('start') and n.get('end') else []
            if not rng or any(o in inpack for o in rng): continue
            need += rng if len(rng) <= 3 else rng[:1]
        if need:
            tx = self.texts(list(dict.fromkeys(need)), trs, plan.get('strongs'))
            for o in dict.fromkeys(need):
                it = tx.get(o)
                if not it or o in inpack: continue
                it['why'] = 'the verse a study note given here explains'; it['score'] = 0.01
                if take(it, budget + 700): inpack.add(o); nv += 1
            stats['note_verses_added'] = len([o for o in need if o in inpack])
        for aid in article_ids[:R.get('articles', 0)]:
            a = self.article_item(aid, 'ESV Study Bible article (Crossway; interpretation)')
            if a: take(a, budget)
        # canonical order for verses; keep word/fact first and notes/articles last
        kind_rank = {'word': 0, 'fact': 1, 'verse': 2, 'note': 3, 'article': 4, 'commentary': 5}
        out.sort(key=lambda i: (kind_rank.get(i['kind'], 5), (self.ord(i['id']) or 0) if i['kind'] == 'verse' else 0))
        if R.get('headings'):
            hd = self.headings([i['id'] for i in out if i['kind'] == 'verse'])
            for i in out:
                if i['id'] in hd: i['heading'] = hd[i['id']]
        stats.update({'ms': int((time.time() - t0) * 1000), 'candidates': len(order), 'verses': nv, 'tokens': used})
        if sids:
            inpack = [i['id'] for i in out if i.get('kind', 'verse') == 'verse' and not i.get('note')]
            considered = len(sids | (set(focus) if not only else set()))
            stats['scope'] = {'mode': scope['mode'], 'considered': considered, 'scope_verses': len(sids), 'candidates': len(order), 'included': len(inpack),
                              'included_from_scope': len([o for o in inpack if o in sids])}
        return {'snippets': out, 'tokens': used, 'stats': stats, 'translations': trs}
    def match_events(self, question, plan):
        words = {w.lower() for w in re.findall(r'[A-Za-z]{4,}', question)} - STOP - {'harmonize', 'harmony', 'accounts', 'account', 'gospels', 'gospel', 'compare', 'four', 'parallel', 'parallels'}
        ents = [e['id'] for e in plan.get('entities') or []]
        stems = {w[:6] for w in words}
        cands, unm = {}, {}
        for r in self.s.q("select id, label from onto.object where type='Event'"):
            lw = {w.lower()[:6] for w in re.findall(r'[A-Za-z]{4,}', r['label'])}
            sc = len(lw & stems)
            if sc: cands[r['id']] = sc - 0.5 * len(lw - stems); unm[r['id']] = len(lw - stems) / max(1, len(lw))   # label words the question does not use count against
        for eid in ents:
            for r in self.s.q("select dst from onto.edge where src=? and rel='participant_in'", eid):
                if r['dst'] in cands: cands[r['dst']] += 1
        sem = []
        if self.sem:
            try: sem = [i for i, _ in self.sem.search(question, 'cards', 10, allow=lambda i: i.startswith('event:'))]
            except Exception: pass
        for c in list(cands):                       # harmony: prefer events told in several books
            nb = self.s.q("select count(distinct substr(dst, 7, instr(substr(dst, 7), '.') - 1)) n from onto.edge where src=? and rel in ('described_in','occurs_in')", c)[0]['n']
            nw = len(re.findall(r'[A-Za-z]{4,}', self._label(c)))
            cands[c] = cands[c] * 2 + min(nb, 4) - 0.3 * nw
        r = rrf(sorted(cands, key=lambda c: -cands[c]), sem, weights=[1.2, 1.0])
        best = max(cands.values(), default=None)
        return [o for o, _ in r if best is None or o not in cands or (o == r[0][0] or unm.get(o, 0) <= 0.5)]   # near-best label matches, mostly about what was asked
    def _label(self, oid):
        r = self.s.q('select label from onto.object where id=?', oid); return r[0]['label'] if r else ''
    def texts(self, ids, trs, strongs=None):
        if not ids: return {}
        open_trs = [t for t in trs if t != 'ESV']
        vs = self.s.verses(ids, open_trs or ['KJV'])
        esv = self.s.esv_text(ids) if 'ESV' in trs and self.s.has_esv() else {}
        esv_fallback = 'ESV' in trs and not open_trs          # BE-8: ESV-only evidence -> KJV for the few verses the ESV omits
        orig = {}
        if strongs:
            for o in ids:
                for w in (getattr(self, 'occ', {}) or {}).get(o, []): orig.setdefault(o, []).append('%s %s "%s"' % (w['surface'].replace('/', ''), w['strong'], w['gloss']))
        out = {}
        for v in vs:
            t = v['text']
            if not any(t.values()) and not esv.get(v['osis']): continue
            it = {'kind': 'verse', 'id': v['osis'], 'ref': v['ref'], 'source_ids': (['esvsb'] if esv.get(v['osis']) else []) + ['src:%s-ebible' % x.lower() for x in open_trs]}
            if esv.get(v['osis']): it['ESV'] = esv[v['osis']]
            for x in open_trs: it[x] = (t.get(x) or '').lstrip('¶ ').strip()
            if esv_fallback and not it.get('ESV') and (t.get('KJV') or '').strip(): it['KJV'] = t['KJV'].lstrip('¶ ').strip()
            if orig.get(v['osis']): it['orig'] = '; '.join(orig[v['osis']][:3])
            out[v['osis']] = it
        return out
    @staticmethod
    def line(i):
        k = i.get('kind', 'verse')
        if k == 'note': return 'NOTE [%s] (ESV Study Bible, Crossway; interpretation): %s' % (i['range'], i['text'])
        if k == 'commentary': return 'COMMENTARY by %s on %s (%s; public domain; the commentator\'s interpretation, not Scripture. Write "%s says ..." in your own words and cite only the verse, e.g. [%s]): %s' % (i['author'], i['ref'], i['work'], i['author'], i['ref'], i['text'])
        if k == 'article': return 'ARTICLE "%s" (ESV Study Bible, Crossway; interpretation): %s' % (i['ref'], i['text'])
        if k == 'fact': return 'DATA (%s): %s' % (i.get('why', 'ontology'), i['text'])
        if k == 'word': return 'WORD: %s' % i['text']
        parts = ['%s: %s' % (t, i[t]) for t in ('ESV', 'KJV', 'ASV', 'WEB') if i.get(t)]
        s = '[%s] ' % i['ref'] + (('(%s) ' % i['heading']) if i.get('heading') else '') + ' | '.join(parts)
        if i.get('orig'): s += ' | original: ' + i['orig']
        if i.get('footnotes'): s += ' | ESV footnotes: ' + ' / '.join(i['footnotes'])
        return s
