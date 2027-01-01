"""Parse human references ("John 3:16-18", "1 Cor 13", "Ps 23:1,4", "Gen.1.1") into OSIS verse ranges, and find refs inside free text."""
import re
from books import ALIASES, BY_OSIS

_NUM = r'(\d{1,3})(?::(\d{1,3}))?(?:\s*[-–]\s*(\d{1,3})(?::(\d{1,3}))?)?'
_BOOK = r'((?:[1-3]\s?)?[A-Za-z]+(?:\s(?:of\s)?[A-Za-z]+)?)'
REF_RE = re.compile(r'\b' + _BOOK + r'\.?\s*' + _NUM + r'\b')
OSIS_RE = re.compile(r'\b([1-3]?[A-Z][a-z]+)\.(\d{1,3})\.(\d{1,3})(?:-(?:[1-3]?[A-Z][a-z]+\.)?(\d{1,3})\.(\d{1,3}))?\b')

def book_of(name):
    k = re.sub(r'[\s.]', '', name).lower()
    if k in ALIASES: return ALIASES[k]
    # strip a trailing word ("Song of Solomon" handled; "John chapter" not)
    return None

def parse(s):
    """One reference -> (book, c1, v1, c2, v2) with v=None meaning whole chapter. Raises ValueError."""
    s = (s or '').strip()
    m = OSIS_RE.fullmatch(s)
    if m and m.group(1) in BY_OSIS:
        b, c, v = m.group(1), int(m.group(2)), int(m.group(3))
        return (b, c, v, int(m.group(4)), int(m.group(5))) if m.group(4) else (b, c, v, c, v)
    m = re.fullmatch(_BOOK + r'\.?\s*' + _NUM, s)
    if not m: raise ValueError('Could not read the reference "%s". Try e.g. John 3:16, Ps 23, 1 Cor 13:4-7.' % s[:60])
    b = book_of(m.group(1))
    if not b: raise ValueError('Unknown book "%s".' % m.group(1))
    c1 = int(m.group(2)); v1 = int(m.group(3)) if m.group(3) else None
    a, bb = m.group(4), m.group(5)
    if a is None: c2, v2 = c1, v1
    elif bb is not None: c2, v2 = int(a), int(bb)
    elif v1 is None: c2, v2 = int(a), None          # Ps 23-24 (chapters)
    else: c2, v2 = c1, int(a)                        # John 3:16-18
    return (b, c1, v1, c2, v2)

NUMS_RE = re.compile(r'(?<![\w:.])(\d{1,3}:\d{1,3}(?:\s*[-–]\s*\d{1,3}(?::\d{1,3})?)?|\d{1,3}(?=\s*(?:$|[^\w:])))')
FULL = {k.lower().replace(' ', '') for v in BY_OSIS.values() for k in (v[1], v[2])} | {'psalm'}
def find_refs(text, limit=8):
    """References mentioned in free text (for AI context). Looks back from each chapter:verse number for a book name (up to 3 words, e.g. "1 John", "Song of Solomon")."""
    text = text or ''; out = []
    for m in OSIS_RE.finditer(text):
        try: out.append(parse(m.group(0)))
        except ValueError: pass
    for m in NUMS_RE.finditer(text):
        before = re.findall(r'[1-3]|[A-Za-z]+', text[max(0, m.start() - 40):m.start()])
        if ':' not in m.group(1) and not before: continue
        for n in (4, 3, 2, 1):
            if len(before) < n: continue
            cand = ' '.join(before[-n:])
            if not book_of(cand): continue
            if ':' not in m.group(1) and cand.lower().replace(' ', '') not in FULL: continue
            try: out.append(parse(cand + ' ' + m.group(1))); break
            except ValueError: continue
    seen, res = set(), []
    for r in out:
        if r not in seen: seen.add(r); res.append(r)
    return res[:limit]

def label(osis):
    b, c, v = osis.split('.'); return '%s %s:%s' % (BY_OSIS[b][2], c, v)

def span_label(a, z):
    if a == z: return label(a)
    ab, ac, av = a.split('.'); zb, zc, zv = z.split('.')
    if ab != zb: return label(a) + '–' + label(z)
    return label(a) + '–' + (zv if ac == zc else '%s:%s' % (zc, zv))
