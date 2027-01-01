#!/usr/bin/env python3
"""Seeded random sample of dictionary-entry -> ontology links for manual judgement. Usage: spotcheck.py [seed] -> prints, writes ontology/ref/spotcheck_sample.json"""
import sqlite3, json, zlib, re, random, sys
from pathlib import Path
R = Path(__file__).resolve().parents[2]
o = sqlite3.connect(R / 'data/ontology.sqlite'); d = sqlite3.connect(R / 'data/reference.sqlite')
lab = dict(o.execute('select id,label from object'))
random.seed(int(sys.argv[1]) if len(sys.argv) > 1 else 11)
rows = list(d.execute("select e.id,e.source_id,e.title,l.object_id,l.method,l.confidence from entry e join entry_link l on l.entry_id=e.id"))
S = []
for src, n in (('easton', 7), ('smith', 7), ('isbe', 7), ('nave', 7), ('hitchcock', 6), ('torrey', 6)): S += random.sample([r for r in rows if r[1] == src], n)
out = []
for r in S:
    t = re.sub(r'<[^>]+>', '', zlib.decompress(d.execute('select html from entry where id=?', (r[0],)).fetchone()[0]).decode())[:120].replace('\n', ' ')
    out.append({'entry': r[0], 'source': r[1], 'title': r[2], 'object': r[3], 'label': lab[r[3]], 'method': r[4], 'confidence': round(r[5], 2), 'text': t})
    print('%-4s|%-24s|%-30s|%.2f|%s' % (r[1][:4], r[2][:24], r[3][:30], r[5], t[:100]))
json.dump(out, open(R / 'ontology/ref/spotcheck_sample.json', 'w'), indent=1)
