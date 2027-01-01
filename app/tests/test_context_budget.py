"""BE-40: Dory 400 fix. Model-aware evidence budget, pre-send trim, clear HTTP errors, bare book name as Ask context.
Box-only: builds the real Ask prompt against the local data with the model call stubbed (no Ollama / Dory needed).
Dory token counts use Dory's own tokenizer + chat template when they are available (BE40_DORY_TOKENIZER dir, default tmp/be40,
and a Python that has the 'tokenizers' + 'jinja2' packages, BE40_TOKENIZER_PY)."""
import io, json, os, subprocess, sys, unittest, urllib.error
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
ROOT = APP.parent
sys.path.insert(0, str(APP)); sys.dont_write_bytecode = True
os.chdir(APP)
import ai as AIMOD, store as STOREMOD, geo as GEOMOD, ref as REFMOD, interp as INTERPMOD

Q = 'Describe the book of Hosea, and connections to the Gospels'
CTX = {'dory2.0:4b': 8192, 'qwen3.5:9b': 262144}
TOK_DIR = Path(os.environ.get('BE40_DORY_TOKENIZER', 'tmp/be40'))
TOK_PY = os.environ.get('BE40_TOKENIZER_PY', str(ROOT / 'build-notes-be40' / 'venv-tok' / 'bin' / 'python'))

def make_ai():
    cfg = json.load(open(APP / 'config.json'))
    for k in ('data_db', 'private_dir'): cfg[k] = str((APP / cfg[k]).resolve())
    S = STOREMOD.Store(cfg['data_db'], str(ROOT / 'data-private/esv.sqlite'), str(ROOT / 'data/ontology.sqlite'), str(ROOT / 'data-private/ontology-esv.sqlite'))
    AI = AIMOD.AI(S, cfg)
    try: AI.geo = GEOMOD.Geo(ROOT / 'data/geo.sqlite', str(APP / 'geo_config.json'), cfg['private_dir'], S, str(ROOT / 'data-private/ontology-esv.sqlite'))
    except Exception: pass
    try: AI.ref = REFMOD.Ref(ROOT / 'data/reference.sqlite', cfg['private_dir'], str(APP / 'ref_config.json'), str(ROOT / 'data/geo.sqlite'))
    except Exception: pass
    try: AI.interp = INTERPMOD.Interp(S)
    except Exception: pass
    return AI

def build(AI, model, ctx, deep=False, fail=None):
    AI.choose_model = lambda req, default: (model, None)
    AI.model_info = lambda name: {'name': name, 'context_length': CTX.get(name), 'capabilities': ['completion', 'thinking']}
    capt = {}
    def fake(messages, emit, cancel, max_tokens, model, think=False, **kw):
        capt['messages'] = messages; capt['max_tokens'] = max_tokens
        if fail: raise fail
        return 'stub [Hosea 1:1]', {}
    AI.chat_tracked = fake
    evs = []
    err = None
    try: AI.ask({'question': Q, 'mode': None, 'deep': deep, 'model': model, 'context': ctx}, lambda e: evs.append(e))
    except ValueError as ex: err = str(ex)
    pack = next((e for e in evs if e.get('t') == 'pack'), {})
    return capt, pack, err

def dory_tokens(messages):
    if not (TOK_DIR / 'tokenizer.json').exists() or not Path(TOK_PY).exists(): return None
    code = r'''
import json, sys
from tokenizers import Tokenizer
from jinja2 import Environment
d = sys.argv[1]; m = json.load(sys.stdin)
T = Tokenizer.from_file(d + '/tokenizer.json').compile()
tpl = Environment().from_string(open(d + '/chat_template.jinja').read())
s = tpl.render(messages=m, add_generation_prompt=True, enable_thinking=False, tools=None, bos_token='', eos_token='<|im_end|>')
print(len(T.encode(s)))
'''
    r = subprocess.run([TOK_PY, '-c', code, str(TOK_DIR)], input=json.dumps(messages), capture_output=True, text=True, timeout=120)
    return int(r.stdout.strip()) if r.returncode == 0 else None

