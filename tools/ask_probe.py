#!/usr/bin/env python3
"""Run probe questions through the box server's /api/ai/ask and save the final events (answer quality check with the box model)."""
import json, sys, time, urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
probes = json.load(open(ROOT / 'app/tests/probes.json')); only = [a for a in sys.argv[1:] if not a.startswith('--')]
deep = '--deep' in sys.argv
for p in probes:
    if only and p['id'] not in only: continue
    t = time.time(); body = json.dumps({'question': p['q'], 'deep': deep}).encode()
    req = urllib.request.Request('http://127.0.0.1:%s/api/ai/ask' % next((a.split('=')[1] for a in sys.argv if a.startswith('--port=')), '8796'), data=body, headers={'Content-Type': 'application/json'})
    final, pack = None, None
    with urllib.request.urlopen(req, timeout=1800) as r:
        for line in r:
            e = json.loads(line)
            if e.get('t') == 'final': final = e
            if e.get('t') == 'pack': pack = {k: e.get(k) for k in ('mode', 'tokens', 'plan', 'stats')}
            if e.get('t') == 'error': final = e
    out = {'id': p['id'], 'q': p['q'], 'secs': round(time.time() - t), 'pack': pack, 'final': final}
    (ROOT / 'tools/logs/answers' / ('%s%s.json' % (p['id'], '-deep' if deep else ''))).write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(p['id'], out['secs'], 's', (final or {}).get('text', '')[:300].replace('\n', ' | '), '| dropped', len((final or {}).get('dropped') or []), 'flagged', len((final or {}).get('flagged') or []), flush=True)
