"""Context-aware name resolver (audit fix accuracy review-2026-12-08 §4a/§5.1).
Replaces 'most mentions in a wide window' with context: exact evidence verse, nearby verses, same chapter/book,
era (Theographic min/max year vs the era of the evidence range), co-mentioned entities from the same item,
and family links / 'X son of Y' patronyms (kings). Ties -> None (ambiguous), never a guess."""
import re, bisect, json, statistics, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from grok_load import Ctx, VARIANTS

class Ctx2(Ctx):
    def __init__(s, db):
        super().__init__(db)
        s.year = {}
        for oid, p in db.execute("select id, props from object where type='Person' and props is not null"):
            try:
                d = json.loads(p); s.year[oid] = (int(d['minYear']), int(d['maxYear']))
            except Exception: pass
        s.label = {oid: re.sub(r'\s*\(.*\)$', '', lab or '').strip().lower() for oid, lab in db.execute("select id, label from object where type in ('Person','Place','Group','DivineName')")}
        s.alias_only = {}
        s.parents = {}
        for a, b in db.execute("select src, dst from edge where rel='parent_of'"): s.parents.setdefault(b, set()).add(a)
        s.book_rng = {}
        for o, n in s.vord.items():
            bk = o.split('.')[0]; lo, hi = s.book_rng.get(bk, (n, n)); s.book_rng[bk] = (min(lo, n), max(hi, n))
        s.by_prefix = {}
        for oid, lab in s.label.items():
            w = lab.split(' ')[0] if lab else ''
            if w: s.by_prefix.setdefault(w, set()).add(oid)
    def cnt(s, x, lo, hi):
        lst = s.occ.get(x, []); return bisect.bisect_right(lst, hi) - bisect.bisect_left(lst, lo)
    def era(s, a, b):
        ys = []
        for x, (y0, y1) in s.year.items():
            if y1 - y0 < 120 and s.cnt(x, a, b): ys.append((y0 + y1) / 2)
        return statistics.median(ys) if len(ys) >= 2 else None
    def candidates(s, name, types, a, b):
        n0 = VARIANTS.get(name.lower(), name.lower()); c = []
        for nm in (n0, 'mount ' + n0, re.sub(r'^mount ', '', n0), n0 + ' (mountain)', n0 + ' (town)', 'valley of ' + n0, 'brook ' + n0, re.sub(r'[^a-z]', '', n0)):
            c = [x for x in s.names.get(nm, ()) if s.typ.get(x) in types]
            if c: break
        # longer names that start with the name (Herod -> Herod Agrippa I) compete only if named in the exact evidence range
        if ' ' not in n0:
            for x in s.by_prefix.get(n0, ()):
                if x not in c and s.typ.get(x) in types and s.label.get(x, '') != n0 and s.cnt(x, a, b): c.append(x)
        return c
    def resolve(s, name, r, types, window=1, co=(), pred=None, succ=None, explain=False):
        name = name.strip()
        if ':' in name: return (name, 1.0) if name in s.typ or s.db.execute('select 1 from object where id=?', (name,)).fetchone() else (None, 0)
        a, b = s.vord[r[0]], s.vord[r[1]]
        c = s.candidates(name, types, a, b)
        if not c: return None, 0
        if len(c) == 1: return c[0], (0.9 if s.cnt(c[0], a - 40 * window, b + 40 * window) else 0.7)
        bk = r[0].split('.')[0]; blo, bhi = s.book_rng[bk]
        ch = s.chap['.'.join(r[0].split('.')[:2])]; clo, chi = s.vord[s.ordv[ch[0]]] if False else ch
        er = s.era(a, b)
        text = ' '.join(s.kjv.get(s.ordv.get(o), '') for o in range(a, b + 1))
        fathers = {m.lower() for m in re.findall(r"\b%s,? the son of (\w+)" % re.escape(name), text, re.I)}
        scored = []
        for x in c:
            sc = 1000 * min(s.cnt(x, a, b), 3) + 100 * min(s.cnt(x, a - 15, b + 15), 3) + 20 * min(s.cnt(x, clo, chi), 5) + 2 * min(s.cnt(x, blo, bhi), 10)
            if er is not None and x in s.year:
                y0, y1 = s.year[x]
                if y1 - y0 < 300: sc += 150 if y0 - 60 <= er <= y1 + 60 else -150
            for y in co:
                if y and y != x and set(s.occ.get(x, [])) & set(s.occ.get(y, [])): sc += 50
            if pred and pred in s.parents.get(x, set()): sc += 3000          # successor is the predecessor's son
            if succ and x in s.parents.get(succ, set()): sc += 3000          # predecessor is the successor's father
            if fathers and any(s.label.get(p, '') in fathers for p in s.parents.get(x, ())): sc += 2000
            if s.label.get(x, '') == name.lower(): sc += 1                 # exact label beats alias only on a tie-break point
            scored.append((sc, x))
        scored.sort(reverse=True)
        if explain: print(name, r, scored[:5])
        if scored[0][0] <= 0 or scored[0][0] == scored[1][0]: return None, 0
        gap = scored[0][0] - scored[1][0]
        return scored[0][1], (0.9 if gap >= 1000 else 0.8 if gap >= 100 else 0.6)
