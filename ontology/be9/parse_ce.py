"""BE-9: parse the Catholic Encyclopedia (1907-1913; public domain in the US) from the pinned Wikisource extract
data-src/ref/be9/wikisource_catholic_encyclopedia_1913_pages.xml (pages titled "Catholic Encyclopedia (1913)/...", taken from the enwikisource
pages-articles multistream dump of 1 Dec 2026 by HTTP range requests; only the streams holding CE pages were downloaded).
Wikitext -> the app's HTML subset. Output per article: key (Wikisource subpage title), title, html, text, contributor, volume.
Changes: wikitext markup converted to HTML subset; the {{CE13}} navigation header removed (contributor and volume kept as metadata);
images, page-scan tags and category links removed; scripture citations written with Roman numerals ("Ex., vii, 7") left as printed text."""
import re, html, collections
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / 'data-src' / 'ref' / 'be9' / 'wikisource_catholic_encyclopedia_1913_pages.xml'

def pages():
    s = SRC.read_text(encoding='utf-8')
    D = {}; redir = {}
    for p in re.findall(r'<page>(.*?)</page>', s, re.S):
        t = html.unescape(re.search(r'<title>(.*?)</title>', p).group(1))
        if '/' not in t: continue
        t = t.split('/', 1)[1]
        m = re.search(r'<text[^>]*>(.*?)</text>', p, re.S); x = html.unescape(m.group(1)) if m else ''
        r = re.match(r'\s*#redirect\s*:?\s*\[\[([^\]|#]+)', x, re.I)
        if r: redir[t] = r.group(1).strip().split('/', 1)[-1]
        else: D[t] = x
    return D, redir

def _split_top(s, sep='|'):
    out = []; depth = 0; cur = ''
    i = 0
    while i < len(s):
        if s.startswith('{{', i) or s.startswith('[[', i): depth += 1; cur += s[i:i + 2]; i += 2; continue
        if s.startswith('}}', i) or s.startswith(']]', i): depth -= 1; cur += s[i:i + 2]; i += 2; continue
        if s[i] == sep and depth == 0: out.append(cur); cur = ''; i += 1; continue
        cur += s[i]; i += 1
    out.append(cur); return out

def _templates(x, fn):
    """replace innermost {{...}} templates with fn(inner) repeatedly"""
    pat = re.compile(r'\{\{([^{}]*)\}\}', re.S)
    for _ in range(20):
        x2 = pat.sub(lambda m: fn(m.group(1)), x)
        if x2 == x: break
        x = x2
    return x

def header_meta(x):
    m = re.search(r'\{\{\s*CE13\b(.*?)\n\}\}', x, re.S)
    meta = {}
    if m:
        for part in _split_top(m.group(1)):
            if '=' in part:
                k, v = part.split('=', 1); meta[k.strip().lower()] = v.strip()
    return meta

