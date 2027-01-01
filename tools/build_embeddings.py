#!/usr/bin/env python3
"""One-time embedding build (box only). Usage:
  python3 tools/build_embeddings.py verses|notes|articles|cards [--url http://127.0.0.1:11436] [--api openai|ollama]
Model: nomic-embed-text:v1.5 (Ollama manifest digest 0a109f42..., weights blob sha256 970aa74c...), fetched by box-ollama/fetch-model.sh with sha256 checks.
On the box the weights are served by the pinned Ollama v0.40.21's own llama-server binary in embedding mode (same blob, same llama.cpp; cosine 1.0000 vs
Ollama /api/embed checked) because it batches; --api ollama uses Ollama /api/embed instead. Output: data/embed/ (open) or data-private/embed/ (ESV-derived).
Resumable: appends to <name>.*.part files and continues from the last finished batch."""
import array, json, re, sqlite3, sys, time, urllib.request, hashlib
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / 'app'))
import embed, refs
OPEN, PRIV = ROOT / 'data' / 'embed', ROOT / 'data-private' / 'embed'
def ro(p): d = sqlite3.connect('file:%s?mode=ro' % p, uri=True, timeout=30); d.row_factory = sqlite3.Row; return d
def private_db():
    for p in (ROOT / 'data-private' / 'esv.sqlite', ROOT / 'data-private' / 'ontology-esv.sqlite'):
        if p.is_file():
            d = ro(p)
            if d.execute("select 1 from sqlite_master where name='study_note'").fetchone(): return d
    raise SystemExit('no private db with study_note')
def clean(s): return re.sub(r'\s+', ' ', s or '').strip()

def items_verses():
    d = ro(ROOT / 'data' / 'bible.sqlite')
    for r in d.execute("""select v.osis, coalesce(w.text, k.text) t from verse v left join verse_text w on w.osis=v.osis and w.translation='WEB'
                          left join verse_text k on k.osis=v.osis and k.translation='KJV' order by v.ord"""):
        if r['t']: yield r['osis'], '%s: %s' % (refs.label(r['osis']), clean(r['t']).lstrip('¶ '))
def items_notes():
    d = private_db()
    for r in d.execute('select id, start_osis, end_osis, kind, title, text from study_note order by rowid'):
        lab = refs.span_label(r['start_osis'], r['end_osis']) if r['start_osis'] != r['end_osis'] else refs.label(r['start_osis'])
        yield r['id'], ('%s. %s' % (lab, clean(r['text'])))[:1800]
def items_articles():
    d = private_db()
    for r in d.execute('select s.id, s.title st, s.text, a.title at from article_section s join article a on a.id = s.article_id order by a.rowid, s.seq'):
        txt = clean(r['text']); head = '%s - %s. ' % (clean(r['at']), clean(r['st']))
        parts, cur = [], ''
        for sent in re.split(r'(?<=[.!?])\s+', txt):
            if len(cur) + len(sent) > 1400 and cur: parts.append(cur); cur = ''
            cur += (' ' if cur else '') + sent
        if cur or not parts: parts.append(cur)
        for i, p in enumerate(parts): yield '%s~%d' % (r['id'], i), (head + p)[:1800]
CARD_TYPES = ('Person', 'Place', 'Event', 'Group', 'Theme', 'DivineName', 'Covenant', 'Prophecy')
def items_cards():
    d = ro(ROOT / 'data' / 'ontology.sqlite')
    lab = {}; OUT, INC, VS = {}, {}, {}                      # edges loaded once (per-object queries on edge.dst were a full scan each)
    skip = ('occurs_in', 'described_in', 'cross_references', 'has_theme', 'uses_divine_name')
    for e in d.execute('select src, rel, dst from edge order by rowid'):
        if e['rel'] in ('occurs_in', 'described_in'):
            if e['dst'].startswith('verse:') and len(VS.setdefault(e['src'], [])) < 3: VS[e['src']].append(e['dst'][6:])
        elif e['rel'] not in skip:
            OUT.setdefault(e['src'], []).append((e['rel'], e['dst'])); INC.setdefault(e['dst'], []).append((e['rel'], e['src']))
    for r in d.execute("select id, label from object where type in (%s)" % ','.join('?' * len(CARD_TYPES)), CARD_TYPES): lab[r['id']] = r['label']
    for r in d.execute("select id, type, label, subtype, props from object where type in (%s) order by type, id" % ','.join('?' * len(CARD_TYPES)), CARD_TYPES):
        p = json.loads(r['props'] or '{}'); bits = ['%s (%s%s)' % (r['label'], r['type'], ', ' + r['subtype'] if r['subtype'] else '')]
        for k in ('description', 'claim', 'summary', 'comment', 'meaning', 'kjvName', 'esvName'):
            if p.get(k): bits.append(clean(str(p[k])))
        al = [a['name'] for a in d.execute('select distinct name from alias where object_id=? limit 8', (r['id'],))]
        if al: bits.append('Also called: ' + ', '.join(al))
        rel = []
        for rl, o in (OUT.get(r['id'], []) + INC.get(r['id'], []))[:24]:
            if o in lab: rel.append('%s %s' % (rl.replace('_', ' '), lab[o]))
        if rel: bits.append('; '.join(dict.fromkeys(rel)))
        vs = VS.get(r['id'], [])[:3]
        if vs: bits.append('Verses: ' + ', '.join(refs.label(v) for v in vs if v.count('.') == 2))
        yield r['id'], '. '.join(bits)[:1800]
