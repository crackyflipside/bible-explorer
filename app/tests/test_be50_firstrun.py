#!/usr/bin/env python3
"""BE-50: first-run fixes for the public copy.
Voice pack install (checksum, path safety, remove), Hebrew eSpeak fallback, Content Library sample,
data-check classification, and static checks for hidden licensed tabs and the frozen-page fix."""
import hashlib, io, json, os, shutil, sys, tempfile, unittest, zipfile
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
ROOT = APP.parent
sys.path.insert(0, str(APP)); sys.dont_write_bytecode = True


def make_zip(entries):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        for name, data in entries.items():
            z.writestr(name, data)
    return buf.getvalue()


class VoicePackTest(unittest.TestCase):
    def setUp(self):
        import voicepacks
        self.vp = voicepacks
        self.tmp = Path(tempfile.mkdtemp(prefix='be50-vp-'))
        self.pack = self.tmp / 'tts-voices'
        self.man = self.tmp / 'voice-packs.json'

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def manager(self, data):
        self.man.write_text(json.dumps({'packs': [{'id': 'test', 'platform': 'windows-x64', 'sha256': hashlib.sha256(data).hexdigest(), 'url': ''}]}))
        return self.vp.VoicePacks(root=self.tmp, pack_dir=self.pack, manifest_path=self.man)

    def test_install_and_remove(self):
        data = make_zip({'tts-voices/espeak/espeak-ng': 'x', 'tts-voices/voices/readme.txt': 'y'})
        m = self.manager(data)
        r = m.install_bytes(data)
        self.assertTrue(r['ok'])
        self.assertTrue((self.pack / 'espeak' / 'espeak-ng').is_file())
        self.assertTrue((self.pack / 'installed-pack.json').is_file())
        m.remove()
        self.assertFalse(self.pack.exists())

    def test_checksum_mismatch_rejected(self):
        good = make_zip({'tts-voices/a.txt': 'a'})
        bad = make_zip({'tts-voices/a.txt': 'b'})
        m = self.manager(good)
        with self.assertRaises(ValueError) as cm:
            m.install_bytes(bad)
        self.assertIn('Checksum mismatch', str(cm.exception))
        self.assertFalse(self.pack.exists())

    def test_path_traversal_rejected(self):
        data = make_zip({'tts-voices/../../evil.txt': 'x'})
        m = self.manager(data)
        with self.assertRaises(ValueError):
            m.install_bytes(data)
        self.assertFalse((self.tmp.parent / 'evil.txt').exists())

    def test_unexpected_top_folder_rejected(self):
        data = make_zip({'app/server.py': 'x'})
        m = self.manager(data)
        with self.assertRaises(ValueError):
            m.install_bytes(data)

    def test_download_only_https_and_unpublished(self):
        data = make_zip({'tts-voices/a.txt': 'a'})
        m = self.manager(data)
        with self.assertRaises(ValueError):
            m._check_url('http://example.com/pack.zip')
        m._check_url('https://example.com/pack.zip')
        with self.assertRaises(ValueError) as cm:
            m.install('test')
        self.assertIn('not published', str(cm.exception))

    def test_status_shape(self):
        data = make_zip({'tts-voices/a.txt': 'a'})
        st = self.manager(data).status()
        for k in ('installed', 'engines', 'pack', 'download_available'):
            self.assertIn(k, st)
        self.assertFalse(st['download_available'])


class HebrewFallbackTest(unittest.TestCase):
    def test_hebrew_has_espeak_fallback(self):
        import tts
        self.assertEqual(tts.LANGS['he']['espeak'], 'he')
        self.assertEqual(tts.LANGS['la']['espeak'], 'la')
        self.assertEqual(tts.LANGS['grc']['piper'], 'el_GR-rapunzelina-medium')


class LibrarySampleTest(unittest.TestCase):
    def setUp(self):
        if not (ROOT / 'data' / 'bible.sqlite').is_file():
            self.skipTest('open data not built')
        from library import Library
        self.tmp = Path(tempfile.mkdtemp(prefix='be50-lib-'))
        self.L = Library(self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_sample_added_once_anchored_and_removable(self):
        r = self.L.add_sample()
        self.assertTrue(r['added'])
        did = r['document']['id']
        again = self.L.add_sample()
        self.assertFalse(again['added'])
        self.assertEqual(again['document']['id'], did)
        chunks = self.L.chunks(did)['chunks'] if isinstance(self.L.chunks(did), dict) else self.L.chunks(did)
        self.assertEqual(len(chunks), 5)
        anchored = [c for c in chunks if c['anchor_status'] == 'anchored']
        self.assertEqual(len(anchored), 4)
        self.assertEqual(anchored[0]['start_osis'], 'Gen.35.16')
        self.assertIn('sample', self.L.document(did)['tags'])
        self.L.delete_document(did, confirm=True)
        self.assertIsNone(self.L.sample_document())


class FindingsTest(unittest.TestCase):
    def test_reviewed_differences_are_expected(self):
        import findings
        for cid in ('W4r', 'O14r', 'R1', 'O18'):
            self.assertIn(cid, findings.EXPECTED)

    def test_audit_counts_only_unresolved_lemmas(self):
        if not (ROOT / 'data' / 'bible.sqlite').is_file():
            self.skipTest('open data not built')
        import consistency
        d = consistency.run_audit(str(ROOT))
        by = {r['id']: r for r in d['checks']}
        self.assertIn('W4r', by)
        self.assertLessEqual(by['W4']['count'], 3)
        self.assertLessEqual(by['O14']['count'], 17)
        self.assertEqual(by.get('PO2', {'count': 0})['count'], 0)


class StaticTest(unittest.TestCase):
    def test_licensed_tabs_hidden_without_loop(self):
        s = (APP / 'static' / 'licensed-empty.js').read_text(encoding='utf-8')
        self.assertIn('b.hidden = true', s.replace('setHidden(b, true)', 'b.hidden = true'))
        self.assertIn('el.hidden !== v', s)
        self.assertNotIn("b.hidden = false; b.classList.add('licensed-empty-tab')", s)

    def test_reference_tabs_hide_missing_sources(self):
        s = (APP / 'static' / 'ref.js').read_text(encoding='utf-8')
        self.assertIn('shownTabs', s)
        self.assertIn('studyHas', s)

    def test_voice_offer_and_library_welcome(self):
        self.assertIn('tts-pack', (APP / 'static' / 'tts.js').read_text(encoding='utf-8'))
        self.assertIn('lib-welcome', (APP / 'static' / 'library.js').read_text(encoding='utf-8'))
        man = json.loads((ROOT / 'voice-packs.json').read_text(encoding='utf-8'))
        p = man['packs'][0]
        self.assertEqual(len(p['sha256']), 64)
        self.assertTrue(p['url'] == '' or p['url'].startswith('https://'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