def convert(x, art_titles, stats):
    meta = header_meta(x)
    x = re.sub(r'\{\{\s*CE13\b.*?\n\}\}', '', x, count=1, flags=re.S)
    x = re.sub(r'(?is)<ref[^>]*>.*?</ref>', '', x); x = re.sub(r'(?is)<ref[^>]*/>', '', x)
    x = re.sub(r'(?is)<pages[^>]*/?>', '', x)
    x = re.sub(r'(?s)\[\[(?:Category|File|Image):[^\]]*\]\]', '', x, flags=re.I)
    def tpl(inner):
        parts = _split_top(inner); name = parts[0].strip().lower(); args = [a.strip() for a in parts[1:]]
        pos = [a for a in args if '=' not in a.split('\n')[0][:30]]
        if name in ('greek', 'polytonic', 'hebrew') and pos: return pos[0]
        if name in ('sc', 'smallcaps', 'small-caps', 'asc'): stats['tpl_sc'] += 1; return '<span class="sc">%s</span>' % (pos[0] if pos else '')
        if name == 'sup': return '<sup>%s</sup>' % (pos[0] if pos else '')
        if name in ('ce lkpl', 'ce article link', 'ce lksc'):
            tgt = pos[0] if pos else ''; disp = pos[1] if len(pos) > 1 else tgt
            if tgt in art_titles:
                return '<a class="xref" data-key="%s">%s</a>' % (html.escape(tgt, quote=True), disp)
            return disp
        if name in ('smaller', 'fine', 'c', 'right', 'larger', 'x-larger', 'big', 'xx-larger'): return pos[0] if pos else ''
        if name in ("'",): return "'"
        stats['tpl_drop:' + name[:25]] += 1
        return ''
    x = _templates(x, tpl)
    # tables: keep as lines
    x = re.sub(r'(?m)^\{\|.*$', '', x); x = re.sub(r'(?m)^\|\}.*$', '', x); x = re.sub(r'(?m)^\|-.*$', '', x)
    x = re.sub(r'(?m)^[!|]\s*', '', x)
    x = re.sub(r'\|\||!!', '  ', x)
    # files
    x = re.sub(r'\[\[(?:File|Image):[^\]]*\]\]', '', x, flags=re.I)
    # links
    def lk(m):
        inner = m.group(1); parts = inner.split('|', 1)
        tgt = parts[0].strip(); disp = parts[1].strip() if len(parts) > 1 else tgt
        if ':' in tgt and not tgt.startswith(('Catholic Encyclopedia (1913)', 'Catholic Encyclopedia (1913)'.lower())):
            pre = tgt.split(':', 1)[0].lower()
            if pre in ('category', 'file', 'image'): return ''
        t2 = tgt.split('/', 1)[1] if tgt.lower().startswith('catholic encyclopedia (1913)/') else None
        if t2 and t2 in art_titles: return '\x01%s\x02%s\x03' % (t2, disp)
        return disp
    x = re.sub(r'\[\[([^\]]*)\]\]', lk, x)
    x = re.sub(r'\[(?:https?://\S+)\s+([^\]]*)\]', r'\1', x)
    x = re.sub(r'\[(?:https?://\S+)\]', '', x)
    # bold/italic
    x = re.sub(r"'''''(.*?)'''''", r'<b><i>\1</i></b>', x, flags=re.S)
    x = re.sub(r"'''(.*?)'''", r'<b>\1</b>', x, flags=re.S)
    x = re.sub(r"''(.*?)''", r'<i>\1</i>', x, flags=re.S)
    # headings -> bold paragraph
    x = re.sub(r'(?m)^\s*(={2,6})\s*(.*?)\s*\1\s*$', r'\n\n<p class="tsh"><b>\2</b></p>\n\n', x)
    # lists
    lines = x.split('\n'); outl = []; inlist = False
    for ln in lines:
        m = re.match(r'^\s*([*#:;]+)\s*(.*)$', ln)
        if m:
            if not inlist: outl.append('<ul>'); inlist = True
            outl.append('<li>' + m.group(2) + '</li>')
        else:
            if inlist: outl.append('</ul>'); inlist = False
            outl.append(ln)
    if inlist: outl.append('</ul>')
    x = '\n'.join(outl)
    # paragraphs
    paras = re.split(r'\n\s*\n+', x); hp = []
    for p in paras:
        p = p.strip()
        if not p: continue
        if p.startswith(('<ul>', '<p class="tsh"', '<blockquote')): hp.append(p)
        else: hp.append('<p>' + p.replace('\n', ' ') + '</p>')
    h = '\n'.join(hp)
    # html tags allowed
    def tagf(m):
        close, name = m.group(1), m.group(2).lower()
        if name in ('p', 'br', 'i', 'b', 'u', 'sup', 'ul', 'ol', 'li', 'blockquote', 'span', 'small', 'center', 'dd'):
            if name in ('small', 'center'): name = 'span'
            if name == 'dd': return '</li>' if close else '<li>'
            return m.group(0) if name == 'p' and 'class' in m.group(0) else ('</%s>' % name if close else '<%s>' % name)
        return ''
    h = re.sub(r'<(/?)([A-Za-z][\w]*)[^>]*>', tagf, h)
    h = html.unescape(h)
    # escape stray text? texts already plain; escape & and < that are not tags
    h = re.sub(r'&(?!(?:amp|lt|gt|quot|#\d+);)', '&amp;', h)
    h = re.sub('\x01(.*?)\x02(.*?)\x03', lambda m: '<a class="xref" data-key="%s">%s</a>' % (html.escape(m.group(1), quote=True), m.group(2)), h, flags=re.S)
    h = re.sub(r'[ \t]+', ' ', h)
    return h.strip(), meta

