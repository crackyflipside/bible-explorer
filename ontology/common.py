"""Shared helpers for the one-time ontology build (Bible Explorer only; no imports from other projects)."""
import re, sqlite3, json, hashlib, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'pipeline'))
from books import BOOKS, BY_OSIS, ALIASES  # this project's own book table
OSIS = [b[0] for b in BOOKS]
BOOK_ORD = {b[0]: i + 1 for i, b in enumerate(BOOKS)}
BIBLE_DB = ROOT / 'data' / 'bible.sqlite'
ONTO_DB = ROOT / 'data' / 'ontology.sqlite'
PRIV = ROOT / 'data-private'
ESV_DB = PRIV / 'ontology-esv.sqlite'
SRC = ROOT / 'data-src' / 'x'
BUILD_VERSION = 'onto-1.0.0'   # one-time full build, 2026-12-08

def vid(code):
    """'01001001' (BBCCCVVV) -> 'Gen.1.1'"""
    return '%s.%d.%d' % (OSIS[int(code[:2]) - 1], int(code[2:5]), int(code[5:8]))

def slug(s):
    s = re.sub(r"[’'`]", '', s.lower())
    return re.sub(r'[^a-z0-9]+', '-', s).strip('-')

def h(*parts, n=10):
    return hashlib.sha1('|'.join(map(str, parts)).encode()).hexdigest()[:n]

def verse_set():
    c = sqlite3.connect(BIBLE_DB)
    return {r[0]: r[1:] for r in c.execute('select osis, book, chapter, verse, ord from verse')}

_bookpat = None
def parse_ref(text, default_book=None, default_ch=None):
    """Parse a human ref like 'Gen 22:14', 'Matt. 1:23', 'Ps 22:1-2', '1 John 3:16' into (start, end) OSIS. Returns None if unparseable."""
    t = text.strip().replace('–', '-').replace('—', '-')
    m = re.match(r'^((?:[123]\s?)?[A-Za-z][A-Za-z ]*?)\.?\s*(\d+)(?::(\d+))?(?:\s*-\s*(\d+)(?::(\d+))?)?$', t)
    if m:
        bk = ALIASES.get(m.group(1).lower().replace(' ', '').rstrip('.'))
        if not bk: return None
        c1 = int(m.group(2)); v1 = m.group(3)
        if v1 is None: return ('%s.%d.1' % (bk, c1), None, 'chapter')
        v1 = int(v1); a, b = m.group(4), m.group(5)
        if a is None: e = (c1, v1)
        elif b is None: e = (c1, int(a))
        else: e = (int(a), int(b))
        return ('%s.%d.%d' % (bk, c1, v1), '%s.%d.%d' % (bk, e[0], e[1]), 'verse')
    return None

def connect(path):
    c = sqlite3.connect(path); c.execute('pragma journal_mode=off'); c.execute('pragma synchronous=off'); return c
