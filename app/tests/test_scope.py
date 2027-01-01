#!/usr/bin/env python3
"""Context filter (+ Context) tests. Runs the evidence pipeline without the model (AI.chat stubbed), then checks saved scopes.
 1. Romans 9 question with scope Romans 9-11 (add): scope verses are among the evidence.
 2. hesed question, Only search within Psalms: every evidence verse (and, with --model, every cited verse) is in Psalms.
 3. whole-NT scope (only): pack stays within the evidence token budget.
Usage: python3 app/tests/test_scope.py [--model]   (--model also asks the local model for case 2)"""
import json, os, sys, tempfile
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, APP)
import store, ai as AIMOD, conv as CONVMOD
ROOT = os.path.dirname(APP)
cfg = json.load(open(APP + '/config.json'))
S = store.Store(ROOT + '/data/bible.sqlite', ROOT + '/data-private/esv.sqlite', ROOT + '/data/ontology.sqlite', ROOT + '/data-private/ontology-esv.sqlite')
A = AIMOD.AI(S, cfg)
budget = int(cfg['ai'].get('evidence_tokens', 7000))
real_chat = A.chat
results = []
def check(name, ok, detail=''):
    results.append(ok); print(('PASS ' if ok else 'FAIL ') + name + ('  ' + detail if detail else ''))
def run(q, scope=None, model=False, ctx=None):
    evs = []; d = {'question': q}
    if scope is not None: d['scope'] = scope
    if ctx: d['context'] = ctx
    A.chat = real_chat if model else (lambda *a, **k: ('', {}))
    A.ask(d, evs.append)
    pack = next(e for e in evs if e.get('t') == 'pack'); fin = next((e for e in evs if e.get('t') == 'final'), {})
    return pack, fin
verses = lambda pack: [s['id'] for s in pack['snippets'] if s.get('kind', 'verse') == 'verse' and not s.get('note')]
# 1
pack, _ = run("What does Romans 9 teach about God's choice?", {'mode': 'add', 'items': ['Romans 9-11']})
vs = verses(pack); sc = pack['scope']
in_scope = [v for v in vs if v.startswith('Rom.') and 9 <= int(v.split('.')[1]) <= 11]
check('Romans 9 + added scope Romans 9-11', sc['label'] == 'Added context: Romans 9–11' and len(in_scope) >= 10 and pack['tokens'] <= budget,
      'label=%s verses from Rom 9-11: %d of %d; tokens %d/%d; stats %s' % (sc['label'], len(in_scope), len(vs), pack['tokens'], budget, sc['stats']))
# 2
pack, fin = run('What does hesed mean?', {'mode': 'only', 'items': ['Psalms']}, model='--model' in sys.argv)
vs = verses(pack); out = [v for v in vs if not v.startswith('Ps.')]
cited = fin.get('cited') or []
check('hesed, Only search within Psalms (evidence)', vs and not out, 'verses %d, outside Psalms %s; considered %s' % (len(vs), out[:5], pack['scope']['stats']['considered']))
if '--model' in sys.argv:
    check('hesed, Only search within Psalms (cited by the answer)', bool(cited) and all(c.startswith('Ps.') for c in cited), 'cited %s' % cited)
# 3
pack, _ = run('Where is grace taught?', {'mode': 'only', 'items': ['group:nt']})
vs = verses(pack); nt = {'Matt', 'Mark', 'Luke', 'John', 'Acts', 'Rom', '1Cor', '2Cor', 'Gal', 'Eph', 'Phil', 'Col', '1Thess', '2Thess', '1Tim', '2Tim', 'Titus', 'Phlm', 'Heb', 'Jas', '1Pet', '2Pet', '1John', '2John', '3John', 'Jude', 'Rev'}
check('whole-NT scope within budget', pack['tokens'] <= budget and vs and all(v.split('.')[0] in nt for v in vs),
      'tokens %d/%d; verses %d; scope verses %s' % (pack['tokens'], budget, len(vs), pack['scope']['stats']['scope_verses']))
# 4 saved per conversation (temp db)
tmp = tempfile.mktemp(suffix='.sqlite'); c = CONVMOD.Conversations(tmp); cid = c.create()
c.set_scope(cid, {'mode': 'only', 'items': [{'spec': 'Psalms'}]})
check('scope saved per conversation', c.get_scope(cid) == {'mode': 'only', 'items': [{'spec': 'Psalms'}]} and c.get(cid)['scope']['mode'] == 'only')
os.remove(tmp)
print('RESULT %d/%d' % (sum(results), len(results)))
sys.exit(0 if all(results) else 1)
