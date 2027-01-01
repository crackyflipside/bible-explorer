#!/usr/bin/env python3
"""Sanity counts for data/bible.sqlite. Exit 1 if an expected count is off. Writes data/sanity.json."""
import json, sqlite3, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; db = sqlite3.connect(ROOT / 'data' / 'bible.sqlite')
Q = {
 'books': "select count(*) from book",
 'chapters_kjv': "select sum(chapters) from book",
 'kjv_verses': "select count(*) from verse_text where translation='KJV'",
 'kjv_ot_verses': "select sum(verses) from book where testament='OT'",
 'kjv_nt_verses': "select sum(verses) from book where testament='NT'",
 'asv_verses': "select count(*) from verse_text where translation='ASV'",
 'web_verses_66': "select count(*) from verse_text where translation='WEB'",
 'verses_outside_kjv_versification': "select count(*) from verse where kjv=0",
 'hebrew_words': "select count(*) from word where lang='hbo'",
 'greek_words': "select count(*) from word where lang='grc'",
 'hebrew_verses_with_words': "select count(distinct osis) from word where lang='hbo'",
 'greek_verses_with_words': "select count(distinct osis) from word where lang='grc'",
 'distinct_strongs_in_text': "select count(distinct strong) from word",
 'lexicon_entries': "select count(*) from lemma",
 'text_strongs_missing_from_lexicon': "select count(*) from (select distinct strong from word where strong<>'') s where not exists(select 1 from lemma l where l.strong=s.strong)",
 'xrefs': "select count(*) from xref",
 'xref_from_not_a_verse': "select count(*) from xref x where not exists(select 1 from verse v where v.osis=x.from_osis)",
 'xref_to_not_a_verse': "select count(*) from xref x where not exists(select 1 from verse v where v.osis=x.to_start)",
 'kjv_verses_without_original_words': "select count(*) from verse v where kjv=1 and not exists(select 1 from word w where w.osis=v.osis)",
 'xrefs_from_John.3.16': "select count(*) from xref where from_osis='John.3.16'",
}
EXPECT = {'books': 66, 'chapters_kjv': 1189, 'kjv_verses': 31102, 'kjv_ot_verses': 23145, 'kjv_nt_verses': 7957}
out = {k: db.execute(q).fetchone()[0] for k, q in Q.items()}; bad = 0
for k, v in out.items():
    flag = '' if k not in EXPECT else ('OK' if EXPECT[k] == v else 'MISMATCH expected %d' % EXPECT[k]); bad += flag.startswith('MIS')
    print('%-38s %8s %s' % (k, v, flag))
json.dump(out, open(ROOT / 'data' / 'sanity.json', 'w'), indent=1); sys.exit(1 if bad else 0)
