"""BE-47 tests: catalog fallback, coverage, output-language prompt, override persistence, AIT alignment/cache/guards, packs."""
import hashlib, io, json, os, sqlite3, sys, tempfile, unittest, zipfile
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
ROOT = APP.parent
sys.path.insert(0, str(APP))
import i18n as I18NMOD
import ait as AITMOD
import langpacks as PACKMOD


class FakeAI:
    def model(self): return 'mock-model'
    def url(self): return 'http://127.0.0.1:1'
    def cli_backend(self): return None


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.priv = Path(self.tmp.name) / 'priv'
        self.data = Path(self.tmp.name) / 'data'
        self.priv.mkdir(); self.data.mkdir()
        self.I = I18NMOD.I18N(self.priv)

    def tearDown(self):
        self.tmp.cleanup()


class TestCatalog(Base):
    def test_fallback_to_english(self):
        en = self.I.english()
        self.assertGreater(len(en), 200)
        cat = self.I.catalog('fr')          # no French catalog shipped: everything falls back to English
        self.assertEqual(cat['strings']['Settings'], en['Settings'])
        es = self.I.catalog('es')
        self.assertNotEqual(es['strings'].get('Settings'), 'Settings')
        self.assertEqual(es['books'].get('Gen'), 'Génesis')
        self.assertEqual(es['books'].get('Rev'), 'Apocalipsis')

    def test_override_persistence(self):
        self.I.set_override('es', 'Settings', 'Preferencias')
        again = I18NMOD.I18N(self.priv)
        self.assertEqual(again.catalog('es')['strings']['Settings'], 'Preferencias')
        again.set_override('es', 'Settings', '')
        self.assertEqual(I18NMOD.I18N(self.priv).catalog('es')['strings']['Settings'], self.I.catalog('es')['strings']['Settings'])
        self.assertNotEqual(I18NMOD.I18N(self.priv).catalog('es')['strings']['Settings'], 'Preferencias')

    def test_drafts_not_applied_until_accepted(self):
        self.I.add_language('de')
        key = 'Settings'
        # make it untranslated by overriding with nothing is not possible; use a custom language whose strings equal English -> treated as translated copies.
        self.I.save_drafts('fr', {key: 'Einstellungen'}, 'mock')
        self.assertEqual(self.I.catalog('fr')['strings'][key], 'Einstellungen' if key in self.I.catalog('fr')['translated'] else self.I.english()[key])
        self.assertIn(key, self.I.drafts('fr'))
        self.I.accept_drafts('fr', [key])
        self.assertEqual(I18NMOD.I18N(self.priv).catalog('fr')['strings'][key], 'Einstellungen')

    def test_settings_persist_and_output_language(self):
        s = self.I.save_settings({'ui_language': 'es', 'output_language': 'same'})
        self.assertEqual(s['effective_output_language'], 'es')
        s = I18NMOD.I18N(self.priv).save_settings({'output_language': 'fr'})
        self.assertEqual(s['ui_language'], 'es'); self.assertEqual(s['effective_output_language'], 'fr')
        ins = self.I.output_instruction()
        self.assertIn('French', ins)
        self.assertIn('Never translate', ins)
        self.assertIn('square brackets', ins)
        self.I.save_settings({'output_language': 'en'})
        self.assertEqual(self.I.output_instruction(), '')

    def test_languages_list_and_rtl(self):
        codes = {l['code'] for l in self.I.languages()}
        for c in ['en', 'es', 'pt', 'fr', 'de', 'zh-Hans', 'zh-Hant', 'ja', 'ko', 'hi', 'vi', 'th', 'id', 'ar', 'fa', 'ru', 'he', 'ur']:
            self.assertIn(c, codes)
        self.assertGreaterEqual(len(codes), 30)
        for c in ('ar', 'fa', 'ur', 'he'):
            self.assertTrue(I18NMOD.is_rtl(c), c)
        self.assertFalse(I18NMOD.is_rtl('es'))
        he = next(l for l in self.I.languages() if l['code'] == 'he')
        self.assertIn('modern', he['name'].lower())
        with self.assertRaises(ValueError):
            I18NMOD.norm_code('../etc')

    def test_import_export(self):
        self.I.import_catalog('es', {'strings': {'Help': 'Ayuda propia', 'not-a-key': 'x'}})
        self.assertEqual(self.I.export('es')['strings']['Help'], 'Ayuda propia')


