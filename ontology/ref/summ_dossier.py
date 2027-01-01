#!/usr/bin/env python3
"""Print compact dossiers (entity + linked dictionary entries, truncated) for writing summaries. Usage: summ_dossier.py <start> <count>  (rank by mentions)  |  summ_dossier.py id id ...
Skips ids already hand-written (method grok_summary) unless --all."""
import sys, sqlite3, re
import summ_lib as L
BUD = {'isbe': 330, 'easton': 250, 'smith': 230, 'tyndale': 270, 'cathen': 190, 'schaffd': 210, 'amtract': 190, 'nave': 230, 'hitchcock': 80, 'torrey': 120}
def clean(t, n, outline=False):
    if outline: t = '\n'.join(l for l in t.split('\n') if len(l) > 70 or re.search(r'[.!?]["”)]?$', l))
    t = re.sub(r'\s+', ' ', t.replace('\n', ' | ')).strip()
    return t if len(t) <= n else t[:n].rsplit(' ', 1)[0] + ' …[cut]'
MULT = 2.0 if '--x2' in sys.argv else 1.0
def main():
    d = L.DB(); a = [x for x in sys.argv[1:] if not x.startswith('--')]
    done = set()
    try:
        c = sqlite3.connect('file:%s?mode=ro' % L.SUMM_DB, uri=True); done = {r[0] for r in c.execute("select object_id from summaries where method='grok_summary'")}
    except Exception: pass
    ents = d.entities()
    if '--prio' in sys.argv:
        import json; pr = json.load(open(L.Path(__file__).parent / 'summ/priority.json')); em = {e[0]: e for e in ents}; sk = set(open(L.Path(__file__).parent / 'summ/skip.txt').read().split()) if (L.Path(__file__).parent / 'summ/skip.txt').exists() else set(); done |= sk
        sel = [em[o] for o in pr if o not in done and o in em][int(a[0]):int(a[0]) + int(a[1])]
    elif len(a) == 2 and a[0].isdigit(): sel = [e for e in ents if e[0] not in done][int(a[0]):int(a[0]) + int(a[1])] if '--all' not in sys.argv else ents[int(a[0]):int(a[0]) + int(a[1])]
    else: sel = [e for e in ents if e[0] in a]
    tot = 0; cap = 9700 if '--fit' in sys.argv else 10**9
    for oid, typ, lab, men in sel:
        ls, low = d.links(oid)
        blk = ['=== %s | %s | %s | mentions %d%s' % (oid, typ, lab, men, ' | LOW-CONF LINKS' if low else '')]
        for eid, src, title, conf, txt in ls:
            blk.append('[%s "%s"] %s' % (L.SRC_TAG[src], title, clean(txt, int(BUD.get(src, 500) * MULT), outline=L.SOURCES.get(src, {}).get('style') == 'body')))
        b = '\n'.join(blk)
        if tot and tot + len(b) > cap: break
        print(b); tot += len(b) + 1
if __name__ == '__main__': main()
