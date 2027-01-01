#!/usr/bin/env python3
"""Spot-check of Grok gazetteer matches: compare the matched Pleiades point and the geo.sqlite best site with independently known
coordinates (Grok's general knowledge of well-known sites, approximate to ~1-2 km). Pass = both within 5 km. Writes ontology/geo/spotcheck.md."""
import json, math, sqlite3
from pathlib import Path
R = Path(__file__).resolve().parents[2]
KNOWN = {'ephesus': (37.941, 27.342), 'philippi': (41.013, 24.286), 'thessalonica': (40.640, 22.944), 'berea': (40.524, 22.202), 'iconium': (37.871, 32.485),
 'lystra': (37.600, 32.340), 'derbe': (37.350, 33.360), 'tarsus': (36.917, 34.893), 'damascus': (33.511, 36.306), 'babylon': (32.536, 44.421), 'susa': (32.190, 48.257),
 'memphis': (29.849, 31.255), 'syene': (24.089, 32.899), 'jerusalem': (31.778, 35.235), 'jericho': (31.871, 35.444), 'bethlehem-218': (31.705, 35.200), 'nazareth': (32.700, 35.297),
 'megiddo': (32.585, 35.185), 'lachish': (31.565, 34.849), 'gezer': (31.859, 34.920), 'ashkelon': (31.664, 34.546), 'ashdod': (31.753, 34.658), 'ekron': (31.778, 34.850),
 'gaza': (31.500, 34.460), 'joppa': (32.054, 34.751), 'caesarea': (32.500, 34.892), 'sidon-494': (33.563, 35.371), 'gebal': (34.120, 35.647), 'dan-323': (33.249, 35.652),
 'beth-shean': (32.504, 35.503), 'tirzah': (32.287, 35.338), 'hamath': (35.135, 36.750), 'tema': (27.630, 38.550), 'cyrene': (32.825, 21.858), 'mount-ebal': (32.235, 35.274), 'areopagus': (37.972, 23.723)}
def hav(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b)); x = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2; return 12742 * math.asin(math.sqrt(min(1, x)))
gm = {json.loads(l)['place_id']: json.loads(l) for l in open(R / 'ontology/geo/grok_matches.jsonl')}
g = sqlite3.connect(R / 'data/geo.sqlite'); rows = []; ok = 0
for k, kn in KNOWN.items():
    pid = 'place:' + k; m = gm.get(pid); b = g.execute('select lat, lon, tier from place where id=?', (pid,)).fetchone()
    dm = hav(kn, (m['lat'], m['lon'])) if m and m.get('accept') else None; db_ = hav(kn, b[:2]) if b and b[0] is not None else None
    p = dm is not None and dm < 5 and db_ is not None and db_ < 5; ok += p
    rows.append('| %s | %s | %s | %s | %s | %s |' % (k, m['target'] + ' (' + m['target_id'] + ')' if m else '-', '%.1f' % dm if dm is not None else '-', '%.1f' % db_ if db_ is not None else '-', b[2] if b else '-', 'PASS' if p else 'FAIL'))
md = ['# Spot-check of Grok gazetteer matches', '', '%d / %d pass (matched Pleiades point and best site both within 5 km of the known location).' % (ok, len(KNOWN)), '',
      '| Place | Pleiades match | km match→known | km best→known | tier | result |', '|---|---|---|---|---|---|'] + rows
(R / 'ontology/geo/spotcheck.md').write_text('\n'.join(md) + '\n'); print('\n'.join(md))
