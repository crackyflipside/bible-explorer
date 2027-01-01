"""BE-9: find scripture references written as plain text in dictionary entries ("Ex 6:20; 7:7", "1Sa 30:28 1Ch 11:44", "Joh 14:16") and turn them into
a.bref links. Uses the SWORD-style abbreviation table of ref_dicts.AB (read-only import; ref_dicts has no side effects). Only references whose
book+chapter+verse exist in data/bible.sqlite are linked."""
import re, sqlite3, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'ontology'))
import ref_dicts as D
AB = dict(D.AB)
AB.update({'joh': 'John', 'jn': 'John', 'ac': 'Acts', 'psalm': 'Ps', 'psalms': 'Ps', 'ti': 'Titus', 'he': 'Heb'})   # AmTract abbreviations
AB.pop('k', None)   # 'K' alone is ambiguous (CE: I K. = 1 Samuel); handled by ce_refs.py
ROMAN = {'i': '1', 'ii': '2', 'iii': '3'}
_db = sqlite3.connect(f'file:{ROOT}/data/bible.sqlite?mode=ro', uri=True)
MAXV = {}
for b, c, v in _db.execute("select book, max(chapter), 0 from verse group by book"): pass
for b, c, mv in _db.execute("select book, chapter, max(verse) from verse group by book, chapter"): MAXV[(b, c)] = mv
BOOKW = r"(?:(?:[1-3]|I{1,3})[A-Z][a-z]{0,11}\.?|(?:[1-3]|I{1,3})\s+[A-Z][a-z]{0,11}\.?|[A-Z][a-z]{0,11}\.?)"
# a reference: optional book, chapter[:verse] then ,verse / -verse continuations
REF = re.compile(r'(?<![\w])(?:(' + BOOKW + r')\s+)?(\d{1,3})(?::(\d{1,3})(?:\s*[-\u2013]\s*\d{1,3}(?::\d{1,3})?)?((?:,\s*\d{1,3}(?:\s*[-\u2013]\s*\d{1,3})?)*))?(?![\d:])')
CONT = re.compile(r'\s*(?:[;,]\s*|\s+)(?=(?:' + BOOKW + r'\s+)?\d)')

def book_of(w):
    if not w: return None
    k = re.sub(r'[\s.]', '', w).lower()
    if k in AB and AB[k]: return AB[k]
    m = re.match(r'^(i{1,3})\s*(?=[a-z])', k)
    if m:
        k2 = ROMAN[m.group(1)] + k[len(m.group(1)):]
        return AB.get(k2)
    return None

def link_text_refs(h):
    """HTML -> (HTML with a.bref links, [(book, chapter, verse)]). Skips text inside existing <a> tags."""
    parts = re.split(r'(<a\b[^>]*>.*?</a>|<[^>]+>)', h, flags=re.S)
    refs = []
    out = []
    for p in parts:
        if p.startswith('<'):
            out.append(p); continue
        out.append(_link_plain(p, refs))
    return ''.join(out), refs

def _link_plain(t, refs):
    res = []; pos = 0; book = None; last_end = -99
    ms = []; p0 = 0
    while True:      # after a 'word number' that is not a reference, restart scanning after the word (so 'Compare 2Co 13:1' finds '2Co 13:1')
        m = REF.search(t, p0)
        if not m: break
        ms.append(m)
        if m.group(1) and not book_of(m.group(1)): p0 = m.start(1) + len(m.group(1))
        else: p0 = m.end()
    for m in ms:
        bk = book_of(m.group(1)) if m.group(1) else None
        if m.group(1) and not bk and m.group(3) is not None:
            continue          # 'word chapter:verse' where the word is not a book name: leave it unlinked
        if bk: book = bk
        if not book: continue
        ch = int(m.group(2)); vs = int(m.group(3)) if m.group(3) else None
        if vs is None:
            # bare number: only a chapter reference right after a book name ("Gen 3")
            if not bk: continue
            v = 1
        else: v = vs
        if (book, ch) not in MAXV or v > MAXV[(book, ch)] or v < 1:
            continue
        # continuation must be adjacent (separated by ; , or space) if no book given
        if not bk and m.start() - last_end > 3: continue
        osis = '%s.%d.%d' % (book, ch, v)
        res.append(t[pos:m.start()]); res.append('<a class="bref" data-osis="%s">%s</a>' % (osis, m.group(0)))
        refs.append((book, ch, v)); pos = m.end(); last_end = m.end()
    res.append(t[pos:])
    return ''.join(res)

if __name__ == '__main__':
    for s in ['<p>The son of Amram, Ex 6:20; born about B. C. 1574. He was three years older, Ex 7:7 and the spokesman, Ex 4:16. sons (Ex 6:23), 12:1-28; 1Sa 30:28 1Ch 11:44.</p>',
              '<p>See <a class="xref" data-key="PRIEST">PRIEST</a>. Joh 14:16 15:2, Nu 13:33; Jon 3:6. In 1850 he wrote.</p>']:
        h, r = link_text_refs(s); print(h); print(r)
