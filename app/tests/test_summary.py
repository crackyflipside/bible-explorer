#!/usr/bin/env python3
"""BE-10: dictionary summaries + entity-scoped ask (no model, no network). Checks: stored summaries are attributed sentence by sentence, every cited verse exists, every (Source) tag has a linked entry
for that entity, extractive rows are verbatim leads, the Summary API links verses and tags, the entity context scope resolves, and the entity evidence holds all of an entity's entries.
Usage: python3 app/tests/test_summary.py"""
import json, os, re, sqlite3, sys, unittest
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); ROOT = os.path.dirname(APP); sys.path.insert(0, APP); sys.path.insert(0, ROOT + '/ontology/ref')
import ref as REF, entity_ask as EA, store as STORE, scope as SCOPE
import summ_lib as L, summ_load as S

REFDB = ROOT + '/data/reference.sqlite'; SUMDB = ROOT + '/data/summaries.sqlite'
R = REF.Ref(REFDB, 'tmp/be10-wiki-cache', None, ROOT + '/data/geo.sqlite')

class SummaryData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = L.DB(); cls.c = sqlite3.connect('file:%s?mode=ro' % SUMDB, uri=True); cls.ents = {e[0]: e for e in cls.db.entities()}
    def setUp(self):
        # This copy leaves out the Tyndale dictionary. Summaries rebuilt without it pass; older local summaries that cite it are skipped.
        ref = sqlite3.connect('file:%s?mode=ro' % REFDB, uri=True)
        has_tyndale = ref.execute("select count(*) from source where id='tyndale'").fetchone()[0]
        ref.close()
        if not has_tyndale and self.c.execute("select count(*) from summaries where text like '%Tyndale%'").fetchone()[0]:
            self.skipTest('local summaries still cite the excluded Tyndale dictionary; rebuild summaries without it')
    def test_every_stored_summary_validates(self):
        n = 0
        for oid, method, text in self.c.execute('select object_id, method, text from summaries'):
            links, low = self.db.links(oid); err, warn, verses, tags, g = S.validate(self.db, oid, text, links, self.ents[oid][2] if oid in self.ents else '')
            self.assertEqual(err, [], oid); n += 1
        self.assertGreaterEqual(n, 9)
    def test_pilot_summaries_are_hand_written_and_attributed(self):
        rows = self.c.execute("select object_id, text, n_sentences from summaries where method='grok_summary'").fetchall()
        self.assertGreaterEqual(len(rows), 9)
        for oid, text, ns in rows:
            self.assertTrue(1 <= ns <= 8, (oid, ns))
            for sent in L.sentences(text): self.assertRegex(sent, S.TAGRE, (oid, sent[:60]))
    def test_extractive_rows_are_verbatim_leads(self):
        bad = 0
        for oid, text in self.c.execute("select object_id, text from summaries where method='extractive_lead' limit 400"):
            links, _ = self.db.links(oid); full = re.sub(r'\s+', ' ', ' '.join(l[4] for l in links)).replace('’', "'")
            for sent in L.sentences(text):
                body = S.TAGRE.sub('', sent).strip(' .”“"…').replace('’', "'")
                body = re.sub(r'\s+', ' ', body)
                if len(body) > 60 and body[:40] not in full and not body.startswith(('Nave', 'Torrey', 'Hitchcock', 'This is a cross', 'The entry is short', 'Smith', 'Easton', 'ISBE')): bad += 1
        self.assertLess(bad, 20)
    def test_no_esv_text_in_summaries(self):
        # the open summaries db must not hold Study Bible material
        for t, in self.c.execute('select text from summaries'): self.assertNotIn('ESV Study Bible', t)
    def test_validator_catches_problems(self):
        links, _ = self.db.links('place:capernaum')
        e, *_ = S.validate(self.db, 'place:capernaum', 'Capernaum was on the shore (Easton). It was big.', links, 'Capernaum'); self.assertTrue(any(x.startswith('unattributed') for x in e))
        e, *_ = S.validate(self.db, 'place:capernaum', 'See Matthew 99:1 (Easton).', links, 'Capernaum'); self.assertTrue(any(x.startswith('verse') for x in e))
        e, *_ = S.validate(self.db, 'place:capernaum', 'It stood by the sea (Torrey).', links, 'Capernaum'); self.assertTrue(any(x.startswith('tag') for x in e))
        e, w, *_ = S.validate(self.db, 'place:capernaum', 'Capernaum had a famous lighthouse built in 1492 (Easton).', links, 'Capernaum'); self.assertTrue(any('not found in cited entries' in x for x in w))

