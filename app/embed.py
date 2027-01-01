"""Semantic search over precomputed embeddings (Python stdlib only).
Index layout (one set of files per corpus, built once by tools/build_embeddings.py):
  <name>.meta.json  model, model digest, dim, count, doc/query prefixes, build time
  <name>.ids        one id per line (verse osis, note id, article section chunk id, ontology object id)
  <name>.i8         count x dim signed int8 (unit vector scaled so its largest component is +-127)
  <name>.scale      count float32 (the per-vector scale, so cosine = dot(q, i8) * scale)
  <name>.bits       count x dim/8 bytes: sign bits, for a fast Hamming prefilter with int.bit_count()
Open corpora (verses, ontology cards) live in data/embed/; anything derived from ESV text (study notes, articles) lives only in data-private/embed/.
Search: Hamming distance over sign bits for every row (big-int XOR + popcount), then exact int8 cosine on the best `pre` rows.
Query vectors come from the same embedding model through the local Ollama (/api/embed). The app never pulls models; if the model
is missing it says so and falls back to keyword search."""
import array, json, operator, os, struct, threading, time, urllib.request
from pathlib import Path

MODEL = 'nomic-embed-text:v1.5'
MODEL_DIGEST = '0a109f422b47e3a30ba2b10eca18548e944e8a23073ee3f3e947efcf3c45e59f'   # Ollama manifest digest (what `ollama list` shows, first 12 chars 0a109f422b47)
DOC_PREFIX, QUERY_PREFIX = 'search_document: ', 'search_query: '

class Corpus:
    def __init__(self, base):
        self.base = Path(base); self.meta = json.loads(self.base.with_suffix('.meta.json').read_text(encoding='utf-8'))
        self.dim = int(self.meta['dim']); self.n = int(self.meta['count'])
        self.ids = self.base.with_suffix('.ids').read_text(encoding='utf-8').split('\n')[:self.n]
        self.i8 = self.base.with_suffix('.i8').read_bytes()
        sc = array.array('f'); sc.frombytes(self.base.with_suffix('.scale').read_bytes()); self.scale = sc
        raw = self.base.with_suffix('.bits').read_bytes(); w = self.dim // 8
        self.bits = [int.from_bytes(raw[i * w:(i + 1) * w], 'little') for i in range(self.n)]
        self.pos = {o: i for i, o in enumerate(self.ids)}
    def search(self, qvec, k=20, pre=400, allow=None, only=None):
        """qvec: unit float list. allow: optional predicate on id; only: exact scoring over just these ids. Returns [(id, cosine)]."""
        if only is not None:
            cand = [self.pos[o] for o in only if o in self.pos]
        else:
            qb = sum(1 << i for i, x in enumerate(qvec) if x > 0)
            pool = [i for i in range(self.n) if allow(self.ids[i])] if allow else range(self.n)
            cand = sorted(pool, key=lambda i: (qb ^ self.bits[i]).bit_count())[:pre] if len(pool) > pre else pool
        d = self.dim; out = []
        for i in cand:
            if allow and not allow(self.ids[i]): continue
            row = array.array('b', self.i8[i * d:(i + 1) * d])
            out.append((self.ids[i], sum(map(operator.mul, qvec, row)) * self.scale[i]))
        out.sort(key=lambda t: -t[1]); return out[:k]
    def vector(self, oid):
        i = self.pos.get(oid)
        if i is None: return None
        row = array.array('b', self.i8[i * self.dim:(i + 1) * self.dim]); s = self.scale[i]
        return [x * s for x in row]

def quantize(vec):
    """unit float vector -> (int8 bytes, scale float, sign-bit bytes)"""
    m = max(abs(x) for x in vec) or 1.0
    q = array.array('b', [max(-127, min(127, round(x / m * 127))) for x in vec])
    bits = sum(1 << i for i, x in enumerate(vec) if x > 0).to_bytes(len(vec) // 8, 'little')
    return q.tobytes(), m / 127.0, bits

def unit(v):
    n = sum(x * x for x in v) ** 0.5 or 1.0
    return [x / n for x in v]

class Semantic:
    """Loads whatever corpora exist under the open and private embed dirs; embeds queries through Ollama."""
    CORPORA = (('verses', 'open'), ('cards', 'open'), ('notes', 'private'), ('articles', 'private'))
    def __init__(self, open_dir, private_dir, ollama_url_fn, cfg=None):
        self.dirs = {'open': Path(open_dir), 'private': Path(private_dir)}; self.url = ollama_url_fn; self.c = cfg or {}
        self.corpora, self.lock, self.err, self.loaded_sig = {}, threading.Lock(), None, None
        self.model = self.c.get('embed_model', MODEL); self.qcache = {}
    def _sig(self):
        out = []
        for name, layer in self.CORPORA:
            p = self.dirs[layer] / (name + '.i8')
            try: st = p.stat(); out.append((name, st.st_mtime_ns, st.st_size))
            except OSError: out.append((name, None, None))
        return tuple(out)
    def load(self):
        sig = self._sig()
        if sig == self.loaded_sig: return self.corpora
        with self.lock:
            if sig == self.loaded_sig: return self.corpora
            got = {}
            for name, layer in self.CORPORA:
                base = self.dirs[layer] / name
                if base.with_suffix('.meta.json').is_file():
                    try: got[name] = Corpus(base)
                    except Exception as ex: print('embed index %s not loaded: %r' % (name, ex), flush=True)
            self.corpora, self.loaded_sig = got, sig
        return self.corpora
    def status(self):
        cs = self.load()
        return {'model': self.model, 'digest': MODEL_DIGEST[:12], 'corpora': {k: v.n for k, v in cs.items()}, 'last_error': self.err}
    def embed_query(self, text, timeout=30):
        text = text.strip()[:1000]
        if text in self.qcache: return self.qcache[text]
        body = {'model': self.model, 'input': [QUERY_PREFIX + text], 'keep_alive': self.c.get('keep_alive', '30m')}
        req = urllib.request.Request(self.url() + '/api/embed', data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r: v = json.loads(r.read())['embeddings'][0]
        except urllib.error.HTTPError as ex:
            self.err = 'Embedding model %s is not available in Ollama (HTTP %s). Run once on this PC: ollama pull %s' % (self.model, ex.code, self.model); raise RuntimeError(self.err)
        except OSError as ex:
            self.err = "Can't reach Ollama for embeddings (%s)." % type(ex).__name__; raise RuntimeError(self.err)
        self.err = None; v = unit(v)
        if len(self.qcache) > 200: self.qcache.clear()
        self.qcache[text] = v; return v
    def search(self, text, corpus, k=20, allow=None, qvec=None, only=None):
        cs = self.load(); c = cs.get(corpus)
        if not c: return []
        q = qvec or self.embed_query(text)
        if len(q) != c.dim: q = unit(q[:c.dim])
        return c.search(q, k, allow=allow, only=only)

def rrf(*lists, k=60, weights=None):
    """Reciprocal-rank fusion of ranked id lists -> [(id, score)]"""
    sc = {}
    for j, lst in enumerate(lists):
        w = (weights or [1] * len(lists))[j]
        for r, o in enumerate(lst): sc[o] = sc.get(o, 0) + w / (k + r + 1)
    return sorted(sc.items(), key=lambda t: -t[1])
