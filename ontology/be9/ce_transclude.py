"""BE-9: resolve <pages index=... /> transclusions in Catholic Encyclopedia (1913) article pages on Wikisource.
Many CE article pages hold no text of their own; the text is on the ProofreadPage "Page:Catholic Encyclopedia, volume N.djvu/M"
scan pages, which carry <section begin="X" /> ... <section end="X" /> markers. The scan pages are pinned in
data-src/ref/be9/wikisource_catholic_encyclopedia_scan_pages.xml (taken from the same 1 Dec 2026 dump by HTTP range requests).
resolve(x) replaces each <pages ...> tag in an article's wikitext with the transcluded wikitext (noinclude blocks and running
headers {{rh|...}} removed) and returns (new_wikitext, info) where info lists page quality levels seen."""
import re, html
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
SCAN = ROOT / 'data-src' / 'ref' / 'be9' / 'wikisource_catholic_encyclopedia_scan_pages.xml'
_P = None

def scan_pages():
    global _P
    if _P is None:
        _P = {}
        s = SCAN.read_text(encoding='utf-8')
        for p in re.findall(r'<page>(.*?)</page>', s, re.S):
            t = html.unescape(re.search(r'<title>(.*?)</title>', p).group(1))
            m = re.search(r'<text[^>]*>(.*?)</text>', p, re.S)
            _P[t.replace('_', ' ')] = html.unescape(m.group(1)) if m else ''
    return _P

def attrs(tag):
    a = {}
    for k, v1, v2, v3 in re.findall(r'(\w+)\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|([^\s"/>]+))', tag):
        a[k.lower()] = v1 or v2 or v3
    return a

def _nums(spec):
    out = []
    for part in (spec or '').split(','):
        part = part.strip()
        if not part: continue
        m = re.match(r'^(\d+)\s*-\s*(\d+)$', part)
        if m: out += list(range(int(m.group(1)), int(m.group(2)) + 1))
        elif part.isdigit(): out.append(int(part))
    return out

def _sections(text):
    """list of (pos, kind, name) for section markers"""
    out = []
    for m in re.finditer(r'<section\s+(begin|end)\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|([^\s"/>]+))\s*/?>', text, re.I):
        out.append((m.start(), m.end(), m.group(1).lower(), (m.group(2) if m.group(2) is not None else m.group(3) if m.group(3) is not None else m.group(4))))
    return out

SEC_TAG = re.compile(r'<section\s+(?:begin|end)\s*=\s*(?:"[^"]*"|\'[^\']*\'|[^\s"/>]+)\s*/?>', re.I)

def page_slice(pages, first, last, fromsec, tosec, onlysec):
    """concatenate pages first..last and cut to the requested sections (ProofreadPage semantics, simplified)"""
    chunk = ''
    bounds = []   # (start_of_page, end_of_page, page_no) in chunk
    for n in range(first, last + 1):
        t = pages.get(n)
        if t is None: continue
        l = re.search(r'pagequality level="(\d)"', t)
        lev0 = l.group(1) if l else None
        t = re.sub(r'(?is)<noinclude>.*?</noinclude>', '', t)
        t = re.sub(r'(?is)</?includeonly>', '', t)
        t = re.sub(r'(?i)\{\{\s*rh\s*\|[^{}]*\}\}', '', t)
        bounds.append((len(chunk), n, lev0))
        chunk += t.rstrip() + '\n\n'
    secs = _sections(chunk)
    start = 0; end = len(chunk)
    if onlysec:
        b = [s for s in secs if s[2] == 'begin' and s[3] == onlysec]
        e = [s for s in secs if s[2] == 'end' and s[3] == onlysec and b and s[0] > b[0][0]]
        if b: start = b[0][1]
        if e: end = e[0][0]
        elif b: end = len(chunk)
    else:
        if fromsec:
            b = [s for s in secs if s[2] == 'begin' and s[3] == fromsec]
            if b: start = b[0][1]
        if tosec:
            e = [s for s in secs if s[2] == 'end' and s[3] == tosec and s[0] >= start]
            if e: end = e[0][0]
    out = chunk[start:end]
    return SEC_TAG.sub('', out), [b[2] for b in bounds]

def resolve(x):
    pages_all = scan_pages()
    info = []
    def rep(m):
        a = attrs(m.group(1))
        idx = (a.get('index') or '').replace('_', ' ')
        ns = []
        if 'from' in a or 'to' in a:
            f = a.get('from'); t = a.get('to')
            if f and t: ns = _nums(f + '-' + t)
            elif f: ns = _nums(f)
            elif t: ns = _nums(t)
        if a.get('include'): ns += _nums(a['include'])
        ex = set(_nums(a.get('exclude', '')))
        ns = sorted(set(n for n in ns if n not in ex))
        if not ns: return ''
        # group consecutive page numbers (exclude can split ranges): do each run separately
        runs = []; cur = [ns[0]]
        for n in ns[1:]:
            if n == cur[-1] + 1: cur.append(n)
            else: runs.append(cur); cur = [n]
        runs.append(cur)
        pages = {}
        for n in ns:
            pages[n] = pages_all.get('Page:%s/%d' % (idx, n))
        out = []
        for i, run in enumerate(runs):
            fs = a.get('fromsection') if i == 0 else None
            ts = a.get('tosection') if i == len(runs) - 1 else None
            only = a.get('onlysection')
            txt, lev = page_slice(pages, run[0], run[-1], fs, ts, only)
            info.append({'index': idx, 'pages': [run[0], run[-1]], 'quality': lev, 'chars': len(txt.strip())})
            out.append(txt)
        return '\n\n'.join(out)
    x2 = re.sub(r'(?is)<pages\b([^>]*)>(?:\s*</pages>)?', rep, x)
    x2 = re.sub(r'(?is)<pages\b([^>]*)/>', rep, x2) if '<pages' in x2 else x2
    return x2, info

if __name__ == '__main__':
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import parse_ce as C
    D, redir = C.pages()
    for k in sys.argv[1:] or ['Aaron', 'Abraham', 'Psalms']:
        x, info = resolve(D[k])
        print('=====', k, info); print(x[:1200])