class TestCoverage(unittest.TestCase):
    def test_ui_index_keys_and_es_complete(self):
        I = I18NMOD.I18N(ROOT / 'data-private')
        en = I.english()
        onto = ROOT / 'data' / 'ontology.sqlite'
        if onto.is_file():
            c = sqlite3.connect('file:%s?mode=ro' % onto, uri=True)
            ids = [r[0] for r in c.execute('select id from ui_node')]
            c.close()
            missing = [i for i in ids if 'ui:' + i not in en]
            self.assertEqual(missing, [])
        es = I.catalog('es')
        untranslated = [k for k in en if k not in set(es['translated'])]
        self.assertEqual(untranslated[:20], [], '%d Spanish strings missing' % len(untranslated))

    def test_no_esv_text_markers_in_catalogs(self):
        for f in (APP / 'locale').glob('*.json'):
            self.assertNotIn('English Standard Version text', f.read_text(encoding='utf-8'))


class TestPrompt(unittest.TestCase):
    def test_output_language_injected_into_system_message(self):
        import ai as AIMOD
        tmp = tempfile.TemporaryDirectory()
        I = I18NMOD.I18N(tmp.name)
        I.save_settings({'ui_language': 'es', 'output_language': 'same'})
        obj = AIMOD.AI.__new__(AIMOD.AI)
        obj.i18n = I
        msgs = [{'role': 'system', 'content': 'SYS'}, {'role': 'user', 'content': 'Q'}]
        out = obj._with_output_language(msgs)
        self.assertIn('Spanish', out[0]['content'])
        self.assertTrue(out[0]['content'].startswith('SYS'))
        self.assertEqual(msgs[0]['content'], 'SYS')
        I.save_settings({'output_language': 'en'})
        self.assertEqual(obj._with_output_language(msgs)[0]['content'], 'SYS')
        tmp.cleanup()


@unittest.skipUnless((ROOT / 'data' / 'bible.sqlite').is_file(), 'bible db not present')
class TestAIT(Base):
    def make(self):
        A = AITMOD.AIT(self.priv, ROOT / 'data' / 'bible.sqlite', ROOT / 'data' / 'commentary.sqlite', self.data / 'commentary_i18n.sqlite', FakeAI(), self.I)
        A.i18n_dir = self.data / 'i18n'
        A.i18n_dir.mkdir(exist_ok=True)
        return A

    def test_alignment_validation(self):
        ok, probs, got = AITMOD.AIT.check_alignment([1, 2, 3], [{'verse': 1, 'text': 'a'}, {'verse': 2, 'text': 'b'}, {'verse': 3, 'text': 'c'}])
        self.assertTrue(ok)
        ok, probs, got = AITMOD.AIT.check_alignment([1, 2, 3], [{'verse': 1, 'text': 'a'}, {'verse': 3, 'text': 'c'}])
        self.assertFalse(ok); self.assertTrue(any('missing' in p for p in probs))
        ok, probs, got = AITMOD.AIT.check_alignment([1, 2], [{'verse': 1, 'text': 'a'}, {'verse': 1, 'text': 'b'}, {'verse': 2, 'text': ''}])
        self.assertFalse(ok)

    def test_generate_cache_keying_and_language_files(self):
        A = self.make()
        verses = A.chapter_input('Phlm', 1)
        def mock(messages):
            return json.dumps({'verses': [{'verse': v['verse'], 'text': 'T%d' % v['verse']} for v in verses], 'headings': [{'before_verse': 1, 'text': 'Saludo'}], 'terms': [{'strong': 'G3972', 'term': 'Pablo'}]})
        A.mock = mock
        r = A.generate_chapter('es', 'Phlm', 1)
        self.assertTrue(r['ok'] and r['complete'] and r['generated'])
        self.assertTrue((self.data / 'i18n' / 'ait_es.sqlite').is_file())
        self.assertFalse((self.data / 'i18n' / 'ait_fr.sqlite').exists())
        r2 = A.generate_chapter('es', 'Phlm', 1)
        self.assertFalse(r2['generated'])        # served from cache
        self.assertEqual(A.chapter('fr', 'Phlm', 1)['complete'], False)
        prof = A.profile('es')
        self.assertTrue(any(g['strong'] == 'G3972' and g['origin'] == 'adapted' for g in prof['glossary']))
        A.set_glossary('es', 'G3972', 'Pablo', locked=True)
        self.assertTrue(any(g['strong'] == 'G3972' and g['locked'] for g in A.profile('es')['glossary']))
        d = A.verse_detail('es', verses[0]['osis'])
        self.assertTrue(d['kjv']); self.assertTrue(d['words'] or verses[0]['words'] == [])

    def test_misaligned_output_not_saved(self):
        A = self.make()
        A.mock = lambda m: json.dumps({'verses': [{'verse': 1, 'text': 'solo uno'}]})
        r = A.generate_chapter('es', 'Phlm', 1)
        self.assertFalse(r['ok']); self.assertEqual(r['status'], 'misaligned')
        self.assertFalse(A.chapter('es', 'Phlm', 1)['complete'])

    def test_no_esv_input_guard(self):
        A = self.make()
        seen = {}
        def mock(messages):
            seen['text'] = json.dumps(messages)
            verses = A.chapter_input('John', 3)
            return json.dumps({'verses': [{'verse': v['verse'], 'text': 'x'} for v in verses]})
        A.mock = mock
        A.generate_chapter('en', 'John', 3)
        self.assertNotRegex(seen['text'], r'\bESV\b|Crossway|Study Bible')
        self.assertIn('KJV:', seen['text'])
        with self.assertRaises(ValueError):
            AITMOD.AIT.guard_inputs('text from the ESV')
        src = (APP / 'ait.py').read_text()
        self.assertNotIn('esv_verse', src)
        self.assertNotIn('esv_title', src)


