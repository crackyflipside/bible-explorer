#!/usr/bin/env python3
"""Reference reader tests (no network, no model): Wikipedia sanitizer and cache cap, title validation, reference.sqlite invariants (licenses, provenance, namesake safeguards),
Wikipedia link rules, entity cards, search, verse index, and the attributed evidence for the Ask panel.  Usage: python3 app/tests/test_ref.py"""
import json, os, re, sqlite3, sys, tempfile, time, unittest, zlib
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, APP); ROOT = os.path.dirname(APP)
import wiki as W, ref as REF

SAMPLE = '''<html about="//en.wikipedia.org/wiki/Special:Redirect/revision/123"><head><title>Aaron</title><style>.x{}</style><script>alert(1)</script></head><body>
<section data-mw-section-id="0"><p>Aaron was a <a rel="mw:WikiLink" href="./Priest" title="Priest">priest</a> and <a rel="mw:ExtLink" href="https://evil.example/x" onclick="steal()">a site</a>
<a rel="mw:WikiLink" href="./File:X.jpg">file</a><img src="x.jpg" onerror="alert(2)"><sup class="mw-ref reference">[1]</sup></p><iframe src="https://evil.example"></iframe>
<table class="infobox"><tr><th>Born</th><td>Egypt</td></tr></table></section>
<section data-mw-section-id="9"><h2 id="References">References</h2><ol class="references"><li>ref text</li></ol></section></body></html>'''

class WikiTests(unittest.TestCase):
    def test_sanitize(self):
        h, rev = W.sanitize(SAMPLE)
        for bad in ('<script', 'alert', 'onclick', 'onerror', '<img', '<iframe', 'evil.example', 'href=', 'steal', 'ref text', 'File:X'): self.assertNotIn(bad, h)
        self.assertIn('<a class="wlink" data-title="Priest">priest</a>', h); self.assertIn('a site', h); self.assertIn('class="infobox"', h); self.assertEqual(rev, '123')
    def test_titles(self):
        for t in ('', '<b>', 'Special:Random', 'File:X.jpg', 'a' * 201, 'x|y', 'a#b', 'Talk:Aaron', 'Template:Foo'): self.assertFalse(W.WikiReader.valid(t), t)
        for t in ('Aaron', 'Antioch of Pisidia', "Daniel in the lions' den", 'Hezekiah', 'Mary, mother of Jesus'): self.assertTrue(W.WikiReader.valid(t), t)
    def test_cache_cap_and_attribution(self):
        d = tempfile.mkdtemp(); r = W.WikiReader(d); old = W.MAX_MB; W.MAX_MB = 0.01
        try:
            db = r._db()
            for i in range(30): db.execute('insert into article values (?,?,?,?,?,?,?)', ('t%d' % i, 'T%d' % i, time.time(), time.time() + i, '1', 2000, 'x' * 2000))
            db.commit(); r._prune(db); n, tot = db.execute('select count(*), sum(size) from article').fetchone(); db.close()
        finally: W.MAX_MB = old
        self.assertLessEqual(tot, 0.01 * 1024 * 1024); self.assertGreater(n, 0)
        db = r._db(); db.execute('insert into article values (?,?,?,?,?,?,?)', ('aaron', 'Aaron', time.time(), time.time(), '77', 5, '<p>x</p>')); db.commit(); db.close()
        a, code = r.article('Aaron'); self.assertEqual(code, 200); self.assertTrue(a['cached']); self.assertEqual(a['license'], 'CC BY-SA 4.0')
        for s in ('Wikipedia', 'revision 77', 'CC BY-SA 4.0'): self.assertIn(s, a['attribution'])
        self.assertIn('en.wikipedia.org/wiki/Aaron', a['url']); self.assertIn('action=history', a['history_url'])
    def test_user_agent_and_rate_limit(self):
        self.assertIn('BibleExplorerPrivate', W.UA); self.assertGreaterEqual(W.MIN_GAP, 1.0); self.assertEqual(W.HOST, 'en.wikipedia.org')