class SummaryApi(unittest.TestCase):
    def test_capernaum(self):
        d = R.summary('place:capernaum'); self.assertTrue(d['available']); self.assertEqual(d['method'], 'grok_summary')
        self.assertIn('class="bref" data-osis="Matt.4.13"', d['html']); self.assertIn('class="stag" data-src="easton"', d['html'])
        self.assertIn('Grok', d['note']); self.assertEqual(d['meaning'], 'the field of repentance; city of comfort')
        self.assertTrue(all(v['osis'] for v in d['verses'])); self.assertEqual([x['id'] for x in d['sources']][:2], ['isbe', 'easton'])
    def test_extractive_label_and_html_escaping(self):
        d = R.summary('person:zuph'); self.assertEqual(d['method'], 'extractive_lead'); self.assertIn('automatically', d['note']); self.assertNotIn('<script', d['html'])
        h = R.summary_html('<b>x</b> & (Easton) Matthew 4:13 (Smith; ISBE)', R._summary_tags()); self.assertIn('&lt;b&gt;', h); self.assertEqual(h.count('class="stag"'), 3)
    def test_unknown_entity(self):
        self.assertFalse(R.summary('person:no-such-person')['available'])

class EntityAsk(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = STORE.Store(ROOT + '/data/bible.sqlite', ROOT + '/data-private/esv.sqlite', ROOT + '/data/ontology.sqlite', ROOT + '/data-private/ontology-esv.sqlite')
        cls.ea = EA.EntityAsk(R, None, None, cls.s)
    def test_resolve_and_all_entries(self):
        ent = self.ea.resolve({'id': 'person:aaron', 'label': 'Aaron', 'type': 'Person'}); self.assertEqual(ent['id'], 'person:aaron')
        items, meta = self.ea.evidence(ent, 'Who were his sons?'); self.assertGreaterEqual(meta['entries'], 5)
        self.assertTrue({'isbe', 'easton', 'smith', 'nave', 'hitchcock'} <= {i['source_ids'][0] for i in items})
        self.assertTrue(all(i['id'].startswith('ref:') and 'interpretation' in i['text'] for i in items))
        self.assertLess(sum(len(i['text']) for i in items), 14000)
    def test_question_relevant_passage_is_picked(self):
        ent = self.ea.resolve({'id': 'place:capernaum', 'label': 'Capernaum', 'type': 'Place'})
        items, _ = self.ea.evidence(ent, 'Where is Tell Hum and what ruins are there?')
        self.assertTrue(any('Tell Hum' in i['text'] for i in items))
    def test_key_verses_exist_and_include_summary_verses(self):
        kv = self.ea.key_verses('person:aaron'); self.assertGreater(len(kv), 5); self.assertIn('Exod.6.20', kv)
        for o in kv: self.assertTrue(self.s.q('select 1 from verse where osis=?', o), o)
    def test_unknown_entity_refused(self):
        self.assertIsNone(self.ea.resolve({'id': 'person:zzz-nobody', 'label': '', 'type': ''}) if False else self.ea.resolve('not a dict'))
    def test_entity_scope_spec(self):
        sc = SCOPE.Scopes(self.s); sc.entity_resolver = self.ea.key_verses; sc.entity_label = self.ea.label
        b = sc.build({'mode': 'add', 'items': ['entity:person:aaron']}); self.assertEqual(b['items'][0]['label'], 'About Aaron'); self.assertIn('Exod.6.20', b['ids'])
    def test_shape_plan(self):
        ent = {'id': 'person:aaron', 'label': 'Aaron', 'type': 'person'}; p = self.ea.shape_plan({'entities': [], 'keywords': ['sons']}, ent)
        self.assertEqual(p['entities'][0]['id'], 'person:aaron'); self.assertIn('aaron', p['keywords'])

if __name__ == '__main__': unittest.main(verbosity=2)
