# Read-only checks against the running local server (127.0.0.1:8796). Prints a compact summary. Usage: python verify.py [ask]
import json, sys, urllib.request, urllib.parse
B = 'http://127.0.0.1:8796'
def get(p):
    with urllib.request.urlopen(B + p, timeout=60) as r: return r.status, json.loads(r.read().decode('utf-8'))
s, m = get('/api/meta'); print('meta', s, 'esv_local', json.dumps(m.get('esv_local') and {k: m['esv_local'][k] for k in ('verses', 'notes', 'media') if k in m['esv_local']}), 'ontology_private', m.get('ontology_private'))
s, p = get('/api/passage?ref=John+3:16&tr=ESV,KJV'); v = p['verses'][0]; print('John 3:16 ESV present:', 'ESV' in v['text'], '| len', len(v['text'].get('ESV', '')), '| starts:', v['text'].get('ESV', '')[:30])
s, n = get('/api/notes?osis=Gen.12.1'); print('notes Gen.12.1:', len(n['notes']))
s, md = get('/api/media?ref=Gen+12'); print('media Gen 12:', len(md['items']), [i['title'] for i in md['items'][:4]])
s, g = get('/api/media/search?q=Abraham&limit=400'); print('gallery search Abraham:', len(g['items']))
s, o = get('/api/ontology/passage?ref=Gen+12'); print('ontology Gen 12:', {k: len(x) for k, x in o['entities'].items()}, 'passages', len(o['passages']), 'tables', len(o['tables']))
with urllib.request.urlopen(B + '/media/' + urllib.parse.quote(md['items'][0]['id']), timeout=30) as r: print('first image http', r.status, r.headers.get('Content-Type'), len(r.read()), 'bytes')
if 'ask' in sys.argv:
    req = urllib.request.Request(B + '/api/ai/ask', json.dumps({'question': 'What does John 3:16 say about God\'s love?', 'focus': ['John.3.16']}).encode(), {'Content-Type': 'application/json'})
    fin = None
    with urllib.request.urlopen(req, timeout=300) as r:
        for line in r:
            try: d = json.loads(line)
            except ValueError: continue
            if d.get('t') in ('final', 'error'): fin = d
    print('ask final keys', list(fin) if fin else None); print('answer:', (fin or {}).get('text', '')[:700]); print('cited:', (fin or {}).get('cited'), 'unsupported:', (fin or {}).get('unsupported'), 'model:', (fin or {}).get('model'))
