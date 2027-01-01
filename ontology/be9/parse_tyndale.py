"""BE-9: parse the Tyndale Open Bible Dictionary (2023, CC BY-SA 4.0) from the pinned zip in data-src/ref/be9/ into clean entries:
key, title, sanitized HTML subset (p br i b u sup ul li, a.bref[data-osis], a.xref[data-key]), plain text, verse refs (OSIS).
Changes from the source (for the CC BY-SA change statement): XML markup converted to the app's HTML subset; embedded text boxes and charts
inlined; picture/map includes replaced by their captions (image files are not in the download); verse links mapped to the app's OSIS book codes
(apocrypha refs kept as plain text); internal article links turned into a.xref; '*' NLT-spelling markers on titles removed.
Usage: python3 ontology/be9/parse_tyndale.py   (prints counts)"""
import re, html, zipfile, io, collections
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
ZIP = ROOT / 'data-src' / 'ref' / 'be9' / 'TyndaleOpenBibleDictionary.zip'
BOOKS = {'Gen': 'Gen', 'Exod': 'Exod', 'Lev': 'Lev', 'Num': 'Num', 'Deut': 'Deut', 'Josh': 'Josh', 'Jos': 'Josh', 'Judg': 'Judg', 'Ruth': 'Ruth', '1Sam': '1Sam', '2Sam': '2Sam',
         '1Kgs': '1Kgs', '2Kgs': '2Kgs', '1Chr': '1Chr', '2Chr': '2Chr', 'Ezra': 'Ezra', 'Neh': 'Neh', 'Esth': 'Esth', 'Esther': 'Esth', 'Job': 'Job', 'Ps': 'Ps', 'Pr': 'Prov',
         'Eccl': 'Eccl', 'Song': 'Song', 'Isa': 'Isa', 'Jer': 'Jer', 'Lam': 'Lam', 'Ezek': 'Ezek', 'Dan': 'Dan', 'Hos': 'Hos', 'Joel': 'Joel', 'Amos': 'Amos', 'Obad': 'Obad',
         'Jon': 'Jonah', 'Mic': 'Mic', 'Nah': 'Nah', 'Hab': 'Hab', 'Zeph': 'Zeph', 'Hagg': 'Hag', 'Zech': 'Zech', 'Mal': 'Mal', 'Matt': 'Matt', 'Mt': 'Matt', 'Mark': 'Mark', 'Luke': 'Luke',
         'John': 'John', 'Acts': 'Acts', 'Rom': 'Rom', '1Cor': '1Cor', '2Cor': '2Cor', 'Gal': 'Gal', 'Eph': 'Eph', 'Phil': 'Phil', 'Col': 'Col', '1Thes': '1Thess', '2Thes': '2Thess',
         '1Tim': '1Tim', '2Tim': '2Tim', 'Titus': 'Titus', 'Phlm': 'Phlm', 'Heb': 'Heb', 'Jas': 'Jas', '1Pet': '1Pet', '2Pet': '2Pet', '1Jn': '1John', '2Jn': '2John', '3Jn': '3John',
         'Jude': 'Jude', 'Rev': 'Rev'}
TAG = re.compile(r'<(/?)([A-Za-z][\w-]*)([^>]*?)(/?)>')

def _read(z, name):
    return z.read(name).decode('utf-8-sig')

def _items(xml, typename=None):
    out = {}
    for m in re.finditer(r'<item ([^>]*)>(.*?)</item>', xml, re.S):
        attrs = dict(re.findall(r'(\w+)="([^"]*)"', m.group(1)))
        if typename and attrs.get('typename') != typename: continue
        out[attrs.get('name')] = m.group(2)
    return out

