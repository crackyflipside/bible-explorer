"""Step C: load Grok extraction batches (ontology/runs/<batch>/output.txt) into data/ontology.sqlite with validation.
No quote/evidence match -> no item (rejected items go to runs/<batch>/rejected.jsonl). Re-running reloads all batches from scratch."""
import json, sqlite3, re, sys, bisect
from collections import defaultdict, Counter
from pathlib import Path
from common import *
from build_open import W
RUNS = Path(__file__).parent / 'runs'
SW = set('''a an the and or but of to in on at by for with from unto upon into that this these those it its is was be been were are am shall will would should
not no nor as so then than there their them they he him his she her i me my mine we us our ye you your thou thee thy thine which who whom whose what when where
all also even said saith say says hath have has had do did doth done let lo behold o oh yea up out him himself them themselves one any every if because neither'''.split())

VARIANTS = {'shushan': 'susa', 'abijam': 'abijah', 'zion': 'mount zion', 'ramothgilead': 'ramoth-gilead'}

class Ctx:
    def __init__(s, db):
        s.db = db; b = sqlite3.connect(BIBLE_DB)
        s.vord = {r[0]: r[1] for r in b.execute('select osis, ord from verse')}; s.ordv = {v: k for k, v in s.vord.items()}
        s.kjv = {r[0]: r[1] for r in b.execute("select osis, text from verse_text where translation='KJV'")}
        s.xref = defaultdict(set)
        for f, a, e in b.execute('select from_osis, to_start, to_end from xref'):
            if f in s.vord and a in s.vord:
                fo = s.vord[f]; ao = s.vord[a]; eo = s.vord.get(e, ao)
                for x in range(ao, min(eo, ao + 30) + 1): s.xref[fo].add(x); s.xref[x].add(fo)
        s.chap = {}
        for o, n in s.vord.items():
            bk, c, _ = o.split('.'); k = '%s.%s' % (bk, c); lo, hi = s.chap.get(k, (n, n)); s.chap[k] = (min(lo, n), max(hi, n))
        s.names = defaultdict(set); s.typ = {}
        for oid, t, lab in db.execute('select id, type, label from object where type in ("Person","Place","Group","Event","Theme","Covenant","DivineName","Prophecy")'):
            s.typ[oid] = t; base = re.sub(r'\s*\(.*\)$', '', lab or '').strip().lower()
            if base: s.names[base].add(oid)
        for oid, nm in db.execute('select object_id, name from alias'): s.names[nm.lower()].add(oid)
        for k in list(s.names):
            s.names.setdefault(re.sub(r'[^a-z]', '', k), set()).update(s.names[k])
        s.occ = defaultdict(list)
        for src, ref in db.execute("select src, ref_start from edge where rel in ('occurs_in','described_in') and src not like 'lemma:%'"):
            if ref in s.vord: s.occ[src].append(s.vord[ref])
        for k in s.occ: s.occ[k].sort()
        s.strongs = {r[0] for r in b.execute('select strong from lemma')}
        s.lv = defaultdict(set)
        for lid, o in b.execute('select strong, osis from word where strong is not null'):
            if o not in s.vord and o.endswith('.0'): o = o[:-1] + '1'   # Hebrew psalm superscription (v.0) -> KJV verse 1
            if o in s.vord: s.lv[o].add(lid)
    def rng(s, r):
        """'Gen.12.1-3' | 'Gen.12.1-13.4' | 'Gen.12.1-Gen.13.4' | 'Gen.12' -> (start, end) or None"""
        r = r.strip()
        m = re.match(r'^([1-3]?[A-Za-z]+)\.(\d+)(?:\.(\d+))?(?:-(?:([1-3]?[A-Za-z]+)\.)?(\d+)(?:\.(\d+))?)?$', r)
        if not m: return None
        b, c, v, b2, x, y = m.groups()
        if v is None:
            k = '%s.%s' % (b, c)
            if k not in s.chap: return None
            if x: k2 = '%s.%s' % (b, x); return (s.ordv[s.chap[k][0]], s.ordv[s.chap[k2][1]]) if k2 in s.chap else None
            return (s.ordv[s.chap[k][0]], s.ordv[s.chap[k][1]])
        st = '%s.%s.%s' % (b, c, v)
        if x is None: en = st
        elif y is None: en = '%s.%s.%s' % (b, c, x)
        else: en = '%s.%s.%s' % (b2 or b, x, y)
        if st not in s.vord or en not in s.vord or s.vord[en] < s.vord[st]: return None
        return (st, en)
    def ords(s, r, pad=0): a, b = s.vord[r[0]], s.vord[r[1]]; return range(a - pad, b + pad + 1)
    def words(s, r):
        out = set()
        for o in s.ords(r):
            t = s.kjv.get(s.ordv.get(o), '')
            for w_ in re.findall(r"[a-z]+", t.lower()):
                if w_ not in SW and len(w_) > 2: out.add(w_[:6])
        return out
    def linked(s, a, b):
        A = set(s.ords(a, 1)); B = set(s.ords(b, 1))
        if any(s.xref.get(x, set()) & B for x in A): return 'xref'
        ov = s.words(a) & s.words(b)
        if len(ov) >= 2: return 'words:' + ','.join(sorted(ov)[:6])
        return None
    def text_has(s, r, name):
        n = name.lower().split(' (')[0]
        return any(n in s.kjv.get(s.ordv.get(o), '').lower() for o in s.ords(r, 0))
    def resolve(s, name, r, types, window=1):
        name = name.strip()
        if ':' in name: return (name, 1.0) if name in s.typ or s.db.execute('select 1 from object where id=?', (name,)).fetchone() else (None, 0)
        c = []
        n0 = VARIANTS.get(name.lower(), name.lower())
        for nm in (n0, 'mount ' + n0, re.sub(r'^mount ', '', n0), n0 + ' (mountain)', n0 + ' (town)', 'valley of ' + n0, 'brook ' + n0, re.sub(r'[^a-z]', '', n0)):
            c = [x for x in s.names.get(nm, ()) if s.typ.get(x) in types]
            if c: break
        if not c: return None, 0
        a, b = s.vord[r[0]], s.vord[r[1]]
        lo = s.vord[s.chap['.'.join(r[0].split('.')[:2])][0]] if False else a
        span_lo, span_hi = a - 40 * window, b + 40 * window
        scored = []
        for x in c:
            lst = s.occ.get(x, []); i = bisect.bisect_left(lst, span_lo); n = bisect.bisect_right(lst, span_hi) - i
            scored.append((n, len(lst), x))
        scored.sort(reverse=True)
        if len(c) == 1: return c[0], (0.9 if scored[0][0] else 0.7)
        if scored[0][0] and scored[0][0] > scored[1][0]: return scored[0][2], 0.8
        if scored[0][0] == 0 and scored[0][1] > 5 * max(1, scored[1][1]): return scored[0][2], 0.6
        return None, 0

