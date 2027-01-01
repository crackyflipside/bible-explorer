"""BE-16: model dropdown catalogue, validation and per-model request options (no Ollama needed: /api/tags and /api/chat are faked)."""
import json, os, sys, unittest
from pathlib import Path
APP = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(APP))
os.environ.pop('BIBLE_AI_MODEL', None); os.environ.pop('BIBLE_PLANNER_MODEL', None)
import ai as AIMOD
CFG = json.load(open(APP / 'config.json'))
def tag(name, caps, fam='qwen35', ps='9.0B', ctx=262144):
    return {'name': name, 'size': 1, 'capabilities': caps, 'details': {'family': fam, 'families': [fam], 'parameter_size': ps, 'context_length': ctx}}
PC = [tag('qwen3.5:9b', ['completion', 'vision', 'tools', 'thinking']), tag('qwen3.5:4b', ['completion', 'vision', 'tools', 'thinking'], ps='4.7B'),
      tag('nomic-embed-text:v1.5', ['embedding'], fam='nomic-bert', ps='137M', ctx=2048), tag('llama3:8b', ['completion'], fam='llama', ps='8.0B', ctx=8192)]
class FakeAI(AIMOD.AI):
    def __init__(self, tags):
        self.c = dict(CFG['ai']); self.tags = tags; self.sent = []
    def url(self): return 'http://127.0.0.1:11434'
    def _get(self, path, timeout=3):
        if self.tags is None: raise OSError('down')
        return {'models': self.tags}
class T(unittest.TestCase):
    def test_pc_labels(self):
        p = FakeAI(PC).models_payload()
        self.assertEqual([m['label'] for m in p['surfaces']['ask']], ['llama3:8b (8.0B)', 'qwen3.5:4b (faster)', 'qwen3.5:9b (default, best)'])
        self.assertEqual([m['label'] for m in p['surfaces']['help']], ['llama3:8b (8.0B)', 'qwen3.5:4b (default, faster)', 'qwen3.5:9b (best)'])
        self.assertEqual(p['defaults'], {'ask': 'qwen3.5:9b', 'entity': 'qwen3.5:9b', 'help': 'qwen3.5:4b'})
        self.assertNotIn('nomic-embed-text:v1.5', p['installed_chat_models'])
    def test_unreachable_only_default(self):
        p = FakeAI(None).models_payload()
        self.assertFalse(p['reachable']); self.assertEqual(p['surfaces']['ask'], [{'name': 'qwen3.5:9b', 'label': 'qwen3.5:9b (default)'}])
        self.assertEqual(FakeAI(None).choose_model('qwen3.5:4b', 'qwen3.5:9b')[0], 'qwen3.5:9b')
    def test_choice(self):
        a = FakeAI(PC)
        self.assertEqual(a.choose_model('qwen3.5:4b', 'qwen3.5:9b'), ('qwen3.5:4b', None))
        self.assertEqual(a.choose_model(None, 'qwen3.5:9b'), ('qwen3.5:9b', None))
        for bad in ['nomic-embed-text:v1.5', 'qwen3.5:70b', '../../x', 'qwen3.5:4b; drop', 5, ['qwen3.5:4b'], 'x' * 200]:
            m, note = a.choose_model(bad, 'qwen3.5:9b'); self.assertEqual(m, 'qwen3.5:9b', bad); self.assertTrue(note, bad)
    def test_old_ollama_without_capabilities(self):
        t = [{'name': 'nomic-embed-text:latest', 'details': {'family': 'nomic-bert'}}, {'name': 'qwen3.5:9b', 'details': {'family': 'qwen35'}}]
        self.assertEqual(FakeAI(t).models_payload()['installed_chat_models'], ['qwen3.5:9b'])
    def body(self, a, model, think, num_ctx):
        import urllib.request
        cap = {}
        class R:
            def __enter__(s): return iter([json.dumps({'message': {'content': 'ok'}, 'done': True, 'model': model}).encode()])
            def __exit__(s, *x): pass
        real = urllib.request.urlopen
        urllib.request.urlopen = lambda req, timeout=0: (cap.update(json.loads(req.data)), R())[1]
        try: a.chat([{'role': 'user', 'content': 'hi'}], lambda e: None, None, 10, model, think=think, num_ctx=num_ctx)
        finally: urllib.request.urlopen = real
        return cap
    def test_request_options(self):
        a = FakeAI(PC)
        b = self.body(a, 'llama3:8b', False, 16384); self.assertNotIn('think', b); self.assertEqual(b['options']['num_ctx'], 8192); self.assertEqual(b['model'], 'llama3:8b')
        b = self.body(a, 'qwen3.5:4b', False, 16384); self.assertIs(b['think'], False); self.assertEqual(b['options']['num_ctx'], 16384)
        b = self.body(a, 'qwen3.5:4b', True, 16384); self.assertIs(b['think'], True)
if __name__ == '__main__': unittest.main(verbosity=1)