DB = ROOT + '/data/reference.sqlite'
@unittest.skipUnless(os.path.exists(DB), 'data/reference.sqlite missing (python3 ontology/ref_build.py)')
class RefDbTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.R = REF.Ref(DB, tempfile.mkdtemp(), None, ROOT + '/data/geo.sqlite'); cls.db = sqlite3.connect(DB); cls.db.row_factory = sqlite3.Row
    def q(self, sql, a=()): return self.db.execute(sql, a).fetchall()
    def test_sources_licensed(self):
        S = {r['id']: r for r in self.q("select * from source where kind in ('dictionary','encyclopedia','names','topical','topic')")}
        old = {'easton', 'smith', 'isbe', 'hitchcock', 'nave', 'torrey'}; be9 = {'cathen', 'schaffd', 'amtract'}   # BE-9 added encyclopedias/dictionaries; Tyndale is left out of this copy (entries quote the copyrighted NLT)
        self.assertEqual(set(S), old | be9)
        with open(ROOT + '/data-src/ref/SHA256SUMS') as f: sums = f.read()
        with open(ROOT + '/data-src/ref/be9/SHA256SUMS') as f: sums9 = f.read()
        for sid, r in S.items():
            if sid in old: self.assertTrue(r['license'].startswith('Public domain'), sid); self.assertIn(r['sha256'], sums, sid); self.assertTrue(r['url'].startswith('https://www.crosswire.org/'))
            else:   # BE-9: Tyndale is CC BY-SA 4.0 (credit required); the other three are public domain; pins are in data-src/ref/be9
                self.assertIn(r['sha256'], sums9, sid)
                if sid == 'tyndale': self.assertIn('CC BY-SA 4.0', r['license']); self.assertIn('Adapted from Tyndale Open Bible Dictionary', r['attribution'])
                else: self.assertTrue(r['license'].startswith('Public domain'), sid)
            self.assertGreater(r['n_entries'], 500)
            self.assertIn('interpretation', r['label'].lower())
    def test_no_esv_and_no_other_tables(self):
        tabs = {r[0] for r in self.q("select name from sqlite_master where type='table'")}
        self.assertTrue(not any('esv' in t.lower() for t in tabs), tabs)
        txt = ' '.join(zlib.decompress(r[0]).decode() for r in self.q("select html from entry limit 500"))
        self.assertNotIn('Crossway', txt)
    def test_every_link_has_provenance(self):
        for t, cols in (('entry_link', 'method,confidence,evidence'), ('wiki_link', 'method,confidence,evidence,source_id,title')):
            n = self.q('select count(*) from %s where %s' % (t, ' or '.join('%s is null or %s=""' % (c, c) for c in cols.split(','))))[0][0]; self.assertEqual(n, 0, t)
        self.assertEqual({r[0] for r in self.q('select distinct method from wiki_link')} - {'source_openbible_wikipedia', 'source_openbible_wikidata', 'grok_match'}, set())
        self.assertTrue(all(0 < r[0] <= 1 for r in self.q('select confidence from wiki_link')))
    def wl(self, oid):
        r = self.q('select title from wiki_link where object_id=?', (oid,)); return r[0][0] if r else None
    def test_wikipedia_namesakes(self):
        want = {'person:herod-antipas': 'Herod Antipas', 'person:herod': 'Herod the Great', 'person:uriah': 'Uriah the Hittite', 'place:antioch-syria': 'Antioch', 'place:antioch-pisidia': 'Antioch of Pisidia',
                'place:caesarea': 'Caesarea Maritima', 'place:caesarea-philippi': 'Banias', 'person:mary-magdalene': 'Mary Magdalene', 'person:mary-mother-of-jesus': 'Mary, mother of Jesus', 'person:james-brother-of-jesus': 'James, brother of Jesus',
                'person:james-son-of-zebedee': 'James the Great', 'person:joshua-1727': 'Joshua', 'person:jeremiah-853': 'Jeremiah', 'person:judas-iscariot': 'Judas Iscariot', 'place:judah': 'Kingdom of Judah', 'person:john-the-baptist': 'John the Baptist',
                'person:john-the-apostle': 'John the Apostle', 'person:philip-the-evangelist': 'Philip the Evangelist', 'person:philip-the-apostle': 'Philip the Apostle', 'place:jerusalem': 'Jerusalem'}
        for oid, t in want.items(): self.assertEqual(self.wl(oid), t, oid)
        for oid in ('person:simon-the-tanner', 'person:midian', 'person:micah-2049', 'person:jude', 'person:salome', 'person:zechariah-3004', 'person:mary-wife-of-cleophas', 'person:judas-barsabas-x'):
            self.assertIsNone(self.wl(oid), oid + ' must not be linked by name only')
    def test_wikipedia_no_list_or_disambig_titles(self):
        if not os.path.exists(ROOT + '/data-src/wiki/pageprops.json'):
            self.skipTest('Wikipedia pageprops source not present (not shipped)')
        with open(ROOT + '/data-src/wiki/pageprops.json') as f: pp = json.load(f)
        canon = {v['title']: v for v in pp.values() if v}
        for (t,) in self.q('select distinct title from wiki_link'):
            self.assertFalse(t.lower().startswith('list of'), t); r = canon.get(t); self.assertTrue(r and not r['disambig'], t)
    def test_wikipedia_places_and_people_types(self):
        n = self.q("select count(*) from wiki_link w join entity e on e.id=w.object_id where e.type='Person' and w.method='grok_match' and w.confidence<0.6")[0][0]; self.assertEqual(n, 0)
        cov = json.loads(self.q("select v from meta where k='coverage'")[0][0]); self.assertGreater(cov['wikipedia_total'], 1200)
    def test_dictionary_namesakes(self):
        def links(src, title): return {r[0] for r in self.q('select l.object_id from entry e join entry_link l on l.entry_id=e.id where e.source_id=? and e.title=?', (src, title))}
        self.assertNotIn('person:simon-peter', links('easton', 'Simon')); self.assertNotIn('person:judas-iscariot', links('easton', 'Judas'))
        self.assertEqual(links('smith', 'Aaron'), {'person:aaron'}); self.assertIn('place:antioch-syria', links('easton', 'Antioch')); self.assertIn('place:antioch-pisidia', links('easton', 'Antioch'))
        self.assertEqual(links('isbe', 'Antioch, In Syria') | links('isbe', 'Antioch, in Syria'), {'place:antioch-syria'})
        self.assertNotIn('person:ephod', links('torrey', 'Ephod, the')); self.assertFalse({o for o in links('torrey', 'Prayer')} - {'theme:prayer'})
        self.assertNotIn('person:jesus-christ', links('easton', 'Son')); self.assertEqual(links('easton', 'Queen'), set())
        self.assertFalse(any(o.startswith('person:') for t in ('Pharisees, the', 'Egypt') for o in links('torrey', t)))
    def test_dictionary_content(self):
        e = self.R.entry(self.q("select id from entry where source_id='easton' and title='Aaron'")[0][0])
        self.assertIn('Amram', e['html']); self.assertIn('class="bref"', e['html']); self.assertEqual(e['html'].count('<a '), e['html'].count('</a>')); self.assertIn('interpretation', e['label'].lower())
        for h in self.q("select html from entry where source_id='smith' limit 400"):
            x = zlib.decompress(h[0]).decode(); self.assertEqual(x.count('<a '), x.count('</a>')); self.assertNotRegex(x, r'<(script|style|img|iframe)')
    def test_entity_card_and_linkouts(self):
        c = self.R.entity('person:aaron'); self.assertEqual(c['wikipedia']['title'], 'Aaron'); self.assertEqual({e['source_id'] for e in c['entries']} >= {'easton', 'smith', 'isbe', 'hitchcock'}, True)
        urls = [x['url'] for x in c['linkouts']]; self.assertTrue(all(u.startswith('https://') for u in urls)); self.assertTrue(any('biblehub.com/topical/a/aaron.htm' in u for u in urls))
        cp = self.R.entity('place:capernaum'); self.assertTrue(any('openbible.info/geo/ancient/' in x['url'] for x in cp['linkouts'])); self.assertTrue(any('bibleplaces.com' in x['url'] for x in cp['linkouts']))
        self.assertFalse(any('logos.com' in x['url'] or 'bibleatlas.org' in x['url'] for x in cp['linkouts']))
        self.assertIn('error', self.R.entity('nope:none'))
    def test_search_and_verse_index(self):
        r = self.R.search('manna')['results']; self.assertTrue(r and 'manna' in r[0]['snippet'].lower() or r); self.assertTrue({'easton', 'nave'} & {x['source'] for x in r})
        self.assertTrue(self.R.search('Aaron', 'smith')['results'] and all(x['source'] == 'smith' for x in self.R.search('Aaron', 'smith')['results']))
        v = self.R.by_verse('Exod.6.20'); self.assertTrue(v['sources']); self.assertEqual(self.R.search('')['results'], []); self.assertEqual(self.R.search('"; drop table')['results'] is not None, True)
        self.assertEqual(self.R.by_key('easton', 'AARON')['entries'][0]['title'], 'Aaron')
    def test_ai_evidence_attributed(self):
        ev = self.R.evidence_for('Who was Aaron?', ['person:aaron']); self.assertTrue(1 <= len(ev) <= 4)
        for it in ev:
            self.assertEqual(it['kind'], 'fact'); self.assertIn('interpretation', it['why']); self.assertRegex(it['text'], r'\((Easton|Smith|International|Nave|Torrey|Hitchcock|Tyndale|Catholic Encyclopedia|Schaff|American Tract)[^)]*(18|19|20)\d\d')   # BE-9 sources added; self.assertLess(len(it['text']), 900)
        self.assertEqual({i['source_ids'][0] for i in ev} & {'hitchcock'}, set())
        ev2 = self.R.evidence_for('What does the name Aaron mean?', ['person:aaron']); self.assertIn('hitchcock', {i['source_ids'][0] for i in ev2})
        self.assertEqual(self.R.evidence_for('anything', []), [])
        order = [i['source_ids'][0] for i in self.R.evidence_for('Who was Aaron?', ['person:aaron'])]   # BE-8: ISBE, Easton, Smith, Nave, Torrey, Hitchcock
        rank = {s: k for k, s in enumerate(['isbe', 'easton', 'smith', 'tyndale', 'cathen', 'schaffd', 'amtract', 'nave', 'torrey', 'hitchcock'])}   # BE-9: new sources after Smith
        self.assertEqual(order, sorted(order, key=lambda s: rank.get(s, 9)))

if __name__ == '__main__': unittest.main(verbosity=1)
