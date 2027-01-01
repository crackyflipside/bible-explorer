"""Evidence recall per probe: before (the original ai.pack, saved in tools/baseline/ai_before.py) vs after (planner + retrieve)."""
import json, sys, os, importlib.util, time
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, APP)
import store, planner, retrieve, modes, embed
S = store.Store(APP + '/../data/bible.sqlite', APP + '/../data-private/esv.sqlite', APP + '/../data/ontology.sqlite', APP + '/../data-private/ontology-esv.sqlite')
cfg = json.load(open(APP + '/config.json'))
url = lambda: os.environ.get('BIBLE_OLLAMA_HOST', 'http://127.0.0.1:11435')
SEM = None if '--nosem' in sys.argv else embed.Semantic(APP + '/../data/embed', APP + '/../data-private/embed', url, cfg.get('ai'))
spec = importlib.util.spec_from_file_location('ai_before', APP + '/../tools/baseline/ai_before.py'); old = importlib.util.module_from_spec(spec); spec.loader.exec_module(old)
OLD = old.AI(S, cfg)
P = planner.Planner(S); R = retrieve.Retriever(S, SEM, cfg.get('ai'))
GEO = None
try:
    import geo as GEOMOD; GEO = GEOMOD.Geo(APP + '/../data/geo.sqlite', APP + '/geo_config.json', APP + '/../data-private', S, APP + '/../data-private/ontology-esv.sqlite')
except Exception as ex: print('geo off:', ex)
probes = json.load(open(APP + '/tests/probes.json')); rows = []
only = [a for a in sys.argv[1:] if not a.startswith('--')]
for p in probes:
    if only and p['id'] not in only: continue
    gold = set(p['gold'])
    b = OLD.pack(p['q']); bids = {i['id'] for i in b['snippets'] if not i.get('note')}
    t = time.time(); pl = P.plan(p['q']); a = R.gather(p['q'], pl, modes.RECIPES[pl['mode']], budget=7000, translations=modes.RECIPES[pl['mode']].get('translations'))
    aids = {i['id'] for i in a['snippets'] if i['kind'] == 'verse'}
    ge = GEO.evidence_for(p['q'], [r[0] for r in pl['refs']] or None, []) if GEO else None    # same as the GEO HOOK in ai.py
    if ge: aids |= set((ge.get('verses') or [])[:16])
    kinds = {}
    for i in a['snippets']: kinds[i['kind']] = kinds.get(i['kind'], 0) + 1
    row = {'id': p['id'], 'mode': pl['mode'], 'before': '%d/%d' % (len(gold & bids), len(gold)), 'after': '%d/%d' % (len(gold & aids), len(gold)),
           'b': len(gold & bids) / len(gold), 'a': len(gold & aids) / len(gold), 'missing': sorted(gold - aids), 'tokens_before': b['tokens'], 'tokens_after': a['tokens'], 'kinds': kinds, 'ms': int((time.time() - t) * 1000)}
    rows.append(row); print(json.dumps(row), flush=True)
print('MEAN before %.2f after %.2f' % (sum(r['b'] for r in rows) / len(rows), sum(r['a'] for r in rows) / len(rows)))
json.dump(rows, open(APP + '/tests/recall-%s.json' % ('nosem' if '--nosem' in sys.argv else 'sem'), 'w'), indent=1)