def main():
    db = connect(ONTO_DB)
    db.execute("delete from object where method='grok extraction'"); db.execute("delete from edge where method in ('grok extraction','rule') and source_id in ('src:grok-extraction','src:onto-rules')"); db.execute('delete from run')
    ctx = Ctx(db); w = W(db)
    w.seen = {r[0] for r in db.execute('select id from edge')}
    G = 'src:grok-extraction'; GM = 'grok extraction'
    stats = {}
    theme_strongs = {}
    batches = sorted(p for p in RUNS.iterdir() if (p / 'output.txt').exists())
    # two passes: definitions (T,G,C,D,P,E objects) first, then relations
    lines = []
    for bdir in batches:
        for i, raw in enumerate((bdir / 'output.txt').read_text().splitlines()):
            raw = raw.strip()
            if raw and not raw.startswith('#'): lines.append((bdir, i + 1, [x.strip() for x in raw.split('|')]))
    order = {'G': 0, 'D': 0, 'T': 0, 'K': 1, 'C': 1, 'E': 1, 'P': 1, 'Q': 2, 'A': 2, 'X': 2, 'R': 3}
    lines.sort(key=lambda t: order.get(t[2][0], 9))
    rej = defaultdict(list); ok = Counter(); seen_in = Counter()
    def reject(bdir, ln, f, why): rej[bdir].append({'line': ln, 'item': '|'.join(f), 'why': why})
    def add_obj(i, typ, label, sub, props):
        w.obj(i, typ, label, sub, props, source=G, method=GM, conf=0.8); ctx.typ[i] = typ; ctx.names[label.lower()].add(i)
    def occ_add(i, r):
        ctx.occ[i] = sorted(ctx.occ.get(i, []) + list(ctx.ords(r)))
    for bdir, ln, f in lines:
        seen_in[bdir] += 1; k = f[0]
        try:
            if k == 'G':   # G|slug|Label|kind|anchor_ranges|members|part_of
                _, sl, lab, kind, anchors, members, partof = (f + [''] * 7)[:7]
                rs = [ctx.rng(x) for x in anchors.split(';') if x.strip()]
                if not rs or None in rs: reject(bdir, ln, f, 'bad anchor ref'); continue
                gid = 'group:' + sl
                if db.execute('select 1 from object where id=?', (gid,)).fetchone() and not db.execute('select 1 from object where id=? and method=?', (gid, GM)).fetchone():
                    pass  # Theographic group exists: enrich with anchors only
                else: add_obj(gid, 'Group', lab, kind, {'kind': kind})
                for r in rs: w.edge(gid, 'occurs_in', 'verse:' + r[0], G, GM, 0.8, ref=r[0], ref_end=r[1]); occ_add(gid, r)
                for m in [x for x in members.split(',') if x.strip()]:
                    e_, c = ctx.resolve(m, rs[0], ('Person', 'Group'), window=20)
                    if e_: w.edge(e_, 'member_of', gid, G, GM, c, ref=rs[0][0], ref_end=rs[0][1])
                    else: reject(bdir, ln, ['member', m], 'unresolved member')
                if partof:
                    e_, c = ctx.resolve(partof, rs[0], ('Group',), window=50)
                    if e_: w.edge(gid, 'part_of', e_, G, GM, c)
                ok[k] += 1
            elif k == 'D':  # D|slug|Label|original|strongs|anchor_range|gloss
                _, sl, lab, orig, strongs, anchor, gloss = (f + [''] * 7)[:7]
                r = ctx.rng(anchor)
                if not r: reject(bdir, ln, f, 'bad ref'); continue
                ss = [x for x in strongs.split(',') if x]
                hit = any(any(l.startswith(x) for l in ctx.lv.get(o, ())) for o in [ctx.ordv[n] for n in ctx.ords(r)] for x in ss)
                if ss and not hit: reject(bdir, ln, f, "anchor verse lacks the Strong's number"); continue
                did = 'divine:' + sl; add_obj(did, 'DivineName', lab, 'compound' if '-' in sl else 'name', {'original': orig, 'strongs': ss, 'gloss': gloss, 'anchor': anchor})
                w.edge(did, 'occurs_in', 'verse:' + r[0], G, GM, 0.9, ref=r[0], ref_end=r[1]); ok[k] += 1
            elif k == 'T':  # T|slug|Label|strongs|key_ranges|desc
                _, sl, lab, strongs, keys, desc = (f + [''] * 6)[:6]
                tid = 'theme:' + sl; ss = [x for x in strongs.split(',') if x]
                add_obj(tid, 'Theme', lab, None, {'strongs': ss, 'description': desc, 'curator': 'Grok extraction (interpretation-level)'})
                theme_strongs[tid] = ss
                for kr in [x for x in keys.split(';') if x.strip()]:
                    r = ctx.rng(kr)
                    if not r: reject(bdir, ln, ['T-key', sl, kr], 'bad ref'); continue
                    hit = not ss or any(any(l.startswith(x) for l in ctx.lv.get(ctx.ordv[o], ())) for o in ctx.ords(r) for x in ss)
                    if not hit: reject(bdir, ln, ['T-key', sl, kr], "key passage lacks the theme's lemmas"); continue
                    w.edge('verse:' + r[0], 'has_theme', tid, G, GM, 0.8, ref=r[0], ref_end=r[1], note='key passage')
                ok[k] += 1
            elif k == 'K':  # K|theme-slug|range|note  (extra key passage for a theme)
                _, sl, rr, note = (f + [''] * 4)[:4]
                tid = 'theme:' + sl; r = ctx.rng(rr)
                if tid not in theme_strongs or not r: reject(bdir, ln, f, 'unknown theme or bad ref'); continue
                ss = theme_strongs[tid]
                hit = not ss or any(any(l.startswith(x) for l in ctx.lv.get(ctx.ordv[o], ())) for o in ctx.ords(r) for x in ss)
                if not hit: reject(bdir, ln, f, "key passage lacks the theme's lemmas"); continue
                w.edge('verse:' + r[0], 'has_theme', tid, G, GM, 0.8, ref=r[0], ref_end=r[1], note=note or 'key passage'); ok[k] += 1
            elif k == 'C':  # C|slug|Label|anchor_ranges|parties|sign|desc
                _, sl, lab, anchors, parties, sign, desc = (f + [''] * 7)[:7]
                rs = [ctx.rng(x) for x in anchors.split(';') if x.strip()]
                if not rs or None in rs: reject(bdir, ln, f, 'bad anchor ref'); continue
                cid = 'covenant:' + sl; add_obj(cid, 'Covenant', lab, None, {'sign': sign, 'description': desc})
                for r in rs: w.edge(cid, 'described_in', 'verse:' + r[0], G, GM, 0.9, ref=r[0], ref_end=r[1]); occ_add(cid, r)
                for p in [x for x in parties.split(',') if x.strip()]:
                    e_, c = ctx.resolve(p, rs[0], ('Person', 'Group', 'DivineName'), window=30)
                    if e_: w.edge(e_, 'party_to', cid, G, GM, c, ref=rs[0][0], ref_end=rs[0][1])
                    else: reject(bdir, ln, ['party', p], 'unresolved party')
                ok[k] += 1
            elif k == 'E':  # E|slug|Title|range|participants|places|themes
                _, sl, title, rr, parts, places, themes = (f + [''] * 7)[:7]
                r = ctx.rng(rr)
                if not r: reject(bdir, ln, f, 'bad ref'); continue
                eid = 'event:' + sl
                if eid in ctx.typ and db.execute('select method from object where id=?', (eid,)).fetchone()[0] != GM: eid = 'event:' + sl + '-g'
                add_obj(eid, 'Event', title, None, {'range': rr})
                w.edge(eid, 'described_in', 'verse:' + r[0], G, GM, 0.9, ref=r[0], ref_end=r[1]); occ_add(eid, r)
                # entity resolution against Theographic events: same_as if >=50% verse overlap
                R = set(ctx.ords(r))
                for te, n in db.execute("select src, count(*) from edge where rel='described_in' and source_id='src:theographic' and ref_start in (%s) group by src" % ','.join('?' * min(len(R), 900)), [ctx.ordv[o] for o in sorted(R)[:900]]):
                    tot = db.execute("select count(*) from edge where rel='described_in' and src=?", (te,)).fetchone()[0]
                    a, b = n / len(R), n / max(tot, 1)   # share of the Grok event / of the Theographic event
                    if min(a, b) >= 0.8: w.edge(eid, 'same_as', te, 'src:onto-rules', 'rule', round(min(a, b), 2), note='>=80% shared verses both ways', props={'reversible': True})
                    elif a >= 0.8 and b < 0.8: w.edge(eid, 'part_of', te, 'src:onto-rules', 'rule', 0.7, note='>=80% of its verses inside the larger event')
                    elif b >= 0.8 and a < 0.8: w.edge(te, 'part_of', eid, 'src:onto-rules', 'rule', 0.7, note='>=80% of its verses inside the larger event')
                for p in [x for x in parts.split(',') if x.strip()]:
                    e_, c = ctx.resolve(p, r, ('Person', 'Group', 'DivineName'))
                    if e_ and (ctx.text_has(r, p) or any(o in R or abs(o - min(R)) < 60 for o in ctx.occ.get(e_, [])[:5000])): w.edge(e_, 'participant_in', eid, G, GM, c, ref=r[0], ref_end=r[1])
                    else: reject(bdir, ln, ['participant', sl, p], 'unresolved or not in range')
                for p in [x for x in places.split(',') if x.strip()]:
                    e_, c = ctx.resolve(p, r, ('Place',))
                    if e_: w.edge(eid, 'occurred_at', e_, G, GM, c, ref=r[0], ref_end=r[1])
                    else: reject(bdir, ln, ['place', sl, p], 'unresolved place')
                for t in [x for x in themes.split(',') if x.strip()]:
                    if 'theme:' + t in ctx.typ: w.edge(eid, 'has_theme', 'theme:' + t, G, GM, 0.7)
                    else: reject(bdir, ln, ['theme', sl, t], 'unknown theme')
                ok[k] += 1
            elif k == 'P':  # P|slug|Label|promise_range|fulfil_ranges(;)|kind|claim_range
                _, sl, lab, pr, frs, kind, claim = (f + [''] * 7)[:7]
                r = ctx.rng(pr); fs = [ctx.rng(x) for x in frs.split(';') if x.strip()]
                if not r or not fs or None in fs: reject(bdir, ln, f, 'bad ref'); continue
                if kind not in ('explicit', 'applied', 'traditional', 'ot-internal'): reject(bdir, ln, f, 'bad kind'); continue
                ev = [ctx.linked(fr, r) for fr in fs]
                if kind == 'explicit' and claim:
                    cr = ctx.rng(claim)
                    if cr: ev.append(ctx.linked(cr, r))
                if not any(ev): reject(bdir, ln, f, 'no xref/word evidence between promise and fulfilment'); continue
                pid = 'prophecy:' + sl
                att = {'explicit': 'Fulfilment stated by the text itself (%s)' % (claim or frs), 'applied': 'NT applies the text to this fulfilment (%s)' % (claim or frs),
                       'traditional': 'Christian interpretive tradition (interpretation, not stated in the text)', 'ot-internal': 'Fulfilment narrated within the OT (%s)' % frs}[kind]
                add_obj(pid, 'Prophecy', lab, kind, {'promise': pr, 'fulfilment': frs, 'claim': claim, 'evidence': [x for x in ev if x], 'attribution': att})
                w.edge(pid, 'promises', 'verse:' + r[0], G, GM, 0.9, ref=r[0], ref_end=r[1])
                conf = {'explicit': 0.9, 'applied': 0.8, 'ot-internal': 0.85, 'traditional': 0.5}[kind]
                for fr, e1 in zip(fs, ev): w.edge('verse:' + fr[0], 'fulfills', pid, G, GM, conf, ref=fr[0], ref_end=fr[1], attribution=att, note='evidence: %s' % (e1 or 'via claim ref'))
                ok[k] += 1
            elif k in ('Q', 'A'):  # Q|nt_range|ot_range|formula
                _, a, b, note = (f + [''] * 4)[:4]
                ra, rb = ctx.rng(a), ctx.rng(b)
                if not ra or not rb: reject(bdir, ln, f, 'bad ref'); continue
                ev = ctx.linked(ra, rb)
                if not ev: reject(bdir, ln, f, 'no xref/word evidence'); continue
                w.edge('verse:' + ra[0], 'quotes' if k == 'Q' else 'alludes_to', 'verse:' + rb[0], G, GM, 0.85 if k == 'Q' else 0.6, ref=ra[0], ref_end=ra[1], note=note or None, props={'target_end': rb[1], 'evidence': ev})
                ok[k] += 1
            elif k == 'X':  # X|range_a|range_b|label
                _, a, b, lab = (f + [''] * 4)[:4]
                ra, rb = ctx.rng(a), ctx.rng(b)
                if not ra or not rb: reject(bdir, ln, f, 'bad ref'); continue
                ev = ctx.linked(ra, rb)
                if not ev: reject(bdir, ln, f, 'no xref/word evidence'); continue
                w.edge('verse:' + ra[0], 'parallel_to', 'verse:' + rb[0], G, GM, 0.85, ref=ra[0], ref_end=ra[1], note=lab, props={'target_end': rb[1], 'evidence': ev})
                ok[k] += 1
            elif k == 'R':  # R|src|rel|dst|evidence_range|note
                _, a, rel, b, rr, note = (f + [''] * 6)[:6]
                r = ctx.rng(rr)
                if not r: reject(bdir, ln, f, 'bad ref'); continue
                if rel not in ('rules_over', 'succeeded_by', 'prophet_to', 'disciple_of', 'parent_of', 'spouse_of', 'sibling_of', 'member_of', 'author_of', 'located_at', 'prefigures', 'born_at', 'died_at', 'participant_in', 'party_to'):
                    reject(bdir, ln, f, 'relation not allowed in R lines'); continue
                anyT = ('Person', 'Group', 'Place', 'DivineName', 'Event', 'Covenant')
                ea, ca = ctx.resolve(a, r, anyT, window=10); eb, cb = (b, 1.0) if b.startswith(('book:', 'chapter:', 'verse:')) else ctx.resolve(b, r, anyT, window=10)
                if not ea or not eb: reject(bdir, ln, f, 'unresolved entity'); continue
                w.edge(ea, rel, eb, G, GM, round(min(ca, cb, 0.9), 2), ref=r[0], ref_end=r[1], note=note or None,
                       attribution='traditional attribution (interpretation)' if rel in ('author_of', 'prefigures') else None)
                ok[k] += 1
            else: reject(bdir, ln, f, 'unknown line type')
        except Exception as ex:
            reject(bdir, ln, f, 'error: %r' % ex)
    # ---- rule: theme tagging across all verses from the Grok-defined lemma sets
    nt = 0
    for tid, ss in theme_strongs.items():
        if not ss: continue
        for o, ls in ctx.lv.items():
            if any(l.startswith(x) for l in ls for x in ss):
                w.edge('verse:' + o, 'has_theme', tid, 'src:onto-rules', 'rule', 0.5, ref=o, note="verse contains a theme lemma"); nt += 1
    # ---- rule: divine-name usage per verse (TAHOT/TAGNT tags)
    DIV = {'yhwh': ('H3068G', 'H3068H', 'H3068I', 'H3069'), 'yah': ('H3050',), 'elohim': ('H0430G', 'H0430H', 'H0430I'), 'adonai': ('H0136',), 'shaddai': ('H7706',),
           'el': ('H0410G',), 'elyon': ('H5945B', 'H5945H'), 'sabaoth': ('H6635B',), 'eloah': ('H0433',), 'theos': ('G2316',), 'kyrios': ('G2962',), 'abba': ('G0005',), 'pater': ('G3962',)}
    nd = 0
    for sl, ss in DIV.items():
        did = 'divine:' + sl
        if did not in ctx.typ: continue
        for o, ls in ctx.lv.items():
            if any(l in ss for l in ls): w.edge('verse:' + o, 'uses_divine_name', did, 'src:onto-rules', 'rule', 0.95 if sl not in ('theos', 'kyrios', 'pater') else 0.7, ref=o, note="Strong's tag " + ','.join(ss)); nd += 1
    for bdir in batches:
        (bdir / 'rejected.jsonl').write_text(''.join(json.dumps(x, ensure_ascii=False) + '\n' for x in rej[bdir]))
        db.execute('insert into run values(?,?,?,?,?,?,?,?,?)', (bdir.name, 'grok', None, seen_in[bdir], seen_in[bdir] - sum(1 for x in rej[bdir] if '|' in x['item'] and x['item'].split('|')[0] in order), len(rej[bdir]), str(bdir / 'prompt.md'), str(bdir / 'output.txt'), '2026-12-08'))
    db.commit()
    print('ok', dict(ok)); print('rejected', {b.name: len(v) for b, v in rej.items()}); print('theme rule edges', nt, 'divine-name edges', nd)
    print('new edges', dict(w.ec))

if __name__ == '__main__': main()
