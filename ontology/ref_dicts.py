"""Parse the CrossWire SWORD dictionary modules (public domain) in data-src/ref/ into clean entries: title, sanitized HTML subset, plain text, verse refs.
Pinned: data-src/ref/SHA256SUMS (CrossWire rawzip packages, fetched 2026-12-08). Used by ontology/ref_build.py."""
import re, struct, zlib, html
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
X = ROOT / 'data-src' / 'ref' / 'x'
MODS = {   # id: (driver, base path, kind, name, author, year)
 'easton':    ('zld', 'Easton/modules/lexdict/zld/easton/easton', 'dictionary', "Easton's Bible Dictionary", 'M. G. Easton', 1897),
 'smith':     ('raw', 'Smith/modules/lexdict/rawld/smith/smith', 'dictionary', "Smith's Bible Dictionary", 'William Smith', 1884),
 'isbe':      ('zld', 'ISBE/modules/lexdict/zld/isbe/isbe', 'encyclopedia', 'International Standard Bible Encyclopedia', 'James Orr (ed.)', 1915),
 'hitchcock': ('zld', 'Hitchcock/modules/lexdict/zld/hitchcock/dict', 'names', "Hitchcock's Bible Names Dictionary (name meanings)", 'Roswell D. Hitchcock', 1869),
 'nave':      ('zld', 'Nave/modules/lexdict/zld/nave/dict', 'topical', "Nave's Topical Bible", 'Orville J. Nave', 1905),
 'torrey':    ('raw', 'Torrey/modules/lexdict/rawld/torrey/torrey', 'topical', "Torrey's New Topical Textbook", 'R. A. Torrey', 1897),
}
CONF = {'easton': 'Easton/mods.d/easton.conf', 'smith': 'Smith/mods.d/smith.conf', 'isbe': 'ISBE/mods.d/isbe.conf', 'hitchcock': 'Hitchcock/mods.d/hitchcock.conf', 'nave': 'Nave/mods.d/nave.conf', 'torrey': 'Torrey/mods.d/torrey.conf'}
ZIPS = {'easton': 'Easton.zip', 'smith': 'Smith.zip', 'isbe': 'ISBE.zip', 'hitchcock': 'Hitchcock.zip', 'nave': 'Nave.zip', 'torrey': 'Torrey.zip'}

