#!/usr/bin/env python3
"""BE-23: ask one question on a server and save the final event privately (answer text can quote the ESV -> data-private only). Prints a summary without answer text."""
import json, sys, urllib.request
port, label, q = sys.argv[1], sys.argv[2], sys.argv[3]
req = urllib.request.Request('http://127.0.0.1:%s/api/ai/ask' % port, data=json.dumps({'question': q}).encode(), headers={'Content-Type': 'application/json'})
final, pack = None, None
with urllib.request.urlopen(req, timeout=1800) as r:
    for line in r:
        e = json.loads(line)
        if e.get('t') == 'final': final = e
        if e.get('t') == 'pack': pack = e
out = './data-private/ai-eval/be23-salvation-%s.json' % label
json.dump({'q': q, 'final': final, 'pack_verses': [i['id'] for i in (pack or {}).get('snippets', []) if i.get('kind', 'verse') == 'verse'], 'pack_notes': [i.get('range') for i in (pack or {}).get('snippets', []) if i.get('kind') == 'note']}, open(out, 'w'))
core = ['Rom.3.24', 'John.3.16', 'Eph.2.8', 'Eph.2.9', 'Titus.3.5', 'John.5.24', 'Eph.2.5', 'Rom.8.28', 'Rom.8.29', 'Rom.8.30', 'Phil.1.6', '1John.3.2']
pv = [i['id'] for i in (pack or {}).get('snippets', []) if i.get('kind', 'verse') == 'verse']
print(json.dumps({'label': label, 'core_in_sources': [c for c in core if c in pv], 'core_cited': [c for c in core if c in (final or {}).get('cited', [])],
  'cited_n': len((final or {}).get('cited', [])), 'dropped': [(d['sentence'][:60], d['reason'][:90]) for d in (final or {}).get('dropped', [])],
  'flagged_uncited': sum(1 for f in (final or {}).get('flagged', []) if 'without a citation' in f['reason']), 'verse_added_by_check': (final or {}).get('added_by_check'),
  'suggested_list': 'Suggested verses' in (final or {}).get('text', ''), 'words': len((final or {}).get('text', '').split())}, indent=0))