def http_error(code, body):
    return urllib.error.HTTPError('http://127.0.0.1/api/chat', code, 'err', {}, io.BytesIO(body.encode()))

BOOK = {'ref': 'Hosea', 'verses': [], 'translation': '', 'enabled': True}
NONE = {'enabled': False}

class TestContextBudget(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.AI = make_ai()

    def test_budget_by_model(self):
        AI = self.AI
        AI.model_info = lambda name: {'context_length': CTX.get(name)}
        self.assertEqual(AI.evidence_budget('qwen3.5:9b', 'harmony', False), 7000)
        self.assertEqual(AI.evidence_budget('qwen3.5:9b', 'harmony', True), 7000)
        self.assertLess(AI.evidence_budget('dory2.0:4b', 'harmony', False), 7000)
        self.assertLess(AI.evidence_budget('dory2.0:4b', 'harmony', True), AI.evidence_budget('dory2.0:4b', 'harmony', False))
        AI.model_info = lambda name: {}
        self.assertEqual(AI.context_window('unknown:1b'), int(AI.c.get('num_ctx', 16384)))   # unknown -> config num_ctx

    def test_dory_hosea_prompt_fits(self):
        for ctx in (BOOK, NONE, {'ref': 'Hosea 9', 'verses': [], 'translation': '', 'enabled': True}):
            for deep in (False, True):
                capt, pack, err = build(self.AI, 'dory2.0:4b', ctx, deep)
                self.assertIsNone(err)
                self.assertEqual(pack['context_fit']['evidence_budget'] < 7000, True)
                n = dory_tokens(capt['messages'])
                if n is None:   # no Dory tokenizer here: fall back to the app estimate with the same ceiling
                    n = sum(AIMOD.toks(m['content']) for m in capt['messages'])
                limit = 8192 - capt['max_tokens'] - 250
                self.assertLessEqual(n, limit, (ctx, deep, n, capt['max_tokens']))
                if not deep: self.assertLessEqual(n, 6400, (ctx, n))

    def test_qwen_keeps_full_budget(self):
        capt, pack, err = build(self.AI, 'qwen3.5:9b', NONE)
        self.assertIsNone(err)
        self.assertEqual(pack['context_fit']['evidence_budget'], 7000)
        self.assertEqual(pack['context_fit']['dropped'], 0)
        self.assertGreater(pack['tokens'], 6000)

    def test_bare_book_context(self):
        capt, pack, err = build(self.AI, 'qwen3.5:9b', BOOK)
        self.assertEqual((pack.get('context') or {}).get('label'), 'Context: Hosea')
        self.assertIn('(The reader has Hosea open.)', capt['messages'][1]['content'])
        self.assertEqual(self.AI.book_context('1 John')[1], '1 John')
        self.assertEqual(self.AI.book_context('Hosea 9'), ([], None))

    def test_http_errors(self):
        inner = json.dumps({'error': {'code': 400, 'message': 'request (8204 tokens) exceeds the available context size (8192 tokens), try increasing it',
                                      'type': 'exceed_context_size_error', 'n_prompt_tokens': 8204, 'n_ctx': 8192}})
        bridged = json.dumps({'error': inner})            # ollama_bridge.py: llama-server body as a string inside "error"
        _, _, err = build(self.AI, 'dory2.0:4b', NONE, fail=http_error(400, bridged))
        self.assertIn('context window', err); self.assertIn('8204 tokens', err); self.assertNotIn('ollama pull', err)
        _, _, err = build(self.AI, 'dory2.0:4b', NONE, fail=http_error(400, inner))
        self.assertIn('context window', err); self.assertNotIn('ollama pull', err)
        _, _, err = build(self.AI, 'dory2.0:4b', NONE, fail=http_error(404, json.dumps({'error': "model 'dory2.0:4b' not found"})))
        self.assertIn('ollama pull dory2.0:4b', err)
        _, _, err = build(self.AI, 'qwen3.5:9b', NONE, fail=http_error(500, json.dumps({'error': 'llama runner process has terminated'})))
        self.assertIn('llama runner process has terminated', err); self.assertNotIn('ollama pull', err)

if __name__ == '__main__':
    unittest.main()
