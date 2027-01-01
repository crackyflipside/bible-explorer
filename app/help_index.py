"""Help retriever (BM25 over heading sections, pure Python).
Every help page under help/ is split at headings into sections of at most chunk_max_tokens; the question picks the best sections,
after an always-on core (help/capabilities.md), until context_tokens is filled. Only section ids are logged, never text or questions.
Help never reads Bible data or the ESV cache: it explains the app."""
from __future__ import annotations
import json, logging, math, re, time
from pathlib import Path

APP = Path(__file__).resolve().parent
HELP = APP / 'help'
log = logging.getLogger('bible.help')
if not log.handlers:        # the server writes plain lines to stdout (ctl.sh sends them to the server log); picked ids only, never text
    import sys as _sys
    _h = logging.StreamHandler(_sys.stdout); _h.setFormatter(logging.Formatter('%(asctime)s %(message)s', '%H:%M:%S')); log.addHandler(_h); log.setLevel(logging.INFO); log.propagate = False
DEFAULTS = {'context_tokens': 2500, 'core_tokens_max': 700, 'chunk_max_tokens': 400, 'top_k': 6, 'capabilities_page': 'capabilities'}
STOP = set('a an and are as at be by can do does for from how i if in is it its me my of on or so that the then this to was what when where which who why will with you your about into there their them they we should would could please tell show find get use using want need make let any some one two'.split())
K1, B = 1.4, 0.75

def toks(s): return int(len(str(s)) / 3.6) + 1

def stem(w):
    if len(w) > 5 and w.endswith('ing'): return w[:-3]
    if len(w) > 4 and w.endswith('ies'): return w[:-3] + 'y'
    if len(w) > 4 and w.endswith('es') and not w.endswith(('ses', 'xes')): return w[:-2]
    if len(w) > 4 and w.endswith('ed'): return w[:-2]
    if len(w) > 3 and w.endswith('s') and not w.endswith('ss'): return w[:-1]
    return w

_CODE = re.compile(r'[a-z][a-z0-9]*(?:[-_.:][a-z0-9]+)+')
_KEYS = re.compile(r'(?:ctrl|alt|shift)(?:\+[a-z0-9\\\[\]`.?/]+)+')
def tokens(text):
    """Words, stems, and whole code names (ai-health, set_param, panel.aihealth, ctrl+shift+k)."""
    t = str(text or '').lower(); out = []
    for m in _KEYS.finditer(t): out.append(m.group(0)); out += [x for x in m.group(0).split('+')]
    for m in _CODE.finditer(t):
        out.append(m.group(0))
    for w in re.findall(r"[a-z0-9]+", t):
        if w in STOP: continue
        out.append(stem(w))
    return out

class Chunk:
    __slots__ = ('id', 'page', 'title', 'crumb', 'text', 'src', 'toks', 'tf', 'len', 'kind')
    def __init__(s, id, page, title, crumb, text, src, kind='doc'):
        s.id, s.page, s.title, s.crumb, s.text, s.src, s.kind = id, page, title, crumb, text, src, kind; s.toks = toks(text)
        body = tokens(text); head = tokens(title) * 3 + tokens(page.replace('-', ' '))
        allt = head + body; s.len = len(allt) or 1; s.tf = {}
        for w in allt: s.tf[w] = s.tf.get(w, 0) + 1
    def public(s): return {'id': s.id, 'title': s.crumb, 'text': s.text, 'source': s.src, 'tokens': s.toks}

def split_text(text, max_chars):
    """Split at blank lines, then at line starts, never inside a line unless one line is longer than max_chars."""
    if len(text) <= max_chars: return [text]
    parts, cur = [], ''
    for para in re.split(r'\n\s*\n', text):
        for piece in ([para] if len(para) <= max_chars else re.split(r'(?<=\n)|(?<=[.!?]) ', para)):
            if cur and len(cur) + len(piece) + 2 > max_chars: parts.append(cur.strip()); cur = ''
            cur += (('\n\n' if cur and not cur.endswith('\n') else '') + piece)
    if cur.strip(): parts.append(cur.strip())
    return parts

