#!/usr/bin/env python3
"""Stage 2: decide Wikipedia links. Inputs: data-src/wiki/openbible-links.json (OpenBible geocoding: Wikipedia URLs + Wikidata QIDs, resolved to enwiki titles),
data-src/wiki/candidates.json (stage 1 lookups), ontology/wiki/curated.json (hand-checked decisions by the build assistant: title, or reject).
Output: ontology/wiki/wiki_links.jsonl, ontology/wiki/review.md (everything not taken from a source, for spot-checking).
Methods: source_openbible_wikipedia, source_openbible_wikidata (a Wikidata item's English sitelink), grok_match (candidate lookup + my check against description/intro), curated (my explicit decision).
Rule: a label with a qualifier in brackets, or one name shared by several ontology entities, is NEVER matched by its bare name; only curated.json can link it."""
import json, re, sqlite3, collections, urllib.parse
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
W = ROOT / 'data-src' / 'wiki'
onto = sqlite3.connect(ROOT / 'data' / 'ontology.sqlite')
ents = {i: (t, l) for i, t, l in onto.execute("select id,type,label from object")}
cnt = collections.Counter()
for s, n in onto.execute("select src,count(*) from edge where rel in ('occurs_in','described_in') group by 1"): cnt[s] = n
def base(l): return re.sub(r'\s+\d+$', '', re.sub(r'\s*\([^)]*\)', '', l)).strip()
bases = collections.defaultdict(list)
for i, (t, l) in ents.items(): bases[(t, base(l).lower())].append(i)
def qualified(i):
    t, l = ents[i]
    return bool(re.search(r'\([^)]*\)', l)) or re.search(r'\s\d+$', l) is not None or len(bases[(t, base(l).lower())]) > 1
BIBLE = re.compile(r'biblical|\bbible\b|hebrew bible|old testament|new testament|apostle|prophet|israelite|patriarch|king of (israel|judah)|book of|gospel|torah|\bjewish\b|judaism|christian|saint\b|\bmoabite|ammonite|edomite|canaan|philistin|tribe of|levit|priest|judges|exodus|genesis|messiah|jesus|john the baptist|\bpaul\b|disciple', re.I)
ANC = re.compile(r'ancient|biblical|\bbible\b|city|town|village|mountain|river|region|kingdom|valley|island|sea\b|lake|desert|wilderness|hill|brook|spring|settlement|archaeological|tel\b|tell\b', re.I)
PERSON_D = re.compile(r'figure|character|\bson of|daughter of|wife of|brother|sister|prophet|\bking\b|queen|priest|apostle|disciple|judge|patriarch|matriarch|saint|governor|general|leader|\bman\b|woman|servant|official|bishop|monarch|tetrarch|emperor|lawyer|israelite|person|evangelist|scribe|soldier|commander|ruler|steward|physician|missionary|centurion|apostle|handmaid|king of|prince|princess|hebrew bible character|villain|wonder-worker|seer', re.I)
PLACE_D = re.compile(r'\bcity\b|\btown\b|village|\bplace\b|region|mountain|river|valley|kingdom|\bnation\b|\btribe\b|island|\bsite\b|\blake\b|\bsea\b|desert|wilderness|settlement|\bhill\b|spring|brook|territory|\bland\b|\barea\b|ancient|archaeological|\btell\b|\btel\b|province|district|plain|port\b|harbou?r|well\b|forest|wadi|oasis|\bbattle', re.I)
BADDESC = re.compile(r'\bfilm\b|\balbum\b|\bsong\b|\bnovel\b|\bband\b|\bsurname\b|\bgiven name\b|\bgiven names\b|\bfootballer|\bactor\b|\bactress\b|\bsingle\b|\bvideo game|television|\bcompany\b|\bunincorporated|\bcensus|\bpolitician|\bAmerican|\bBritish|\bAustralian|\bcricketer|\bmusician', re.I)
out = {}; review = []
# 1. OpenBible (places)
ob = json.load(open(W / 'openbible-links.json')); qt = ob['qid_title']
for pid, e in ob['links'].items():
    title = None; method = None; ev = None; q = e.get('qid'); kind = 'article'
    if e.get('wp'):
        u = e['wp']['url']; t = urllib.parse.unquote(u.split('/wiki/')[1]) if '/wiki/' in u else None
        if t:
            frag = ''
            if '#' in t: t, frag = t.split('#', 1); kind = 'section'
            title = t.replace('_', ' '); method = 'source_openbible_wikipedia'; ev = 'OpenBible.info Bible Geocoding data links this place to ' + u + (' (a section of a list article)' if kind == 'section' else '')
    if not title and q and q in qt:
        title = qt[q]; method = 'source_openbible_wikidata'; ev = 'OpenBible.info Bible Geocoding data gives Wikidata %s; its English Wikipedia sitelink is "%s"' % (q, title)
    if title:
        out[pid] = {'object_id': pid, 'object_type': 'Place', 'title': title, 'qid': q, 'kind': kind, 'method': method, 'confidence': 0.95 if kind == 'article' else 0.6, 'source_id': 'src:openbible-geo', 'evidence': ev}
