#!/usr/bin/env python3
"""GitHub copy: the app runs with the private layer empty, and makes no ESV network call without a key.
Run: python3 app/tests/test_empty_private.py"""
import json, os, shutil, socket, sqlite3, subprocess, sys, tempfile, time, unittest, urllib.request
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
ROOT = APP.parent
sys.path.insert(0, str(APP)); sys.dont_write_bytecode = True


class EmptyPrivateLayer(unittest.TestCase):
    def test_shipped_private_schemas_have_no_rows(self):
        for name in ('esv.sqlite', 'ontology-esv.sqlite', 'conversations.sqlite', 'findings.sqlite', 'esv-cache.sqlite'):
            p = ROOT / 'data-private' / name
            if not p.is_file():
                self.skipTest(name + ' not present')
            c = sqlite3.connect('file:%s?mode=ro' % p.as_posix(), uri=True)
            for (t,) in c.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%' and name not like '%\\_fts\\_%' escape '\\'"):
                n = c.execute('select count(*) from "%s"' % t).fetchone()[0]
                self.assertEqual(n, 0, '%s.%s has rows' % (name, t))
            c.close()
        for name in ('esv.sql', 'ontology-esv.sql', 'conversations.sql', 'findings.sql', 'esv-cache.sql'):
            self.assertTrue((ROOT / 'schema' / name).is_file(), name)

    def test_no_esv_network_without_key(self):
        old = os.environ.pop('ESV_API_KEY', None)
        real = socket.create_connection
        calls = []
        def guard(addr, *a, **k):
            calls.append(addr)
            raise OSError('network blocked in test')
        socket.create_connection = guard
        try:
            import esv
            client = None
            for name in ('ESV', 'EsvClient', 'Client'):
                if hasattr(esv, name):
                    client = getattr(esv, name); break
            enabled = None
            if hasattr(esv, 'enabled'):
                enabled = esv.enabled()
            elif client is not None:
                try:
                    enabled = client().enabled()
                except TypeError:
                    enabled = None
            self.assertFalse(enabled, 'ESV client enabled without a key')
            self.assertEqual(calls, [])
        finally:
            socket.create_connection = real
            if old is not None:
                os.environ['ESV_API_KEY'] = old

    @unittest.skipUnless((ROOT / 'data' / 'bible.sqlite').is_file(), 'open data not built')
    def test_server_starts_and_serves_kjv_with_empty_private_layer(self):
        priv = Path(tempfile.mkdtemp(prefix='be-empty-priv-'))
        for name in ('esv.sqlite', 'ontology-esv.sqlite', 'conversations.sqlite', 'findings.sqlite', 'esv-cache.sqlite'):
            src = ROOT / 'data-private' / name
            if src.is_file():
                shutil.copy(src, priv / name)
        port = 8798
        env = dict(os.environ, BIBLE_PORT=str(port), BIBLE_PRIVATE_DIR=str(priv), BIBLE_CONSISTENCY='0')
        env.pop('ESV_API_KEY', None)
        proc = subprocess.Popen([sys.executable, str(APP / 'server.py')], cwd=str(ROOT), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            meta = None
            for _ in range(60):
                try:
                    meta = json.load(urllib.request.urlopen('http://127.0.0.1:%d/api/meta' % port, timeout=2)); break
                except Exception:
                    time.sleep(0.5)
            self.assertIsNotNone(meta, 'server did not start')
            self.assertFalse(meta.get('esv_local'))
            for path in ('/', '/api/passage?ref=John%203&tr=KJV', '/api/library/summary', '/api/library/documents', '/api/relations/types'):
                with urllib.request.urlopen('http://127.0.0.1:%d%s' % (port, path), timeout=10) as r:
                    self.assertEqual(r.status, 200, path)
                    body = r.read()
                if 'passage' in path:
                    self.assertIn(b'KJV', body)
            html = urllib.request.urlopen('http://127.0.0.1:%d/' % port, timeout=10).read().decode('utf-8')
            self.assertIn('library.js', html)
            self.assertIn('licensed-empty.js', html)
        finally:
            proc.terminate()
            try: proc.wait(10)
            except Exception: proc.kill()
            shutil.rmtree(priv, ignore_errors=True)


class ReaderMarkerToggle(unittest.TestCase):
    def test_marker_toggle_exists_and_defaults_off(self):
        js = (APP / 'static' / 'library.js').read_text(encoding='utf-8')
        self.assertIn("lib-marker-toggle", js)
        self.assertIn("My material: off", js)
        self.assertRegex(js, r"markersOn\s*[:=]\s*(false|localStorage)")
        css = (APP / 'static' / 'library.css').read_text(encoding='utf-8')
        self.assertIn('.lib-marker', css)


if __name__ == '__main__':
    unittest.main(verbosity=2)
