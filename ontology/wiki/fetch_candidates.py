#!/usr/bin/env python3
"""Stage 1 of the Wikipedia linking: collect link candidates (metadata only: title, short description, 2-sentence intro, QID, disambiguation flag).
NOT a bulk download of Wikipedia: only batched title lookups / one search per unmatched name, to decide which article an ontology entity should link to.
Polite: descriptive User-Agent, one request at a time, ~0.25 s apart. Results cached in data-src/wiki/api-cache.jsonl (dated 2026-12-08).
Usage: python3 ontology/wiki/fetch_candidates.py            (idempotent; re-runs use the cache)"""
import json, re, sqlite3, sys, time, urllib.parse, urllib.request, collections, glob, os
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / 'data-src' / 'wiki' / 'api-cache.jsonl'
UA = 'BibleExplorerPrivate/1.0 (private single-user Bible study app; linking ontology names to Wikipedia titles; contact: owner via the build assistant)'
API = 'https://en.wikipedia.org/w/api.php'
cache = {}
if CACHE.exists():
    for l in CACHE.open():
        d = json.loads(l); cache[d['k']] = d['v']
def get(url, key):
    if key in cache: return cache[key]
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'application/json'})
            v = json.load(urllib.request.urlopen(req, timeout=40)); break
        except Exception as ex:
            time.sleep(2 + attempt * 3); v = None
    if v is None: return None
    cache[key] = v
    with CACHE.open('a') as f: f.write(json.dumps({'k': key, 'v': v}) + '\n')
    time.sleep(0.25); return v
def titles_lookup(titles):
    out = {}
    for i in range(0, len(titles), 20):
        batch = titles[i:i + 20]
        q = urllib.parse.urlencode({'action': 'query', 'format': 'json', 'redirects': 1, 'titles': '|'.join(batch), 'prop': 'pageprops|description|extracts', 'ppprop': 'disambiguation|wikibase_item',
                                    'exintro': 1, 'explaintext': 1, 'exsentences': 2, 'exlimit': 20, 'formatversion': 2})
        r = get(API + '?' + q, 't:' + '|'.join(batch))
        if not r: continue
        q = r.get('query', {}); norm = {n['from']: n['to'] for n in q.get('normalized', [])}; red = {n['from']: n['to'] for n in q.get('redirects', [])}
        pages = {p['title']: p for p in q.get('pages', [])}
        for t in batch:
            t2 = norm.get(t, t); t3 = red.get(t2, t2); p = pages.get(t3)
            if p and not p.get('missing'):
                pp = p.get('pageprops') or {}
                out[t] = {'title': p['title'], 'desc': p.get('description') or '', 'extract': (p.get('extract') or '')[:420], 'qid': pp.get('wikibase_item'), 'disambig': 'disambiguation' in pp, 'via': t}
    return out
def search(q):
    qs = urllib.parse.urlencode({'action': 'query', 'format': 'json', 'generator': 'search', 'gsrsearch': q, 'gsrlimit': 5, 'gsrnamespace': 0, 'prop': 'pageprops|description|extracts', 'ppprop': 'disambiguation|wikibase_item',
                                 'exintro': 1, 'explaintext': 1, 'exsentences': 2, 'exlimit': 5, 'formatversion': 2})
    r = get(API + '?' + qs, 's:' + q)
    res = []
    for p in sorted(((r or {}).get('query', {}).get('pages', [])), key=lambda p: p.get('index', 9)):
        pp = p.get('pageprops') or {}
        res.append({'title': p['title'], 'desc': p.get('description') or '', 'extract': (p.get('extract') or '')[:420], 'qid': pp.get('wikibase_item'), 'disambig': 'disambiguation' in pp, 'via': 'search:' + q})
    return res
def wd_sitelinks(qids):
    out = {}
    for i in range(0, len(qids), 50):
        b = qids[i:i + 50]
        q = urllib.parse.urlencode({'action': 'wbgetentities', 'format': 'json', 'ids': '|'.join(b), 'props': 'sitelinks', 'sitefilter': 'enwiki'})
        r = get('https://www.wikidata.org/w/api.php?' + q, 'wd:' + '|'.join(b))
        for k, e in ((r or {}).get('entities') or {}).items():
            sl = (e.get('sitelinks') or {}).get('enwiki')
            if sl: out[k] = sl['title']
    return out