# 2. candidate lookups -> grok_match (my gate), curated overrides
cands = json.load(open(W / 'candidates.json')); cur = json.load(open(ROOT / 'ontology' / 'wiki' / 'curated.json')) if (ROOT / 'ontology' / 'wiki' / 'curated.json').exists() else {}
def norm(s): return re.sub(r'[^a-z0-9]+', ' ', s.lower()).strip()
for e in cands:
    i = e['id']; t, label = ents[i]
    if i in out or i in cur: continue
    b = e['base']; ok = None
    if qualified(i) and t in ('Person', 'Place'): review.append((i, label, e['n'], 'SKIP: qualified/shared name; curated only', '', '')); continue
    for c in e.get('cands', []):
        if c['disambig']: continue
        txt = c['desc'] + ' ' + c['extract']
        tt = re.sub(r'\s*\([^)]*\)', '', c['title']).strip()
        searched = c['via'].startswith('search:')
        nameok = norm(tt) == norm(b) or (searched and norm(tt).startswith(norm(b))) or norm(c.get('query_title', '')) in (norm(b),) and norm(tt) == norm(b)
        if not nameok: continue
        qt_ = c.get('query_title', '')
        if re.search(r'\((prophet|apostle|Hebrew Bible)\)$', qt_): continue           # guessed occupation suffixes are not safe: curated only
        d0 = c['desc'] or re.split(r'(?<=[.!?])\s', c['extract'])[0] if (c['desc'] or c['extract']) else ''
        pd, ld = bool(PERSON_D.search(d0)), bool(PLACE_D.search(d0))
        if not d0.strip(): continue                                                    # no description: cannot verify the type
        if t == 'Person':
            if BIBLE.search(txt) and not BADDESC.search(c['desc']) and not (ld and not pd) and (pd or not ld): ok = c
        elif t == 'Place':
            if (BIBLE.search(txt) or re.search(r'ancient|israel|judah|palestine|canaan|levant|egypt|syria|jordan|lebanon|turkey|iraq', txt, re.I)) and ANC.search(txt) and not BADDESC.search(c['desc']) and ld and not (pd and not ld): ok = c
        else:   # Group / Event / Theme: looser, but needs a biblical or religious cue; reviewed by hand below
            if BIBLE.search(txt) and not BADDESC.search(c['desc']) and not re.search(r'painting|artwork|sculpture', d0, re.I): ok = c
        if ok: break
    if ok:
        searched = ok['via'].startswith('search:')
        conf = 0.7 if searched else (0.9 if re.search(r'biblical|bible|hebrew bible|old testament|new testament', ok['desc'] + ok['extract'], re.I) else 0.8)
        if t in ('Group', 'Event', 'Theme'): conf = min(conf, 0.75)
        out[i] = {'object_id': i, 'object_type': t, 'title': ok['title'], 'qid': ok.get('qid'), 'kind': 'article', 'method': 'grok_match', 'confidence': conf, 'source_id': 'src:grok-wiki-match',
                  'evidence': 'Name "%s" matched Wikipedia "%s" (%s); description: %s' % (b, ok['title'], 'search' if searched else 'title lookup ' + ok['via'], ok['desc'] or ok['extract'][:100])}
        review.append((i, label, e['n'], ok['title'], ok['desc'][:60], 'conf %.2f %s' % (conf, 'search' if searched else '')))
    else:
        review.append((i, label, e['n'], 'NO MATCH', '', ''))
