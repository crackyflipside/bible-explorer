"""BE-30: contested-readings source flags from the accuracy reviewer's tags.v2.jsonl are stored and shown, never hidden.
Run: python3 app/tests/test_interp_flags.py"""
import sys, json, sqlite3
from pathlib import Path
APP = Path(__file__).resolve().parent.parent; ROOT = APP.parent; sys.path.insert(0, str(APP))
import store as STOREMOD, interp as INTERPMOD
S = STOREMOD.Store(ROOT / 'data/bible.sqlite', None, ROOT / 'data/ontology.sqlite')
I = INTERPMOD.Interp(S)
fails = 0
def chk(name, ok, d=''):
    global fails
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else ' | ' + str(d)[:300])); fails += 0 if ok else 1

v2 = Path('audit/contested-tags/tags.v2.jsonl')
rows = [json.loads(l) for l in v2.read_text(encoding='utf-8').splitlines() if l.strip()] if v2.exists() else []
if rows:
    chk('v2 has all 477 rows', len(rows) == 477, len(rows))
    chk('v2: 9 rows with has_red_flag', sum(bool(t.get('has_red_flag')) for t in rows) == 9)

o = sqlite3.connect('file:%s?mode=ro' % (ROOT / 'data/ontology.sqlite'), uri=True)
red = yel = corr = 0; redrows = set()
for tbl in ('object', 'edge'):
    for id, props in o.execute("select id, props from %s where props like '%%interpretations%%'" % tbl):
        it = json.loads(props).get('interpretations') or {}
        if it.get('has_red_flag'): redrows.add(id)
        for rd in it.get('readings') or []:
            for s in rd['sources']:
                red += s.get('flag') == 'red'; yel += s.get('flag') == 'yellow'; corr += bool(s.get('original_locator'))
chk('db stores 10 red-flag sources', red == 10, red)
chk('db stores 23 yellow-flag sources', yel == 23, yel)
chk('db stores 11 corrected locators', corr == 11, corr)
chk('db: 9 rows flagged red', len(redrows) == 9, sorted(redrows))
src = o.execute("select sha256 from source where id='src:accuracy-review'").fetchone()[0]
import hashlib
if v2.exists(): chk('src:accuracy-review sha256 = tags.v2.jsonl', src == hashlib.sha256(v2.read_bytes()).hexdigest(), src)

# golgotha corrections resolve
g = sqlite3.connect('file:%s?mode=ro' % (ROOT / 'data/geo.sqlite'), uri=True)
chk('place:golgotha exists in ontology and geo', bool(o.execute("select 1 from object where id='place:golgotha'").fetchone()) and bool(g.execute("select 1 from place where id='place:golgotha'").fetchone()))
n_g = 0
for pid in ('place:skull', 'place:place-1153'):
    d = S.interp_detail(pid)
    for rd in d['readings']:
        for s in rd['sources']:
            if 'geo.sqlite candidate' in s['citation']:
                cid = s['citation'].split('candidate ')[1].split(' ')[0]
                n_g += 1
                chk('%s source %s resolves' % (pid, cid), cid.startswith('place:golgotha#') and bool(g.execute('select 1 from candidate where id=?', (cid,)).fetchone()), s['citation'])
chk('6 golgotha candidate citations', n_g == 6, n_g)

# drawer data
d = S.interp_detail('verse:1Cor.11.3')
fr = [s for rd in d['readings'] for s in rd['sources'] if s.get('flag') == 'red']
chk('1Cor 11:3 detail has 2 red sources with reason + evidence', d['has_red_flag'] and len(fr) == 2 and all(s.get('flag_reason') and s.get('flag_evidence') for s in fr), fr)
chk('1Cor 11:3 wrong attribution marked', any('wrong' in s['flag_reason'] for s in fr))
d = S.interp_detail('verse:Gen.3.15')
chk('Gen 3:15 has red + yellow', d['has_red_flag'] and d['n_yellow'] >= 1, (d['n_red'], d['n_yellow']))
d = S.interp_detail('person:michael-2068')
chk('michael: yellow keeps its note', any(s.get('flag') == 'yellow' and s.get('check_note') for rd in d['readings'] for s in rd['sources']))
inh = S.interp_detail(o.execute("select id from interp_index where inherited_from='prophecy:seed-of-the-woman' limit 1").fetchone()[0])
chk('inherited fulfills edge carries the red flag', inh['has_red_flag'], inh.get('inherited_from'))
pv = S.interp_passage(['Gen.3.15', 'Lev.18.22', '1Cor.11.3', '1Thess.4.17', '1Cor.11.24'])['verses']
chk('reader badges: 4 red-flag verses marked', all(pv[v]['has_red_flag'] for v in ('Gen.3.15', 'Lev.18.22', '1Cor.11.3', '1Thess.4.17')) and not pv.get('1Cor.11.24', {}).get('has_red_flag'), {k: v['has_red_flag'] for k, v in pv.items()})

# AI evidence and answer
for q, vid in (('What does Genesis 3:15 mean? Who is the seed of the woman?', 'verse:Gen.3.15'), ('What does 1 Corinthians 11:3 mean by head?', 'verse:1Cor.11.3')):
    ev = I.evidence_for(q, {'entities': []}, [vid[6:]])
    ids = [x['id'] for x in (ev or {}).get('items', [])]
    chk('AI evidence includes %s' % vid, vid in ids, ids)
    if not ev: continue
    txt = ' '.join(f['text'] for f in ev['facts'])
    chk('AI evidence for %s marks the red flag and not as checked' % vid, 'RED FLAG, not verified' in txt, txt[:400])
    fl = I.flags_for(ev['items'])
    chk('flags_for finds red flags for %s' % vid, any(f['flag'] == 'red' for f in fl), fl)
    lines = I.flag_lines(fl)
    chk('flag lines say red flag / not verified for %s' % vid, 'Red flag' in lines and 'Do not treat this source as verified' in lines, lines)
    app = I.appendix(ev['items'], [])
    if ev['items'][0].get('has_red_flag'): chk('appendix keeps the red flag for %s' % vid, 'Red flag' in app, app[-300:])
# a reading whose only sources are flagged must not be called checked
rd = {'sources': [{'citation': 'X', 'source_verified': True, 'flag': 'red', 'flag_reason': 'unverifiable'}]}
chk('flagged source never described as checked', 'source checked' not in I._src_txt(rd) and 'RED FLAG' in I._src_txt(rd), I._src_txt(rd))
print('RESULT: %s' % ('all passed' if not fails else '%d failed' % fails)); sys.exit(1 if fails else 0)