def base(l): return re.sub(r'\s+\d+$', '', re.sub(r'\s*\([^)]*\)', '', l)).strip()
def main():
    onto = sqlite3.connect(ROOT / 'data' / 'ontology.sqlite'); geo = sqlite3.connect(ROOT / 'data' / 'geo.sqlite')
    cnt = collections.Counter()
    for s, n in onto.execute("select src,count(*) from edge where rel in ('occurs_in','described_in') group by 1"): cnt[s] = n
    ents = {}
    for t in ('Person', 'Group', 'Event', 'Theme', 'Place'):
        for i, l, st, pr in onto.execute("select id,label,subtype,props from object where type=?", (t,)):
            ents[i] = {'id': i, 'type': t, 'label': l, 'n': cnt[i]}
    # --- OpenBible links (Wikipedia URL and Wikidata QID) for places
    ob = glob.glob(str(ROOT / 'data-src' / 'x' / 'Bible-Geocoding-Data-*'))[0]
    anc = {}
    for l in open(ob + '/data/ancient.jsonl'):
        d = json.loads(l); anc[d['id']] = d
    links = {}   # id -> {wp_title, wp_url, qid, source}
    qids = set()
    for pid, obid in geo.execute("select id, ob_id from place where ob_id is not null"):
        ld = (anc.get(obid) or {}).get('linked_data') or {}
        e = {'obid': obid}
        if 'sf42caf' in ld: e['wp'] = ld['sf42caf']
        if 's7cc8b2' in ld: e['qid'] = ld['s7cc8b2'].get('id'); qids.add(e['qid'])
        if len(e) > 1: links[pid] = e
    sl = wd_sitelinks(sorted(q for q in qids if q))
    json.dump({'links': links, 'qid_title': sl}, open(ROOT / 'data-src' / 'wiki' / 'openbible-links.json', 'w'))
    print('openbible links', len(links), 'wikidata->enwiki', len(sl), file=sys.stderr)
    # --- candidate lookups for everything else
    todo = [e for e in ents.values() if not (e['type'] == 'Place' and e['id'] in links)]
    todo = [e for e in todo if e['type'] != 'Person' or e['n'] >= 2]
    todo = [e for e in todo if e['type'] != 'Place' or e['n'] >= 1]
    todo = [e for e in todo if e['type'] != 'Event' or e['n'] >= 1]
    sfx = {'Person': [' (biblical figure)', ' (biblical person)', ' (biblical character)', ' (Bible)', ' (prophet)', ' (apostle)', ' (Hebrew Bible)', ''],
           'Place': [' (biblical place)', ' (biblical city)', ' (ancient city)', ' (Bible)', ' (city)', ''],
           'Group': ['', ' (biblical)', ' (Bible)'], 'Event': ['', ' (biblical)', ' (Bible)'], 'Theme': ['', ' (Bible)', ' (biblical)', ' (Christianity)', ' (theology)']}
    allt = set()
    for e in todo:
        b = base(e['label']); e['base'] = b; e['titles'] = [b + s for s in sfx[e['type']]] if e['type'] != 'Group' else [e['label'], b]
        allt.update(e['titles'])
    allt = sorted(allt); print('entities', len(todo), 'titles', len(allt), file=sys.stderr)
    found = titles_lookup(allt)
    print('titles found', len(found), file=sys.stderr)
    out = []
    for n, e in enumerate(todo):
        cands = [found[t] | {'query_title': t} for t in e['titles'] if t in found]
        if not any((not c['disambig']) for c in cands) and e['type'] in ('Person', 'Place', 'Group', 'Event') and e['n'] >= 3:
            s = search(e['base'] + (' biblical' if e['type'] in ('Person', 'Place') else ' Bible'))
            cands += [c for c in s]
        e['cands'] = cands; out.append(e)
        if n % 200 == 0: print(n, '/', len(todo), file=sys.stderr)
    json.dump(out, open(ROOT / 'data-src' / 'wiki' / 'candidates.json', 'w'))
    print('done', len(out))
main()