def plain(h):
    t = re.sub(r'(?i)<br\s*/?>|</p>|</li>|</blockquote>', '\n', h)
    return re.sub(r'\n{3,}', '\n\n', re.sub(r'[ \t]+', ' ', html.unescape(re.sub(r'<[^>]+>', '', t)))).strip()

def _resolve(x, stats):
    if '<pages' not in x: return x, False
    try:
        import ce_transclude as T
    except ImportError:
        from . import ce_transclude as T
    x2, info = T.resolve(x)
    stats['transcluded'] += 1
    lev = {q for i in info for q in i['quality']}
    if lev & {'0', '1', '2', None}: stats['transcluded_not_fully_proofread'] += 1
    return x2, True

def stub_reason(t, txt, meta):
    """Wikisource CE stubs: incomplete articles cut off mid-sentence, cross-reference stubs ("X. See Y."), hub pages whose text is in
    subarticles, and one-line notices about Catholic titular/curial sees. Short but complete entries (e.g. "Achaicus") are kept."""
    body = txt.strip().strip('\u200e').strip()
    notes = meta.get('notes', '')
    if len(body) < 5 or 'in subarticles' in notes: return 'hub page (text in subarticles)'
    if len(body) < 250 and (re.search(r'[,;:]\s*$', body) or re.search(r'\(cf\.\s*(?:Heb|Gr|Greek|Hebrew)\.\s*$', body)): return 'incomplete on Wikisource'
    if len(body) < 250 and re.search(r'\bSee\s+(?:St\.\s+)?[A-Z][^.]*\.?\s*$', body): return 'cross-reference stub'
    if t in TITULAR_ONLY: return 'titular-see notice'
    if len(body) < 200 and ('(see Pentateuch)' in body or '(q.v.)' in body or 'Pentateuch' in body): return 'cross-reference stub'
    return None

TITULAR_ONLY = {'Babylon'}   # CE "Babylon" is a one-line notice about a Latin archbishopric; the biblical city is in "Babylonia"

SEE_LINE = re.compile(r'\bSee\s+(?:<[^>]+>)*([A-Z][^.<]{1,60}?)(?:</[^>]+>)*\.?\s*$')

def load(select=None):
    """Returns articles. Articles whose text is under 300 characters (Wikisource cross-reference stubs such as "Exodus ... (see Pentateuch)",
    hub pages like "Jerusalem" whose text is in subarticles, or short notices about titular sees) are left out and listed in stats."""
    D, redir = pages()
    titles = set(D)
    stats = collections.Counter(); out = []; dropped = []
    for t, x in D.items():
        if select is not None and t not in select: continue
        x, tr = _resolve(x, stats)
        x = re.sub(r'(?i)\{\{\s*Raw image\s*\|[^}]*\}\}', '', x)
        x = re.sub(r'<div class=indented-page>|</div>', '', x)
        h, meta = convert(x, titles, stats)
        contrib = re.sub(r'\[\[([^\]|]*\|)?([^\]]*)\]\]', r'\2', meta.get('contributor', '')).strip()
        txt = plain(h)
        why = stub_reason(t, txt, meta)
        if why:
            dropped.append((t, len(txt), why, txt[:150].replace('\n', ' '))); stats['dropped:' + why] += 1; continue
        out.append({'key': t, 'title': t, 'html': h, 'text': txt, 'contributor': contrib, 'volume': meta.get('volume', ''), 'refs': [], 'transcluded': tr})
    stats_dropped = dropped
    load.dropped = dropped
    return out, stats, redir

if __name__ == '__main__':
    out, st, redir = load()
    print(len(out), 'articles;', len(redir), 'redirects')
    print(st.most_common(25))
    for k in ('Moses', 'King David'):
        e = [x for x in out if x['key'] == k][0]
        print('=====', k, e['contributor'], e['volume']); print(e['html'][:1500])