def read_zld(base):
    idx = open(base + '.idx', 'rb').read(); dat = open(base + '.dat', 'rb').read(); zdx = open(base + '.zdx', 'rb').read(); zdt = open(base + '.zdt', 'rb').read()
    blocks = {}
    def block(n):
        if n not in blocks:
            o, s = struct.unpack('<II', zdx[n * 8:n * 8 + 8]); blocks[n] = zlib.decompress(zdt[o:o + s])
        return blocks[n]
    out = []
    for i in range(len(idx) // 8):
        o, s = struct.unpack('<II', idx[i * 8:i * 8 + 8]); r = dat[o:o + s]
        key = r[:-8].decode('utf-8', 'replace').strip(); bn, en = struct.unpack('<II', r[-8:])
        b = block(bn); eo, es = struct.unpack('<II', b[4 + en * 8:12 + en * 8])
        out.append((key, b[eo:eo + es].decode('utf-8', 'replace').replace('\x00', '')))
    return out
def read_rawld(base):
    idx = open(base + '.idx', 'rb').read(); dat = open(base + '.dat', 'rb').read(); out = []
    for i in range(len(idx) // 6):
        o, s = struct.unpack('<IH', idx[i * 6:i * 6 + 6]); r = dat[o:o + s].decode('utf-8', 'replace').replace('\x00', '')
        k, _, v = r.partition('\n'); out.append((k.strip(), v))
    return out

# SWORD/Easton-style two or three letter book abbreviations -> OSIS book ids used by this app
AB = {}
for o, abbr in {'Gen': 'ge gen', 'Exod': 'ex exo exod', 'Lev': 'le lev', 'Num': 'nu num', 'Deut': 'de deu deut dt', 'Josh': 'jos josh', 'Judg': 'jud jdg judg', 'Ruth': 'ru ruth', '1Sam': '1sa 1sam', '2Sam': '2sa 2sam',
    '1Kgs': '1ki 1kgs', '2Kgs': '2ki 2kgs', '1Chr': '1ch 1chr', '2Chr': '2ch 2chr', 'Ezra': 'ezr ezra', 'Neh': 'ne neh', 'Esth': 'es est esth', 'Job': 'job', 'Ps': 'ps psa', 'Prov': 'pr pro prov', 'Eccl': 'ec ecc eccl',
    'Song': 'so song sos', 'Isa': 'isa', 'Jer': 'jer', 'Lam': 'la lam', 'Ezek': 'eze ezek', 'Dan': 'da dan', 'Hos': 'ho hos', 'Joel': 'joe joel', 'Amos': 'am amo amos', 'Obad': 'ob oba obad', 'Jonah': 'jon jonah', 'Mic': 'mic',
    'Nah': 'na nah', 'Hab': 'hab', 'Zeph': 'zep zeph', 'Hag': 'hag', 'Zech': 'zec zech', 'Mal': 'mal', 'Matt': 'mt mat matt', 'Mark': 'mr mk mar mark', 'Luke': 'lu lk luk luke', 'John': 'joh jn john', 'Acts': 'ac act acts',
    'Rom': 'ro rom', '1Cor': '1co 1cor', '2Cor': '2co 2cor', 'Gal': 'ga gal', 'Eph': 'eph', 'Phil': 'php phil', 'Col': 'col', '1Thess': '1th 1thess', '2Thess': '2th 2thess', '1Tim': '1ti 1tim', '2Tim': '2ti 2tim',
    'Titus': 'tit', 'Phlm': 'phm phlm', 'Heb': 'heb', 'Jas': 'jas jam', '1Pet': '1pe 1pet', '2Pet': '2pe 2pet', '1John': '1jo 1jn 1john', '2John': '2jo 2jn 2john', '3John': '3jo 3jn 3john', 'Jude': 'jude', 'Rev': 're rev'}.items():
    for a in abbr.split(): AB[a] = o
def parse_pass(txt):
    """'Ex. 6:20' / 'nu 26:59' / '1 Chr 2:10-12' -> (book, chapter, verse) of the first verse, or None."""
    m = re.match(r'\s*((?:[1-3]\s?)?[A-Za-z]+)\.?\s*(\d+)(?::(\d+))?', txt or '')
    if not m: return None
    b = AB.get(re.sub(r'\s', '', m.group(1)).lower())
    return (b, int(m.group(2)), int(m.group(3)) if m.group(3) else 1) if b else None

ALLOWED = {'p', 'br', 'i', 'b', 'u', 'sup', 'ul', 'li', 'em', 'strong'}
TAG = re.compile(r'<(/?)([A-Za-z][\w]*)([^>]*?)(/?)>')
def clean(raw, kind):
    """TEI/ThML fragment -> (html subset, plain text, [(osis book, chap, verse)]). HTML carries only p br i b u sup ul li, a.bref[data-osis], a.xref[data-key]."""
    s = re.sub(r'<\?xml[^>]*\?>', '', raw)
    s = re.sub(r'(?s)<entryFree[^>]*>', '', s); s = s.replace('</entryFree>', '')
    s = re.sub(r'(?s)<title>.*?</title>', '', s, count=1) if kind != 'names' else s
    refs = []; out = []; pos = 0; stack = []
    ref_open = None
    for m in TAG.finditer(s):
        out.append(html.escape(html.unescape(s[pos:m.start()]), quote=False)); pos = m.end()
        close, name, attrs, selfc = m.group(1), m.group(2).lower(), m.group(3), m.group(4)
        if name == 'scripref' and ((close and not ref_open) or (not close and not re.search(r'passage=|osisRef=', attrs))):
            out.append('\x02' if close else '\x01'); continue      # Torrey: bare list of references, split below (a close tag with no open link is the end of such a list)
        if name in ('ref', 'scripref'):
            if close:
                out.append('</a>' if ref_open else ''); ref_open = None
            else:
                osis = None
                mo = re.search(r'osisRef="(?:Bible:)?([^"]+)"', attrs)
                if mo:
                    p = re.match(r'([1-3]?[A-Za-z]+)\.(\d+)\.(\d+)', mo.group(1))
                    if p: osis = (p.group(1), int(p.group(2)), int(p.group(3)))
                else:
                    mp = re.search(r'passage="([^"]+)"', attrs); osis = parse_pass(mp.group(1)) if mp else None
                    if not mp and name == 'scripref': osis = ('?', 0, 0)   # Torrey: ref text only, resolved below
                if osis and osis[0] != '?': refs.append(osis); out.append('<a class="bref" data-osis="%s.%d.%d">' % osis); ref_open = True
                else: ref_open = None; stack.append(('scripref-text', len(out)))
            continue
        if name == 'term':
            if close: out.append('</a>' if ref_open == 'term' else ''); ref_open = None
            else:
                out.append('<a class="xref" data-key="@@">'); ref_open = 'term'
            continue
        if name in ('lb',) : out.append('<br>'); continue
        if name == 'hi':
            if close: out.append('</u>' if ref_open == 'hi-u' else '</i>' if ref_open == 'hi-i' else '</b>' if ref_open == 'hi-b' else ''); ref_open = None
            else:
                r = re.search(r'rend="(\w+)"', attrs); r = r.group(1) if r else ''
                out.append('<u>' if r == 'underline' else '<i>' if r == 'italic' else '<b>'); ref_open = 'hi-u' if r == 'underline' else 'hi-i' if r == 'italic' else 'hi-b'
            continue
        if name in ('def', 'list'):
            if name == 'list': out.append('</ul>' if close else '<ul>')
            elif close: out.append('')
            continue
        if name == 'item': out.append('</li>' if close else '<li>'); continue
        if name in ALLOWED:
            if name == 'br': out.append('<br>')
            else: out.append('</%s>' % name if close else '<%s>' % name)
    out.append(html.escape(html.unescape(s[pos:]), quote=False))
    h = ''.join(out)
    # xref anchors: use their own text as the key
    h = re.sub(r'<a class="xref" data-key="@@">(.*?)</a>', lambda m: '<a class="xref" data-key="%s">%s</a>' % (html.escape(re.sub(r'<[^>]+>', '', m.group(1)).strip(), quote=True), m.group(1)), h)
    # Torrey: bare <scripRef>Ge 14:18; Ps 76:2</scripRef> lists -> one link per reference
    def torrey(m):
        parts = []; book = None
        for piece in re.split(r';', m.group(1)):
            pm = re.match(r'\s*((?:[1-3]\s?)?[A-Za-z]+)\.?\s*(\d+(?::\d+)?(?:[-–]\d+(?::\d+)?)?(?:,\d+)*)', piece)
            if pm and AB.get(re.sub(r'\s', '', pm.group(1)).lower()): book = AB[re.sub(r'\s', '', pm.group(1)).lower()]; rest = pm.group(2)
            else:
                pm2 = re.match(r'\s*(\d+(?::\d+)?(?:[-–]\d+(?::\d+)?)?(?:,\d+)*)', piece); rest = pm2.group(1) if pm2 else None
            if book and rest:
                ch = re.match(r'(\d+)(?::(\d+))?', rest)
                if ch: refs.append((book, int(ch.group(1)), int(ch.group(2) or 1)))
                parts.append('<a class="bref" data-osis="%s.%s.%s">%s</a>' % (book, ch.group(1), ch.group(2) or 1, html.escape(piece.strip()))) if ch else parts.append(html.escape(piece))
            else: parts.append(html.escape(piece))
        return '; '.join(parts)
    h = re.sub(r'(?s)\x01(.*?)\x02', lambda m: torrey(re.match(r'(.*)', html.unescape(m.group(1)))), h)
    h = re.sub(r'(\s*<br>\s*){3,}', '<br><br>', h).strip()
    h = re.sub(r'^(<br>)+', '', h)
    text = html.unescape(re.sub(r'<br>|</p>|</li>', '\n', re.sub(r'<(?!br)[^>]+>', '', re.sub(r'(?i)<br\s*/?>', '<br>', h))))
    text = re.sub(r'\n{3,}', '\n\n', re.sub(r'[ \t]+', ' ', text)).strip()
    return h, text, refs
def title_of(key, raw):
    m = re.search(r'<entryFree n="([^"]+)"', raw)
    if m: t = html.unescape(m.group(1))
    else: t = key
    if t.isupper() or t == key:
        t = ' '.join(w.capitalize() if not re.match(r"^(of|the|in|and|to|from|on|a)$", w.lower()) or i == 0 else w.lower() for i, w in enumerate(re.split(r'(?<=[ ,])', t.title()) and t.split(' ')))
        t = re.sub(r"'S\b", "'s", t); t = re.sub(r"(?<=\w)'([A-Z])", lambda m: "'" + m.group(1).lower(), t)
    return t.strip()
def load(mid):
    drv, base, kind, *_ = MODS[mid]
    rows = read_zld(str(X / base)) if drv == 'zld' else read_rawld(str(X / base))
    out = []; seen = {}
    for key, raw in rows:
        if not key or not raw.strip(): continue
        h, text, refs = clean(raw, kind)
        if not text and not refs: continue
        t = title_of(key, raw)
        out.append({'key': key, 'title': t, 'html': h, 'text': text, 'refs': refs})
    return out
if __name__ == '__main__':
    import sys
    for mid in MODS:
        e = load(mid); print(mid, len(e), sum(len(x['refs']) for x in e), 'refs')
    for mid, k in (('easton', 'AARON'), ('smith', 'AARON'), ('nave', 'JERUSALEM'), ('torrey', 'JERUSALEM'), ('hitchcock', 'AARON'), ('isbe', 'AARON')):
        x = [y for y in load(mid) if y['key'] == k][0]; print('---', mid, x['title'], x['html'][:400].replace('\n', ' '), '| TEXT:', x['text'][:150].replace('\n', ' '))