# 3. curated
for i, c in cur.items():
    if i not in ents: continue
    if c.get('reject'): out.pop(i, None); continue
    if i in out and out[i]['title'] == c['title']: continue          # a sourced link to the same article keeps its better provenance
    out[i] = {'object_id': i, 'object_type': ents[i][0], 'title': c['title'], 'qid': c.get('qid'), 'kind': c.get('kind', 'article'), 'method': 'grok_match', 'confidence': c.get('confidence', 0.9), 'source_id': 'src:grok-wiki-match',
              'evidence': c.get('why') or 'Checked by hand against the article description and the ontology entry (dates, relatives, place)'}
# 4. validate every target title against the live API (metadata only, 50 titles per request): drop missing pages, disambiguation pages and "List of ..." pages; store the canonical (redirect-resolved) title and QID
import time, urllib.request
PP = W / 'pageprops.json'; pp = json.load(open(PP)) if PP.exists() else {}
UA = 'BibleExplorerPrivate/1.0 (private single-user Bible study app; contact: owner)'
need = sorted({v['title'] for v in out.values()} - set(pp))
for k in range(0, len(need), 50):
    chunk = need[k:k + 50]
    u = 'https://en.wikipedia.org/w/api.php?action=query&format=json&redirects=1&prop=pageprops&ppprop=disambiguation|wikibase_item&titles=' + urllib.parse.quote('|'.join(chunk))
    r = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=30))['query']
    m = {}
    for x in r.get('normalized', []): m[x['from']] = x['to']
    for x in r.get('redirects', []): m[x['from']] = x['to']
    pages = {p_['title']: p_ for p_ in r['pages'].values()}
    for t in chunk:
        t2 = m.get(t, t); t2 = m.get(t2, t2); p_ = pages.get(t2)
        pp[t] = None if (p_ is None or 'missing' in p_) else {'title': p_['title'], 'disambig': 'disambiguation' in p_.get('pageprops', {}), 'qid': p_.get('pageprops', {}).get('wikibase_item')}
    time.sleep(0.3)
json.dump(pp, open(PP, 'w'), indent=0)
dropped = collections.Counter()
for i in list(out):
    v = out[i]; r = pp.get(v['title'])
    if r is None: dropped['missing'] += 1; del out[i]; continue
    if r['disambig']: dropped['disambiguation'] += 1; del out[i]; continue
    if r['title'].lower().startswith('list of') : dropped['list page'] += 1; del out[i]; continue
    if r['title'] != v['title'] and v['kind'] == 'article': v['title'] = r['title']
    v['qid'] = v.get('qid') or r.get('qid')
print('dropped', dict(dropped))
json.dump(sorted(out.values(), key=lambda r: r['object_id']), open(ROOT / 'ontology' / 'wiki' / 'wiki_links.json', 'w'), indent=0)
with open(ROOT / 'ontology' / 'wiki' / 'review.md', 'w') as f:
    f.write('# Wikipedia link review (non-source links)\n\n| id | label | verses | Wikipedia | description | note |\n|---|---|---|---|---|---|\n')
    for r in sorted(review, key=lambda r: (r[3] in ('NO MATCH',) or r[3].startswith('SKIP'), -r[2])): f.write('| %s | %s | %s | %s | %s | %s |\n' % r)
by = collections.Counter((v['object_type'], v['method']) for v in out.values()); print(dict(by), len(out))