class Conv:
    def __init__(self, boxes, charts, maps, pics, art_names):
        self.boxes, self.charts, self.maps, self.pics, self.art_names = boxes, charts, maps, pics, art_names
        self.stats = collections.Counter()
    def convert(self, body, depth=0):
        s = body
        out = []; pos = 0; stack = []; refs = []; astack = []
        for m in TAG.finditer(s):
            out.append(html.escape(html.unescape(s[pos:m.start()]), quote=False)); pos = m.end()
            close, name, attrs = m.group(1), m.group(2).lower(), m.group(3)
            if name == 'a':
                if close:
                    out.append('</a>' if astack and astack.pop() else '')
                else:
                    hb = re.search(r'href="\?bref=([^"]*)"', attrs); hi = re.search(r'href="\?item=([^"]*)"', attrs)
                    if hb:
                        ref = hb.group(1); bk = ref.split('.')[0]; nums = ref[len(bk) + 1:]
                        nm = re.match(r'(\d+)(?:\.(\d+))?', nums)
                        if bk in BOOKS and nm:
                            osis = '%s.%d.%d' % (BOOKS[bk], int(nm.group(1)), int(nm.group(2) or 1))
                            refs.append(osis); out.append('<a class="bref" data-osis="%s">' % osis); astack.append(True)
                        else:
                            self.stats['apocrypha_or_unmapped_ref:' + bk] += 1; astack.append(False)
                    elif hi:
                        key = re.sub(r'_Article_TyndaleOpenBibleDictionary$', '', hi.group(1))
                        if key in self.art_names:
                            out.append('<a class="xref" data-key="%s">' % html.escape(key, quote=True)); astack.append(True)
                        else: astack.append(False)
                    else: astack.append(False)
                continue
            if name == 'include_items' and not close:
                src = re.search(r'src="([^"]+)"', attrs); nm = re.search(r'name="([^"]+)"', attrs)
                src = src.group(1) if src else ''; nm = nm.group(1) if nm else ''
                if depth > 3: continue
                if 'Textboxes' in src and nm in self.boxes:
                    self.stats['textbox'] += 1
                    h, r = self.convert(self.boxes[nm], depth + 1); refs += r
                    out.append('<div class="tbox">' + h + '</div>')
                elif 'Charts' in src and nm in self.charts:
                    self.stats['chart'] += 1
                    h, r = self.convert(self.charts[nm], depth + 1); refs += r
                    out.append('<div class="tchart">' + h + '</div>')
                elif 'Maps' in src and nm in self.maps:
                    self.stats['map_caption'] += 1
                    cap = re.search(r'<p class="caption-head">(.*?)</p>', self.maps[nm], re.S); ct = re.search(r'<p class="caption-text">(.*?)</p>', self.maps[nm], re.S)
                    txt = ' — '.join(re.sub(r'<[^>]+>', '', x.group(1)).strip() for x in (cap, ct) if x)
                    out.append('<p class="tcap"><i>Map: %s</i></p>' % html.escape(html.unescape(txt), quote=False))
                elif 'Pictures' in src and nm in self.pics:
                    self.stats['picture_caption'] += 1
                    cap = re.search(r'<p class="caption-head">(.*?)</p>', self.pics[nm], re.S)
                    txt = re.sub(r'<[^>]+>', '', cap.group(1)).strip() if cap else nm
                    out.append('<p class="tcap"><i>Illustration: %s</i></p>' % html.escape(html.unescape(txt), quote=False))
                else: self.stats['include_missing'] += 1
                continue
            if name == 'span':
                cls = re.search(r'class="([^"]*)"', attrs); cls = cls.group(1) if cls else ''
                if close: out.append(stack.pop() if stack else '')
                else:
                    if 'ital' in cls or cls in ('hebrew', 'greek'): out.append('<i>'); stack.append('</i>')
                    elif cls in ('bold',): out.append('<b>'); stack.append('</b>')
                    elif cls in ('sup',): out.append('<sup>'); stack.append('</sup>')
                    else: stack.append('')
                continue
            if name in ('i', 'em'): out.append('</i>' if close else '<i>'); continue
            if name in ('b', 'strong'): out.append('</b>' if close else '<b>'); continue
            if name in ('sup',): out.append('</sup>' if close else '<sup>'); continue
            if name in ('br',): out.append('<br>'); continue
            if name == 'p':
                cls = re.search(r'class="([^"]*)"', attrs); cls = cls.group(1) if cls else ''
                if close: out.append('</p>')
                elif cls in ('h1',): out.append('<p class="th">')      # article heading (repeats the title)
                elif cls in ('h2', 'h3', 'h4', 'h5', 'h2-list'): out.append('<p class="tsh">')
                else: out.append('<p>')
                continue
            if name in ('ul', 'ol'): out.append('</ul>' if close else '<ul>'); continue
            if name == 'li': out.append('</li>' if close else '<li>'); continue
            if name in ('table',): out.append('</table>' if close else '<table>'); continue
            if name in ('tr', 'td', 'th'): out.append('</%s>' % name if close else '<%s>' % name); continue
            # everything else (body, title, div, img, ...) is dropped
        out.append(html.escape(html.unescape(s[pos:]), quote=False))
        h = ''.join(out)
        h = re.sub(r'[ \t]+', ' ', h)
        h = re.sub(r'\s*\n\s*', ' ', h).strip()
        return h, refs

def plain(h):
    t = re.sub(r'(?i)<br\s*/?>|</p>|</li>|</tr>|</div>', '\n', h)
    t = html.unescape(re.sub(r'<[^>]+>', '', t))
    return re.sub(r'\n{3,}', '\n\n', re.sub(r'[ \t]+', ' ', t)).strip()

def clean_title(t):
    t = html.unescape(re.sub(r'<[^>]+>', '', t)).replace('*', '')
    return re.sub(r'\s+', ' ', t).strip()

def load():
    z = zipfile.ZipFile(ZIP)
    names = z.namelist()
    arts = {}
    order = []
    for n in sorted(names):
        if re.match(r'Articles/[^/]+\.xml$', n):
            for k, v in _items(_read(z, n), 'Article').items():
                arts[k] = v; order.append(k)
    def grab(path, typ):
        n = [x for x in names if x.endswith(path)]
        return _items(_read(z, n[0]), typ) if n else {}
    boxes = grab('Textboxes/Textboxes.xml', 'Textbox'); charts = grab('Charts/Charts.xml', 'Chart')
    maps = grab('Maps/Maps.xml', 'Map'); pics = grab('Pictures/Pictures.xml', 'Picture')
    conv = Conv(boxes, charts, maps, pics, set(arts))
    out = []
    for k in order:
        v = arts[k]
        tm = re.search(r'<title>(.*?)</title>', v, re.S); title = clean_title(tm.group(1)) if tm else k
        bm = re.search(r'<body>(.*?)</body>', v, re.S); body = bm.group(1) if bm else v
        # drop the leading heading paragraph that repeats the title
        body = re.sub(r'^\s*<p class="h1">.*?</p>', '', body, count=1, flags=re.S)
        h, refs = conv.convert(body)
        out.append({'key': k, 'title': title, 'html': h, 'text': plain(h), 'refs': refs})
    return out, conv.stats

if __name__ == '__main__':
    es, st = load()
    print('articles', len(es), 'refs', sum(len(e['refs']) for e in es), 'chars', sum(len(e['text']) for e in es))
    print(st.most_common(30))
    for k in ('Aaron', 'AbelPerson', 'AbelPlace'):
        e = [x for x in es if x['key'] == k][0]
        print('=====', k, '|', e['title']); print(e['html'][:900])
