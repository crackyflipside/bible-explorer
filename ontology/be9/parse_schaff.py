"""BE-9: parse Philip Schaff (ed.), A Dictionary of the Bible (3rd ed., American Sunday-School Union, Philadelphia, 1880; public domain), CCEL ThML,
from the pinned file data-src/ref/be9/schaff_dictionary_of_the_bible_1880.xml (github.com/neuu-org/bible-dictionary-dataset, whose file is named
hastings_dict_bible.xml although its header shows Schaff 1880). Entries: each letter section (div1 title "A".."Z.") is split at paragraphs that
start with a bold (<strong>) headword. Output: key, title (accents/stress marks removed), sanitized HTML subset, plain text, OSIS verse refs.
Changes: ThML converted to the app's HTML subset; images dropped; front matter, appendix and indexes left out."""
import re, html, collections
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / 'data-src' / 'ref' / 'be9' / 'schaff_dictionary_of_the_bible_1880.xml'
LETTERS = set('ABCDEFGHIJKLMNOPQRSTUVWXYZ')
TAG = re.compile(r'<(/?)([A-Za-z][\w]*)([^>]*?)(/?)>')
CANON = None
def _canon():
    global CANON
    if CANON is None:
        import sqlite3
        CANON = {r[0] for r in sqlite3.connect(f'file:{ROOT}/data/bible.sqlite?mode=ro', uri=True).execute('select distinct book from verse')}
    return CANON

def disp_title(raw_head):
    t = html.unescape(re.sub(r'<[^>]+>', '', raw_head))
    t = t.replace("'", '').replace('’', '').replace('\u02b9', '')
    t = re.sub(r'\s*-\s*', '-', t)
    t = re.sub(r'\s+', ' ', t).strip(' ,;.')
    words = t.split(' ')
    out = []
    for i, w in enumerate(words):
        if re.match(r'^[IVX]+[,.]?$', w): out.append(w); continue
        lw = w.lower()
        if i > 0 and lw.strip(',;') in ('of', 'the', 'in', 'and', 'or', 'to', 'from', 'a', 'an', 'for'): out.append(lw); continue
        out.append('-'.join(p[:1].upper() + p[1:] for p in lw.split('-')))
    return ' '.join(out)

def convert(frag, stats):
    out = []; pos = 0; refs = []; astack = []; spans = []
    for m in TAG.finditer(frag):
        out.append(html.escape(html.unescape(frag[pos:m.start()]), quote=False)); pos = m.end()
        close, name, attrs = m.group(1), m.group(2).lower(), m.group(3)
        if name == 'scripref':
            if close: out.append('</a>' if astack and astack.pop() else ''); continue
            mo = re.search(r'osisRef="(?:Bible(?:\.\w+)?:)?([^"]+)"', attrs)
            ok = False
            if mo:
                p = re.match(r'([1-3]?[A-Za-z]+)\.(\d+)(?:\.(\d+))?', mo.group(1))
                if p and p.group(1) in _canon():
                    osis = '%s.%d.%d' % (p.group(1), int(p.group(2)), int(p.group(3) or 1))
                    refs.append(osis); out.append('<a class="bref" data-osis="%s">' % osis); ok = True
                elif p: stats['noncanon_ref:' + p.group(1)] += 1
            astack.append(ok); continue
        if name == 'a':
            if close: out.append('</a>' if astack and astack.pop() else ''); continue
            hb = re.search(r'scrBook=(\w+)&(?:amp;)?scrCh=(\d+)(?:&(?:amp;)?scrV=(\d+))?', attrs)
            if hb and hb.group(1) in _canon():
                osis = '%s.%d.%d' % (hb.group(1), int(hb.group(2)), int(hb.group(3) or 1))
                refs.append(osis); out.append('<a class="bref" data-osis="%s">' % osis); astack.append(True)
            else: astack.append(False)
            continue
        if name in ('strong', 'b'): out.append('</b>' if close else '<b>'); continue
        if name in ('em', 'i'): out.append('</i>' if close else '<i>'); continue
        if name == 'span':
            cls = re.search(r'class="([^"]*)"', attrs); cls = cls.group(1) if cls else ''
            if cls == 'sc':
                if close:
                    if spans and spans[-1]: out.append('</span>'); spans.pop()
                    elif spans: spans.pop()
                else:
                    out.append('<span class="sc">'); spans.append(True)
            elif not close: spans.append(False)
            elif spans and spans[-1]: out.append('</span>'); spans.pop()
            elif spans: spans.pop()
            continue
        if name in ('sup',): out.append('</sup>' if close else '<sup>'); continue
        if name == 'br': out.append('<br>'); continue
        if name == 'p': out.append('</p>' if close else '<p>'); continue
        if name in ('ol', 'ul'): out.append(('</ol>' if name == 'ol' else '</ul>') if close else ('<ol>' if name == 'ol' else '<ul>')); continue
        if name == 'li': out.append('</li>' if close else '<li>'); continue
        if name in ('blockquote',): out.append('</blockquote>' if close else '<blockquote>'); continue
        if name in ('l',): out.append('<br>' if not close else ''); continue
        # pb, img, div (illustration boxes), note, ... dropped
    out.append(html.escape(html.unescape(frag[pos:]), quote=False))
    h = re.sub(r'\s*\n\s*', ' ', ''.join(out)).strip()
    h = re.sub(r'[ \t]+', ' ', h)
    return h, refs

