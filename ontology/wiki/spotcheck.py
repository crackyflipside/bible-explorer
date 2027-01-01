#!/usr/bin/env python3
"""Draw a seeded random sample of Wikipedia links and print entity vs live article summary for manual judgement (results in ontology/wiki/spotcheck.json)."""
import json, random, sqlite3, sys, time, urllib.parse, urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
L = json.load(open(ROOT / 'ontology/wiki/wiki_links.json')); d = sqlite3.connect(ROOT / 'data/ontology.sqlite')
lab = dict(d.execute('select id,label from object'))
random.seed(int(sys.argv[1]) if len(sys.argv) > 1 else 20261208)
def pick(f, n): 
    pool = [l for l in L if f(l)]; return random.sample(pool, min(n, len(pool)))
S = pick(lambda l: l['object_type'] == 'Place' and l['method'].startswith('source'), 16) + pick(lambda l: l['object_type'] == 'Place' and l['method'] == 'grok_match', 3) + pick(lambda l: l['object_type'] == 'Person' and l['confidence'] >= .9 and 'several' not in l['evidence'], 12) \
    + pick(lambda l: l['object_type'] == 'Person' and 'several' in l['evidence'], 3) + pick(lambda l: l['object_type'] == 'Event', 4) + pick(lambda l: l['object_type'] in ('Group', 'Theme'), 4)
UA = 'BibleExplorerPrivate/1.0 (private single-user Bible study app; contact: owner)'
res = []
for l in S:
    u = 'https://en.wikipedia.org/api/rest_v1/page/summary/' + urllib.parse.quote(l['title'].replace(' ', '_'), safe='(),')
    try: r = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=20)); desc = (r.get('description') or '') + ' :: ' + (r.get('extract') or '')[:110]
    except Exception as e: desc = 'ERR ' + str(e)
    res.append({'id': l['object_id'], 'label': lab[l['object_id']], 'title': l['title'], 'method': l['method'], 'article': desc}); time.sleep(.25)
    print('%-28s %-34s %-26s %s' % (l['object_id'][:28], l['title'][:34], l['method'][-9:], desc[:120]))
json.dump(res, open(ROOT / 'ontology/wiki/spotcheck.json', 'w'), indent=1)
