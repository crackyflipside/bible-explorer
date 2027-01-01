#!/usr/bin/env python3
"""Step 1 of the Grok name match: list Pleiades entries whose name resembles an ontology place's label/aliases.
Output ontology/geo/pleiades_candidates.jsonl for Grok to review (accept/reject -> grok_matches.jsonl). No coordinates are invented."""
import csv, gzip, json, math, re, sqlite3, unicodedata, collections
from pathlib import Path
R = Path(__file__).resolve().parents[2]
def norm(s): s = unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode().lower(); s = re.sub(r'\(.*?\)|\b\d+\b', ' ', s); return re.sub(r'[^a-z]+', '', s)
def hav(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b)); x = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2; return 12742 * math.asin(math.sqrt(min(1, x)))
pl = {}
with gzip.open(R / 'data-src/geo/pleiades-places-2026-12-08.csv.gz', 'rt') as f:
    for r in csv.DictReader(f):
        if r['reprLat']: pl[r['path'].rsplit('/', 1)[-1]] = dict(id=r['path'].rsplit('/', 1)[-1], title=r['title'], lat=float(r['reprLat']), lon=float(r['reprLong']), types=r['featureTypes'], prec=r['locationPrecision'], periods=r['timePeriodsKeys'])
idx = collections.defaultdict(set)
for p in pl.values(): idx[norm(p['title'])].add(p['id'])
with gzip.open(R / 'data-src/geo/pleiades-names-2026-12-08.csv.gz', 'rt') as f:
    for r in csv.DictReader(f):
        pid = r['pid'].rsplit('/', 1)[-1]
        if pid in pl:
            for n in (r['title'], r['nameTransliterated'], r['nameAttested']):
                for part in re.split(r'[,/]', n or ''):
                    if norm(part): idx[norm(part)].add(pid)
g = sqlite3.connect(R / 'data/geo.sqlite'); o = sqlite3.connect(R / 'data/ontology.sqlite')
alias = collections.defaultdict(set)
for i, n in o.execute("select object_id, name from alias where object_id like 'place:%'"): alias[i].add(n)
out = []
for pid, label, lat, lon, tier, plid, men in g.execute('select id,label,lat,lon,tier,pleiades_id,mentions from place'):
    if plid: continue
    if lat is not None and (lon > 50 or tier == 'certain' and men < 3): continue
    keys = {norm(label)} | {norm(a) for a in alias[pid]}
    hits = set().union(*(idx.get(k, set()) for k in keys if len(k) >= 3))
    c = []
    for h in hits:
        p = pl[h]; d = round(hav((lat, lon), (p['lat'], p['lon'])), 1) if lat is not None else None
        if d is None or d < 60: c.append(dict(p, km=d))
    if c: out.append(dict(place_id=pid, label=label, tier=tier, mentions=men, lat=lat, lon=lon, candidates=sorted(c, key=lambda x: x['km'] if x['km'] is not None else 9e9)[:6]))
(R / 'ontology/geo/pleiades_candidates.jsonl').write_text('\n'.join(json.dumps(x, ensure_ascii=False) for x in out) + '\n')
print(len(out), 'places with Pleiades name candidates;', sum(1 for x in out if x['lat'] is None), 'of them have no coordinates yet')
