#!/usr/bin/env python3
"""Convert a plain-text batch (lines '@@ <entity id>' followed by the summary text) to batch-NNN.jsonl. Usage: mk.py in.txt batch-NNN.jsonl"""
import sys, json
out = []; cur = None
for ln in open(sys.argv[1], encoding='utf-8'):
    ln = ln.rstrip('\n')
    if ln.startswith('@@ '): cur = {'id': ln[3:].strip(), 'text': ''}; out.append(cur)
    elif cur is not None and ln.strip(): cur['text'] += (' ' if cur['text'] else '') + ln.strip()
with open(sys.argv[2], 'w', encoding='utf-8') as f:
    for d in out: f.write(json.dumps(d, ensure_ascii=False) + '\n')
print(len(out), 'summaries ->', sys.argv[2])