class Index:
    def __init__(self, chunks, synonyms=None):
        self.chunks = chunks; self.df = {}; n = len(chunks) or 1
        for c in chunks:
            for w in c.tf: self.df[w] = self.df.get(w, 0) + 1
        self.avg = sum(c.len for c in chunks) / n; self.n = n
        self.groups = [[g_.lower() for g_ in g if g_] for g in (synonyms or [])]
        self.by_id = {c.id: c for c in chunks}
    def idf(self, w): d = self.df.get(w, 0); return math.log(1 + (self.n - d + 0.5) / (d + 0.5))
    def expand(self, question):
        """Query tokens with weights: the user's words 1.0, the canonical (first) term of a matching synonym group 1.0, its other terms 0.5."""
        q = ' ' + re.sub(r'[^a-z0-9+\-_.\\ ]', ' ', question.lower()) + ' '
        wts = {}
        for w in tokens(question): wts[w] = max(wts.get(w, 0), 1.0)
        for g in self.groups:
            hit = any((' ' + re.sub(r'[^a-z0-9+\-_.\\ ]', ' ', term) + ' ') in q for term in g)
            if hit:
                for j, term in enumerate(g):      # the first term of a group is its canonical name: weighted like the user's own words
                    for w in tokens(term): wts[w] = max(wts.get(w, 0), 1.0 if j == 0 else 0.5)
        return wts
    def search(self, question, k=10, pages=None, exclude_kinds=(), min_score=0.01):
        wts = self.expand(question); qt = set(tokens(question)); out = []
        qnorm = ' '.join(sorted(qt))
        for c in self.chunks:
            if pages and c.page not in pages: continue
            if c.kind in exclude_kinds: continue
            s = 0.0
            for w, wt in wts.items():
                f = c.tf.get(w)
                if f: s += wt * self.idf(w) * f * (K1 + 1) / (f + K1 * (1 - B + B * c.len / self.avg))
            if s <= 0: continue
            tt = set(tokens(c.title))
            if tt and tt <= qt: s *= 1.35          # the section's own title is in the question
            out.append((s, c))
        out.sort(key=lambda x: -x[0])
        return [(round(s, 3), c) for s, c in out[:k] if s >= min_score]

def _read(p):
    try: return p.read_text(encoding='utf-8')
    except Exception: return ''

def _page_title(text, fallback):
    m = re.search(r'^#\s+(.+)$', text, re.M); return m.group(1).strip() if m else fallback


def parse_sections(text, page):
    """Markdown -> [{id, title, text}] split at #, ## and ### headings."""
    out, cur = [], {'id': page, 'title': page, 'lines': []}
    for line in text.split('\n'):
        m = re.match(r'^(#{1,3})\s+(.+?)\s*$', line)
        if m:
            if ''.join(cur['lines']).strip(): out.append(cur)
            t = m.group(2); cur = {'id': re.sub(r'[^a-z0-9]+', '-', t.lower()).strip('-') or page, 'title': t, 'lines': []}
        else: cur['lines'].append(line)
    if ''.join(cur['lines']).strip(): out.append(cur)
    return [{'id': s['id'], 'title': s['title'], 'text': '\n'.join(s['lines']).strip()} for s in out]

def load_chunks(cfg=None):
    hc = dict(DEFAULTS, **((cfg or {}).get('help') or {})); maxc = int(hc['chunk_max_tokens'] * 3.6); chunks = []
    for p in sorted(HELP.glob('*.md')):
        text = _read(p); page = p.stem; ptitle = _page_title(text, page)
        for sec in parse_sections(text, page):
            for i, part in enumerate(split_text(sec['text'], maxc)):
                cid = '%s#%s' % (page, sec['id']) + ('~%d' % (i + 1) if i else '')
                chunks.append(Chunk(cid, page, sec['title'], ptitle + ' › ' + sec['title'] if sec['title'] != ptitle else ptitle, part, 'help'))
    return chunks

_IDX = [None, None]
def get_index(cfg=None):
    sig = tuple((p.name, p.stat().st_mtime) for p in sorted(HELP.glob('*.md')))
    if _IDX[0] != sig:
        syn = json.loads(_read(HELP / 'synonyms.json') or '[]'); _IDX[0], _IDX[1] = sig, Index(load_chunks(cfg), syn)
    return _IDX[1]

def retrieve(question, cfg=None):
    hc = dict(DEFAULTS, **((cfg or {}).get('help') or {})); budget = int(hc['context_tokens']); idx = get_index(cfg)
    core = [c for c in idx.chunks if c.page == hc['capabilities_page']]; secs, used, picked = [], 0, []
    for c in core:
        if used + c.toks > int(hc['core_tokens_max']): break
        secs.append({'id': c.id, 'title': c.crumb, 'text': c.text}); used += c.toks; picked.append(c.id)
    for s, c in idx.search(question, k=int(hc['top_k']) * 2):
        if c.id in picked: continue
        if used + c.toks > budget or len(picked) >= int(hc['top_k']) + len(core): continue
        secs.append({'id': c.id, 'title': c.crumb, 'text': c.text, 'score': s}); used += c.toks; picked.append(c.id)
    log.info('help-retrieval ids=%s tokens=%d', ','.join(picked), used)
    return {'sections': secs, 'tokens': used, 'picked': picked, 'budget': budget}
