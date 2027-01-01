"""BE-9: seeded random sample of 30 entry->entity links per new source for manual judgement. Adds the ontology entity type, the entry lead text,
and the text of the existing ISBE/Easton/Smith entry linked to the same entity (to compare namesakes). Writes spot_<src>.txt"""
import json, random, sqlite3, sys, zlib, re
from pathlib import Path
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]
o = sqlite3.connect(f'file:{ROOT}/data/ontology.sqlite?mode=ro', uri=True)
obj = {r[0]: (r[1], r[2]) for r in o.execute('select id,type,label from object')}
cnt = collections = __import__('collections').Counter()
for s, n in o.execute("select src,count(*) from edge where rel in ('occurs_in','described_in') group by 1"): cnt[s] = n
d = sqlite3.connect(f'file:{ROOT}/data/reference.sqlite?mode=ro', uri=True)
def strip(h): return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', h)).strip()
def old_entries(oid):
    out = []
    for src, title, h in d.execute("select e.source_id,e.title,e.html from entry_link l join entry e on e.id=l.entry_id where l.object_id=? and e.source_id in ('isbe','easton','smith') order by case e.source_id when 'isbe' then 1 when 'easton' then 2 else 3 end limit 2", (oid,)):
        out.append('%s "%s": %s' % (src, title, strip(zlib.decompress(h).decode())[:160]))
    return out
PARSERS = {}
def entries(src):
    if src in PARSERS: return PARSERS[src]
    sys.path.insert(0, str(HERE))
    if src == 'tyndale': import parse_tyndale as P; es = P.load()[0]
    elif src == 'cathen':
        import parse_ce as P; sel = json.load(open(HERE / 'ce_selection.json')); es = P.load(select=set(sel))[0]
    elif src == 'schaffd': import parse_schaff as P; es = P.load()[0]
    elif src == 'amtract': import parse_amtract as P; es = P.load()
    PARSERS[src] = {e['key']: e for e in es}; return PARSERS[src]
src = sys.argv[1]; seed = int(sys.argv[2]) if len(sys.argv) > 2 else 9; n = int(sys.argv[3]) if len(sys.argv) > 3 else 30
links = json.load(open(HERE / ('links_%s.json' % src)))
random.seed(seed)
S = random.sample(links, min(n, len(links)))
E_ = entries(src)
lines = []
for i, (sid, key, title, oid, method, cf, ev) in enumerate(S, 1):
    t, lab = obj.get(oid, ('?', oid))
    txt = E_[key]['text'][:260].replace('\n', ' ') if key in E_ else ''
    lines.append('#%02d [%s %.2f] entry "%s"  ->  %s (%s, %d verses)\n     entry: %s\n     evidence: %s' % (i, method, cf, title, oid, t, cnt[oid], txt, ev))
    for x in old_entries(oid): lines.append('     old  ' + x)
out = '\n'.join(lines)
(HERE / ('spot_%s.txt' % src)).write_text(out); print(out)
