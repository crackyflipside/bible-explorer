"""Structure-only inspector for an ePub (read-only). Prints the OPF spine and a tag/attribute skeleton of chosen files with ALL
letters masked, so no book text is revealed. Usage: python epub_inspect.py EPUB [spine|files PATTERN|skel FILE [maxlines]]"""
import sys, zipfile, re, posixpath
from html.parser import HTMLParser
ep = sys.argv[1]; cmd = sys.argv[2] if len(sys.argv) > 2 else 'spine'
z = zipfile.ZipFile(ep)
def opf_path():
    c = z.read('META-INF/container.xml').decode('utf-8', 'replace'); return re.search(r'full-path="([^"]+)"', c).group(1)
def mask(s): return re.sub(r'[A-Za-z\u00C0-\u024F\u0370-\u03FF\u0590-\u05FF]', 'x', s)
if cmd == 'spine':
    op = opf_path(); o = z.read(op).decode('utf-8', 'replace'); base = posixpath.dirname(op)
    items = dict(re.findall(r'<item\b[^>]*\bid="([^"]+)"[^>]*\bhref="([^"]+)"', o)); items.update({a: b for b, a in re.findall(r'<item\b[^>]*\bhref="([^"]+)"[^>]*\bid="([^"]+)"', o)})
    spine = re.findall(r'<itemref\b[^>]*\bidref="([^"]+)"', o)
    print('opf', op, 'items', len(items), 'spine', len(spine), 'encryption.xml' in str(z.namelist()))
    for i, s in enumerate(spine): print(i, s, items.get(s))
elif cmd == 'files':
    pat = re.compile(sys.argv[3]); 
    for n in z.namelist():
        if pat.search(n): print(n, z.getinfo(n).file_size)
elif cmd == 'imgrefs':
    from collections import Counter
    imgs = [n for n in z.namelist() if re.search(r'\.(jpe?g|png|gif|svg)$', n, re.I)]
    print('images', len(imgs), Counter(posixpath.splitext(n)[1].lower() for n in imgs))
    per = Counter(); where = {}
    for n in z.namelist():
        if not n.endswith('.xhtml'): continue
        for src in re.findall(r'<img[^>]+src="([^"]+)"', z.read(n).decode('utf-8', 'replace')):
            per[posixpath.basename(n)] += 1; where.setdefault(posixpath.basename(src), []).append(posixpath.basename(n))
    print('xhtml files with img:', len(per)); [print(' ', k, v) for k, v in per.most_common(40)]
    unref = [posixpath.basename(n) for n in imgs if posixpath.basename(n) not in where]
    print('unreferenced images', len(unref), unref[:20])
    print('sample image names', sorted(where)[:15], sorted(where)[-15:])
elif cmd == 'skel':
    name = sys.argv[3]; maxl = int(sys.argv[4]) if len(sys.argv) > 4 else 120; out = []
    class P(HTMLParser):
        def __init__(s): super().__init__(convert_charrefs=True); s.d = 0
        def handle_starttag(s, t, a):
            keep = ' '.join('%s="%s"' % (k, (mask(v) if k in ('alt', 'title') else v)) for k, v in a if k in ('class', 'id', 'href', 'epub:type', 'data-ref', 'title', 'name', 'src', 'alt'))
            out.append('  ' * s.d + '<%s %s>' % (t, keep)); s.d += 1
        def handle_endtag(s, t): s.d = max(0, s.d - 1)
        def handle_data(s, d):
            d = d.strip()
            if d: out.append('  ' * s.d + 'T:' + mask(d)[:60])
    P().feed(z.read(name).decode('utf-8', 'replace'))
    print('\n'.join(out[:maxl]))
