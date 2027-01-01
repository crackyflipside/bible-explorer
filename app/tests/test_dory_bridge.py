"""Tests for Bible Explorer Dory bridge integration and Ollama fallback (box-only, fake HTTP servers)."""
import http.server, json, os, socketserver, sys, threading, unittest
from pathlib import Path

# Load prepared ai.py first, with remaining modules from ./app
PREP_APP = Path(__file__).resolve().parent.parent
ORIG_APP = Path('./app')
sys.path.insert(0, str(ORIG_APP))
sys.path.insert(0, str(PREP_APP))

import ai as AIMOD

CFG = json.load(open(ORIG_APP / 'config.json'))

def make_fake_server(tags, version='0.31.2'):
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == '/api/version':
                body = json.dumps({'version': version}).encode()
            elif self.path == '/api/tags':
                body = json.dumps({'models': tags}).encode()
            elif self.path == '/api/ps':
                body = json.dumps({'models': []}).encode()
            else:
                self.send_response(404); self.end_headers(); return
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        def log_message(self, *args): pass
    srv = socketserver.TCPServer(('127.0.0.1', 0), H)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, f'http://127.0.0.1:{srv.server_address[1]}'

def tag(name, caps, fam='qwen35', ps='9.0B', ctx=262144):
    return {'name': name, 'size': 1, 'capabilities': caps, 'details': {'family': fam, 'families': [fam], 'parameter_size': ps, 'context_length': ctx}}

OLLAMA_TAGS = [
    tag('qwen3.5:9b', ['completion', 'vision', 'tools', 'thinking']),
    tag('qwen3.5:4b', ['completion', 'vision', 'tools', 'thinking'], ps='4.7B'),
    tag('nomic-embed-text:v1.5', ['embedding'], fam='nomic-bert', ps='137M', ctx=2048),
]
BRIDGE_TAGS = OLLAMA_TAGS + [
    tag('dory2.0:4b', ['completion', 'thinking'], fam='dory2', ps='4B', ctx=8192),
]

class TestBibleExplorerDory(unittest.TestCase):
    def setUp(self):
        self._env = {k: os.environ.get(k) for k in ('BIBLE_OLLAMA_HOST', 'BIBLE_OLLAMA_FALLBACK_HOST', 'BIBLE_AI_MODEL', 'BIBLE_PLANNER_MODEL')}
        for k in self._env: os.environ.pop(k, None)
    def tearDown(self):
        for k, v in self._env.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v

    def _make_ai(self, primary, fallback):
        a = object.__new__(AIMOD.AI)
        a.c = dict(CFG['ai'])
        a.c['ollama_url'] = primary
        a.c['ollama_fallback_url'] = fallback
        a.sem = None
        return a

    def test_bridge_up_lists_dory_and_keeps_defaults(self):
        b_srv, b_url = make_fake_server(BRIDGE_TAGS)
        o_srv, o_url = make_fake_server(OLLAMA_TAGS)
        try:
            a = self._make_ai(b_url, o_url)
            self.assertEqual(a.url(), b_url)
            self.assertEqual(a.embed_url(), o_url)
            p = a.models_payload()
            self.assertTrue(p['reachable'])
            self.assertIn('dory2.0:4b', p['installed_chat_models'])
            self.assertIn('qwen3.5:9b', p['installed_chat_models'])
            self.assertIn('qwen3.5:4b', p['installed_chat_models'])
            self.assertNotIn('nomic-embed-text:v1.5', p['installed_chat_models'])
            self.assertEqual(p['defaults'], {'ask': 'qwen3.5:9b', 'entity': 'qwen3.5:9b', 'help': 'qwen3.5:4b'})
            self.assertEqual(a.choose_model('dory2.0:4b', 'qwen3.5:9b'), ('dory2.0:4b', None))
            self.assertEqual(a.model_info('dory2.0:4b').get('context_length'), 8192)
        finally:
            b_srv.shutdown(); b_srv.server_close()
            o_srv.shutdown(); o_srv.server_close()

    def test_bridge_down_falls_back_to_ollama(self):
        o_srv, o_url = make_fake_server(OLLAMA_TAGS)
        try:
            # Closed local port simulating bridge down
            dead_bridge = 'http://127.0.0.1:1'
            a = self._make_ai(dead_bridge, o_url)
            self.assertEqual(a.url(), o_url)
            self.assertEqual(a.embed_url(), o_url)
            st = a.status()
            self.assertTrue(st['reachable'])
            self.assertTrue(st['bridge_fallback'])
            self.assertIn('qwen3.5:9b', st['installed'])
            self.assertNotIn('dory2.0:4b', st['installed'])
            # Requesting dory when bridge is down safely falls back to default
            m, note = a.choose_model('dory2.0:4b', 'qwen3.5:9b')
            self.assertEqual(m, 'qwen3.5:9b')
            self.assertIsNotNone(note)
        finally:
            o_srv.shutdown(); o_srv.server_close()

if __name__ == '__main__':
    unittest.main()
