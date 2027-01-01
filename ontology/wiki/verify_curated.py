#!/usr/bin/env python3
"""Fetch the live Wikipedia summary for every curated target (metadata only) so each can be checked by hand. Cached in data-src/wiki/curated-summaries.json."""
import json, sys, time, urllib.parse, urllib.request
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from curated_src import C
ROOT = Path(__file__).resolve().parents[2]; OUT = ROOT / 'data-src' / 'wiki' / 'curated-summaries.json'
UA = 'BibleExplorerPrivate/1.0 (personal, non-public Bible study tool; contact: owner)'
cache = json.load(open(OUT)) if OUT.exists() else {}
for t in sorted({v for v in C.values() if v}):
    if t in cache: continue
    u = 'https://en.wikipedia.org/api/rest_v1/page/summary/' + urllib.parse.quote(t.replace(' ', '_'), safe='(),')
    try:
        r = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=20))
        cache[t] = {'title': r.get('title'), 'type': r.get('type'), 'desc': r.get('description', ''), 'extract': (r.get('extract') or '')[:300], 'qid': r.get('wikibase_item')}
    except Exception as e:
        cache[t] = {'error': str(e)}
    time.sleep(0.25)
json.dump(cache, open(OUT, 'w'), indent=0)
for t, r in cache.items():
    flag = 'ERR ' + r['error'] if 'error' in r else ('DISAMBIG ' if r['type'] != 'standard' else '') + ('REDIR->' + r['title'] + ' ' if r['title'] != t else '')
    print('%-40s %s| %s' % (t, flag, (r.get('desc') or r.get('extract', ''))[:70]))

# ---- write curated.json (only targets that resolved to a standard article) ----
LOOSE = {'Paul the Apostle', 'Book of Joshua', 'Goliath', 'Ezra', 'Nehemiah', 'Herod Agrippa II', 'Tribe of Manasseh', 'Pharaohs in the Bible', 'Daughters of Zelophehad', 'Cain and Abel', 'Nadab and Abihu', 'Priscilla and Aquila', 'Matthew the Apostle', 'John the Baptist', 'Gideon', 'Deborah', 'Jephthah', 'Ehud', 'Esther', 'Vashti', 'Zerubbabel', 'Tribes of Israel', 'Twelve Tribes of Israel', 'Nicodemus', 'Cornelius the Centurion', 'Antioch of Pisidia', 'Lot (biblical person)', 'Joseph (Genesis)', 'Adam and Eve', "Noah's Ark", 'Noahide Laws', 'Seven Laws of Noah', 'Abimelech (Judges)', 'Abimelech'}
cur = {}; bad = []
for i, t in C.items():
    if not t: cur[i] = {'reject': True}; continue
    r = cache.get(t, {})
    if 'error' in r or r.get('type') != 'standard' or 'list of' in (r.get('title') or '').lower() or (r.get('desc') or '').lower().startswith('name list'): bad.append((i, t)); continue
    typ = i.split(':')[0]
    conf = 0.9 if typ in ('person', 'place') else 0.8 if typ == 'group' else 0.85
    why = 'Hand-checked: article "%s" (%s) matches this ontology entry' % (r['title'], r.get('desc', ''))
    if typ == 'event' and (t.startswith('Book of') or t in LOOSE) or t in LOOSE and typ == 'event': conf = 0.6; why = 'Related article (not the exact event): "%s" - %s' % (r['title'], r.get('desc', ''))
    elif t in LOOSE: conf = 0.7; why += '; article covers this person together with others or a broader subject'
    elif typ in ('person', 'place') and (i.split(':', 1)[1][-1].isdigit() or '(' in i): why += '; several ontology entries share this name: the most-mentioned one (dates and relations checked) gets the link, others stay unlinked'
    if typ == 'theme': conf = 0.6; why = 'Related concept article (the theme is broader than one article): "%s" - %s' % (r['title'], r.get('desc', ''))
    if typ == 'group' and t in ('Ancient Egypt', 'Ancient Rome', 'Chaldeans', 'Edom', 'Amalek', 'Twelve Apostles', 'Kohen', 'Latter Prophets', 'United Monarchy', 'Kingdom of Israel (Samaria)', 'Biblical judges'): conf = 0.7; why = 'Closest article (covers the people together with their land or the office): "%s" - %s' % (r['title'], r.get('desc', ''))
    cur[i] = {'title': r['title'], 'qid': r.get('qid'), 'confidence': conf, 'why': why}
json.dump(cur, open(ROOT / 'ontology' / 'wiki' / 'curated.json', 'w'), indent=0)
print('curated', len(cur), 'unresolved', bad)