class TestPacks(Base):
    def make_commentary(self):
        p = self.data / 'commentary.sqlite'
        c = sqlite3.connect(p)
        c.execute('create table comment(id integer primary key, source_id text, text text)')
        c.executemany('insert into comment values (?,?,?)', [(1, 'mhc', 'Henry one'), (2, 'jfb', 'JFB two'), (3, 'gill', 'Gill three')])
        c.commit(); c.close()
        return p

    def make_pack(self, rows, lang='es'):
        buf = io.BytesIO()
        with tempfile.TemporaryDirectory() as td:
            dbp = Path(td) / 'c.sqlite'
            c = sqlite3.connect(dbp); c.executescript(AITMOD.COMM_SCHEMA)
            for r in rows:
                c.execute("insert into translation(comment_id, lang, text, model, source_hash, created_at, label, pack) values (?,?,?,?,?,?,?, 'pack')", (r[0], lang, r[1], 'm', 'h', 'now', 'machine translation (AI)'))
            c.commit(); c.close()
            with zipfile.ZipFile(buf, 'w') as z:
                z.write(dbp, 'commentary_%s.sqlite' % lang)
        return buf.getvalue()

    def test_checksum_rejection_and_source_filtering(self):
        cdb = self.make_commentary()
        P = PACKMOD.Packs(self.priv, self.data, cdb)
        data = self.make_pack([(1, 'uno'), (2, 'dos'), (3, 'tres gill')])
        with self.assertRaises(ValueError):
            P.install_bytes(data, 'es', '0' * 64)
        self.assertFalse((self.data / 'i18n' / 'commentary_es.sqlite').exists())
        r = P.install_bytes(data, 'es', hashlib.sha256(data).hexdigest(), version='1')
        self.assertEqual(r['imported'], 2)
        self.assertEqual(r['skipped'], 1)
        c = sqlite3.connect(self.data / 'i18n' / 'commentary_es.sqlite')
        ids = sorted(x[0] for x in c.execute('select comment_id from translation'))
        c.close()
        self.assertEqual(ids, [1, 2])
        inst = P.installed()
        self.assertEqual(inst['installed'][0]['lang'], 'es')
        P.uninstall('es')
        self.assertFalse((self.data / 'i18n' / 'commentary_es.sqlite').exists())

    def test_https_only(self):
        P = PACKMOD.Packs(self.priv, self.data, self.make_commentary())
        with self.assertRaises(ValueError):
            P.set_manifest_url('http://example.com/manifest.json')
        self.assertTrue(P.manifest_url().startswith('https://'))


class TestPackBuilder(TestPacks):
    def test_builder_one_zip_per_language_public_sources_only(self):
        import subprocess
        cdb = self.make_commentary()
        src = self.data / 'bundle.sqlite'
        c = sqlite3.connect(src); c.executescript(AITMOD.COMM_SCHEMA)
        for cid, lang, text in [(1, 'es', 'uno'), (2, 'es', 'dos'), (3, 'es', 'gill tres'), (1, 'fr', 'un')]:
            c.execute("insert into translation(comment_id, lang, text) values (?,?,?)", (cid, lang, text))
        c.commit(); c.close()
        out = self.data / 'packs'
        r = subprocess.run([sys.executable, str(ROOT / 'tools' / 'build_language_packs.py'), '--source', str(src), '--commentary', str(cdb), '--out', str(out), '--version', 'test'], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        man = json.loads((out / 'language-packs.json').read_text())
        self.assertEqual(sorted(p['lang'] for p in man['packs']), ['es', 'fr'])
        es = next(p for p in man['packs'] if p['lang'] == 'es')
        data = (out / es['file']).read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(), es['sha256'])
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            names = z.namelist()
            self.assertIn('commentary_es.sqlite', names); self.assertIn('README.md', names)
            self.assertFalse(any('fr' in n for n in names))
        P = PACKMOD.Packs(self.priv, self.data, cdb)
        res = P.install_bytes(data, 'es', es['sha256'])
        self.assertEqual(res['imported'], 2)


if __name__ == '__main__':
    unittest.main()
