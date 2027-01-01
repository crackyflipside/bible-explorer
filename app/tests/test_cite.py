"""Citation-check regression (map failures seen with the 2b model). Run: python3 app/tests/test_cite.py"""
import os, sys
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, APP)
import store as ST, cite
s = ST.Store(APP + '/../data/bible.sqlite', APP + '/../data-private/esv.sqlite', APP + '/../data/ontology.sqlite', APP + '/../data-private/ontology-esv.sqlite')
pack = [{'id': x['osis'], 'kind': 'verse', 'KJV': x['text']['KJV']} for x in s.verses(['Gen.35.19', 'Acts.27.8', 'Acts.28.1', 'Acts.20.16', 'Acts.27.41', 'Acts.27.3', 'Rom.9.7', 'Rom.9.8', 'Rom.9.9', 'Rom.9.10'], ['KJV'])]
facts = ['PLACE Malta: best site Malta at 35.9 N, 14.4 E; confidence certain. Named in [Acts 28:1].',
         cite.spell_direction('DISTANCE Bethlehem to Jerusalem: 8.4 km (5.2 miles) in a straight line, north (computed).')]
cases = [  # (sentence, expect: 'keep' | 'drop', substring expected in the kept text)
    ('Paul was shipwrecked on Malta [PLACE DATA].', 'keep', '[Acts 28:1] (app place data)'),
    ('Malta is also called Fair Havens or Lasea [Acts 27:8].', 'drop', ''),
    ('The ship ran aground where two seas met [Acts 27:41; 20:16].', 'keep', 'met [Acts 27:41].'),
    ('It was about 900 km away [Acts 28:1].', 'drop', ''),
    ('Bethlehem is 8.4 km in a straight line north of Jerusalem [Genesis 35:19].', 'drop', ''),
    ('Jerusalem lies north of Bethlehem, 8.4 km away [Genesis 35:19].', 'keep', 'Jerusalem lies north'),
    ("God's word regarding the birth of Isaac (Romans 9:7-10).", 'keep', '[Romans 9:7-10]'),
    ('They learned that the island was called Malta [Acts 28:1].', 'keep', 'called Malta'),
    ('Paul was in Philippi [Acts 16:12].', 'keep', '[Acts 16:12]'),          # BE-23: real verse not given, looked up, supports -> kept with flag
    ('Paul ate fish with the sailors [Acts 16:12].', 'drop', ''),             # BE-23: looked up, does not support -> removed
    ('God saves by grace through faith [ESV Study Bible note on Eph 2:8].', 'drop', ''),   # no note in this pack -> attribution unsupported
    ('Suggested verses to check:\n- Titus 3:5\n- Fake 99:99', 'keep', 'Titus 3:5'),
]
ok = 0
for sent, exp, sub in cases:
    r = cite.check(sent, pack, s, facts); kept = bool(r['text'].strip())
    good = (exp == 'keep' and kept and sub in r['text']) or (exp == 'drop' and not kept)
    ok += good; print('PASS' if good else 'FAIL', exp, '|', sent, '->', r['text'] or [d['reason'] for d in r['dropped']])
r = cite.check('Paul was in Philippi [Acts 16:12].', pack, s, facts); f = any('verse added by check' in x['reason'] for x in r['flagged'])
ok += f; print('PASS' if f else 'FAIL', 'flag | verse added by check flagged', r['added'])
r = cite.check('Suggested verses to check:\n- [Titus 3:5]\n- Fake 99:99', pack, s, facts); f = 'Fake' not in r['text'] and '[Titus' not in r['text'] and not r['cited']
ok += f; print('PASS' if f else 'FAIL', 'suggested list: plain refs, fake removed, not counted as cited |', r['text'].replace(chr(10), ' / '))
npack = pack + [{'kind': 'note', 'note': True, 'id': 'n1', 'range': 'Ephesians 2:8-9', 'start': 'Eph.2.8', 'end': 'Eph.2.9', 'text': 'Salvation is by grace through faith, not by works, a gift of God.'}]
r = cite.check('The ESV Study Bible note on Ephesians 2:8-9 says salvation comes by grace through faith as a gift of God.', npack, s, facts); f = bool(r['text']) and not r['flagged']
ok += f; print('PASS' if f else 'FAIL', 'note-sourced sentence kept, not flagged as uncited |', r['flagged'])
# BE-23b: concept bridges and the embedding meaning check
rpack = pack + [{'id': x['osis'], 'kind': 'verse', 'KJV': x['text']['KJV']} for x in s.verses(['Rom.8.28', 'Rom.8.29', 'Rom.8.39', 'John.10.28', 'Gen.1.1', 'Eph.2.8'], ['KJV'])]
extra = 0
r = cite.check('Believers will never be snatched away by any power [Romans 8:39; John 10:28].', rpack, s); f = '8:39' in r['text']
extra += 1; ok += f; print('PASS' if f else 'FAIL', 'bridge: snatched ~ separate keeps Rom 8:39 |', r['text'])
r = cite.check("It begins with God's election before the foundation of the world [Romans 8:29; Ephesians 2:8].", rpack, s); f = '8:29' in r['text']
extra += 1; ok += f; print('PASS' if f else 'FAIL', 'bridge: election ~ predestinate keeps Rom 8:29 |', r['text'])
r = cite.check('God created the heavens and the earth [Romans 8:28; Genesis 1:1].', rpack, s, sim=lambda t, ids: {o: 0.70 for o in ids}); f = '8:28' not in r['text']
extra += 1; ok += f; print('PASS' if f else 'FAIL', 'meaning check below threshold still removes |', r['text'])
r = cite.check('God created the heavens and the earth [Romans 8:28; Genesis 1:1].', rpack, s, sim=lambda t, ids: {o: 0.85 for o in ids}); f = '8:28' in r['text'] and any('meaning check' in x['reason'] for x in r['flagged'])
extra += 1; ok += f; print('PASS' if f else 'FAIL', 'meaning check above threshold keeps, flagged |', r['text'])
# BE-26b2: commentary labels as citations
cpack = rpack + [{'kind': 'commentary', 'note': True, 'id': 'cm:gill:Rom.8.28', 'ref': 'Romans 8:28', 'start': 'Rom.8.28', 'end': 'Rom.8.28', 'author': 'John Gill', 'work': 'Gill', 'text': 'all things work together for good'}]
r = cite.check('John Gill reads this as a spiritual and eternal good [COMMENTARY by John Gill on Romans 8:28].', cpack, s); f = '[Romans 8:28]' in r['text']
extra += 1; ok += f; print('PASS' if f else 'FAIL', 'commentary label becomes a verse citation |', r['text'], [d['reason'][:60] for d in r['dropped']])
r = cite.check('John Gill reads this as a good [COMMENTARY by John Gill on Romans 8:28].', rpack, s); f = '[Romans 8:28]' not in r['text'] or bool(r['dropped'])
extra += 1; ok += f; print('PASS' if f else 'FAIL', 'commentary label with no such excerpt given is not rewritten |', r['text'])
print('RESULT %d/%d' % (ok, len(cases) + 3 + extra))