CORPORA = {'verses': (items_verses, OPEN), 'cards': (items_cards, OPEN), 'notes': (items_notes, PRIV), 'articles': (items_articles, PRIV)}

def call(url, api, texts):
    if api == 'openai': body, path = {'input': texts}, '/v1/embeddings'
    else: body, path = {'model': embed.MODEL, 'input': texts, 'keep_alive': '30m'}, '/api/embed'
    req = urllib.request.Request(url + path, data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'})
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=900) as r: d = json.loads(r.read())
            return [x['embedding'] for x in sorted(d['data'], key=lambda x: x['index'])] if api == 'openai' else d['embeddings']
        except Exception as ex:
            if attempt == 4: raise
            print('retry', attempt, repr(ex), flush=True); time.sleep(5 * (attempt + 1))

def build(name, url, api, batch=64):
    fn, out = CORPORA[name]; out.mkdir(parents=True, exist_ok=True); base = out / name
    items = list(fn()); n = len(items)
    part = {s: Path(str(base) + s + '.part') for s in ('.ids', '.i8', '.scale', '.bits')}
    done = 0
    if part['.ids'].is_file():
        done = len([x for x in part['.ids'].read_text(encoding='utf-8').split('\n') if x])
        if [x for x in part['.ids'].read_text(encoding='utf-8').split('\n') if x] != [i for i, _ in items[:done]]: done = 0
    if done == 0:
        for p in part.values(): p.write_bytes(b'')
    print('%s: %d items, resuming at %d' % (name, n, done), flush=True); t0 = time.time(); dim = None
    while done < n:
        chunk = items[done:done + batch]
        vecs = call(url, api, [embed.DOC_PREFIX + t for _, t in chunk])
        with open(part['.ids'], 'a', encoding='utf-8') as fi, open(part['.i8'], 'ab') as fq, open(part['.scale'], 'ab') as fs, open(part['.bits'], 'ab') as fb:
            for (oid, _), v in zip(chunk, vecs):
                v = embed.unit(v); dim = len(v); q, s, b = embed.quantize(v)
                fq.write(q); fs.write(array.array('f', [s]).tobytes()); fb.write(b); fi.write(oid + '\n')
        done += len(chunk)
        if done % (batch * 20) == 0 or done == n: print('  %d/%d  %.1f/s' % (done, n, (done) / (time.time() - t0 + 1e-9)), flush=True)
    dim = dim or len(embed.unit(call(url, api, ['x'])[0]))
    for s, p in part.items(): p.replace(str(base) + s)
    ids_txt = (Path(str(base) + '.ids')).read_text(encoding='utf-8').rstrip('\n'); Path(str(base) + '.ids').write_text(ids_txt, encoding='utf-8')
    meta = {'name': name, 'model': embed.MODEL, 'model_digest': embed.MODEL_DIGEST, 'dim': dim, 'count': n, 'doc_prefix': embed.DOC_PREFIX, 'query_prefix': embed.QUERY_PREFIX,
            'built_at': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'layer': 'private (ESV Study Bible derived; never share)' if out == PRIV else 'open',
            'text_sha256': hashlib.sha256('\n'.join(t for _, t in items).encode()).hexdigest()}
    Path(str(base) + '.meta.json').write_text(json.dumps(meta, indent=1), encoding='utf-8'); print('done', name, meta, flush=True)

if __name__ == '__main__':
    a = sys.argv[1:]; url = a[a.index('--url') + 1] if '--url' in a else 'http://127.0.0.1:11436'; api = a[a.index('--api') + 1] if '--api' in a else 'openai'
    for name in [x for x in a if x in CORPORA]: build(name, url, api)