def plain(h):
    t = re.sub(r'(?i)<br\s*/?>|</p>|</li>|</blockquote>', '\n', h)
    return re.sub(r'\n{3,}', '\n\n', re.sub(r'[ \t]+', ' ', html.unescape(re.sub(r'<[^>]+>', '', t)))).strip()

def load():
    s = SRC.read_text(encoding='utf-8')
    stats = collections.Counter(); out = []; seen = collections.Counter()
    for a, body in re.findall(r'<div1 ([^>]*)>(.*?)</div1>', s, re.S):
        t = re.search(r'title="([^"]*)"', a); t = t.group(1).rstrip('.') if t else ''
        if t not in LETTERS: continue
        # split body into entries at <p ...><strong>
        starts = [m.start() for m in re.finditer(r'<p [^>]*>\s*<strong', body)]
        for i, st in enumerate(starts):
            chunk = body[st:starts[i + 1] if i + 1 < len(starts) else len(body)]
            # head = from first <strong> to the end of the run of <strong>/<span class="sc">or</span> items up to first '),' or head punctuation
            hm = re.match(r'\s*<p [^>]*>\s*(.*?)(?:</p>|$)', chunk, re.S)
            para = hm.group(1)
            # headword run: leading sequence of <strong>.. and 'or' connectors
            run = re.match(r'((?:\s*<strong[^>]*>.*?</strong>\s*(?:,|<span class="sc"[^>]*>\s*(?:or|and)\s*</span>)?)+)', para, re.S)
            head_html = run.group(1) if run else para[:200]
            heads = [re.sub(r'<[^>]+>', '', x) for x in re.findall(r'<strong[^>]*>(.*?)</strong>', head_html, re.S)]
            heads = [disp_title(x) for x in heads if x.strip()]
            if heads and heads[0].upper() == t and len(plain(chunk)) < 5: continue   # the letter heading itself ("A", "B.")
            title = heads[0] if heads else disp_title(head_html)
            seen[title.lower()] += 1
            key = title if seen[title.lower()] == 1 else '%s (%d)' % (title, seen[title.lower()])
            h, refs = convert(chunk, stats)
            out.append({'key': key, 'title': title, 'alt_heads': heads[1:], 'html': h, 'text': plain(h), 'refs': refs})
    return out, stats

if __name__ == '__main__':
    es, st = load()
    print('entries', len(es), 'refs', sum(len(e['refs']) for e in es), 'chars', sum(len(e['text']) for e in es))
    print(st.most_common(10))
    print([ (e['key'], e['alt_heads']) for e in es[:25]])
    for k in ('Baal', 'Aaron'):
        for e in [x for x in es if x['title'] == k][:1]:
            print('=====', e['key']); print(e['html'][:1200])
