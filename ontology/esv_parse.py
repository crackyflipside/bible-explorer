"""Parse the owner's purchased ESV Study Bible ePub (DRM-free) into data-private/ontology-esv.sqlite.
PRIVATE: everything this writes is derived from Crossway's copyrighted text, notes and images.
Personal use only; never copy into data/, templates, skills, memory, or anything shared."""
import re, zipfile, html, json, sys
from html.parser import HTMLParser
from collections import defaultdict
from common import *

EPUB = PRIV / 'esvsb.epub'
VID = re.compile(r'^v(\d{8})$')
HEAD_CLS = {'heading': 'heading', 'psalm-title': 'psalm_title', 'psalm-book': 'psalm_book', 'psalm-acrostic-title': 'acrostic', 'speaker': 'speaker', 'textual-note': 'textual_note'}
LINE_CLS = {'line', 'line-indent', 'line-indent2', 'line-group', 'line-group-after-heading', 'line-space', 'no-indent-line-space', 'psalm-doxology', 'declares'}

def text_of(s):
    s = re.sub(r'<br\s*/?>', '\n', s)
    s = re.sub(r'</(p|tr|h\d|li|div)>', '\n', s)
    s = re.sub(r'</t[dh]>', '\t', s)
    s = re.sub(r'<[^>]+>', '', s)
    s = html.unescape(s)
    s = re.sub(r'[ \u00a0]+', ' ', s)
    return '\n'.join(l.strip() for l in s.split('\n') if l.strip())

def link_refs(frag):
    """All verse links in an html fragment -> list of (start, end, label). End derived from the label's range."""
    out = []
    for m in re.finditer(r'<a href="b\d\d\.\d\d\.[^"#]*\.text\.xhtml#v(\d{8})"[^>]*>(.*?)</a>', frag, re.S):
        code, lab = m.group(1), html.unescape(re.sub('<[^>]+>', '', m.group(2))).strip()
        st = vid(code); b, c = st.split('.')[0], int(code[2:5])
        end = st
        r = re.search(r'(\d+)(?::(\d+))?\s*[–-]\s*(\d+)(?::(\d+))?\s*$', lab)
        if r:
            if r.group(4): end = '%s.%s.%s' % (b, r.group(3), r.group(4))
            elif r.group(2): end = '%s.%d.%s' % (b, c, r.group(3))
            elif re.search(r'\bch(s|apters?)?\.?\s', lab): end = '%s.%s.999' % (b, r.group(3))
            else: end = '%s.%d.%s' % (b, c, r.group(3))
        out.append((st, end, lab))
    return out

class TextParser(HTMLParser):
    def __init__(s, book):
        super().__init__(convert_charrefs=True)
        s.book = book; s.cur = None; s.buf = defaultdict(list); s.skip = 0; s.stack = []
        s.head = None; s.pending_heads = []; s.heads = []; s.marks = defaultdict(list)
        s.numbuf = None; s.next_marks = []; s.chapter = 0; s.order = []; s.woc = 0; s.para = set()
    def start_verse(s, ch, v):
        s.cur = '%s.%d.%d' % (s.book, ch, v)
        if s.cur not in s.buf: s.order.append(s.cur)
        for hd in s.pending_heads: hd['osis'] = s.cur; s.heads.append(hd)
        s.pending_heads = []
    def handle_starttag(s, tag, a):
        a = dict(a); cls = a.get('class', ''); s.stack.append((tag, cls))
        if s.skip: s.skip += 1; return
        if tag == 'p' and cls in HEAD_CLS:
            s.head = {'kind': HEAD_CLS[cls], 'text': [], 'osis': None}; return
        if tag == 'p':
            if s.cur and s.buf[s.cur]:
                s.buf[s.cur].append('\n' if cls in LINE_CLS else '\n\n')
            s.newp = True
        if tag == 'span' and cls in ('verse-num', 'chapter-num'):
            s.numbuf = (cls, []); s.skip = 1; return
        if tag == 'span' and cls in ('crossref', 'footnote', 'book-name'):
            if cls == 'footnote' and s.cur: s.fn_pending = True
            s.skip = 1
        if tag == 'a':
            href = a.get('href', '')
            m = re.search(r'#(n\d{8}(?:-\d{8})?|hs\d{8}|f\d{8}\.\d+|c\d{8}\.[a-z]+)$', href)
            if m:
                k = m.group(1)
                kind = 'note' if k[0] == 'n' else 'hs' if k.startswith('hs') else 'footnote' if k[0] == 'f' else 'xref'
                if s.cur: s.marks[s.cur].append((kind, k))
                else: s.next_marks.append((kind, k))
                if kind in ('note', 'hs') and s.skip == 0: s.skip = 1
        if tag == 'span' and cls == 'woc': s.woc += 1
    def handle_endtag(s, tag):
        tg, cls = s.stack.pop() if s.stack else (tag, '')
        if s.numbuf and tg == 'span' and cls in ('verse-num', 'chapter-num') and s.skip == 1:
            kind, nb = s.numbuf; s.numbuf = None; s.skip = 0
            n = re.sub(r'\D', '', ''.join(nb)) or '0'
            if kind == 'chapter-num': s.chapter = int(n); s.start_verse(s.chapter, 1)
            else:
                if s.chapter == 0: s.chapter = 1
                s.start_verse(s.chapter, int(n))
            for mk in s.next_marks: s.marks[s.cur].append(mk)
            s.next_marks = []
            return
        if s.skip: s.skip -= 1; return
        if tg == 'p' and s.head is not None and cls in HEAD_CLS:
            s.head['text'] = re.sub(r'\s+', ' ', ''.join(s.head['text'])).strip()
            if s.head['text']: s.pending_heads.append(s.head)
            s.head = None
        if tg == 'span' and cls == 'woc': s.woc -= 1
    def handle_data(s, d):
        if s.numbuf: s.numbuf[1].append(d); return
        if s.skip: return
        if s.head is not None: s.head['text'].append(re.sub(r'\s+', ' ', d)); return
        if s.cur: s.buf[s.cur].append(re.sub(r'[\r\n\t]+', ' ', d))
    def finish(s):
        # marks seen before a verse number (e.g. [†] right after chapter-num) belong to the current verse
        out = {}
        for o in s.order:
            t = ''.join(s.buf[o]).replace('\u00a0', ' ')
            t = re.sub(r'[ \t]+', ' ', t); t = re.sub(r' *\n *', '\n', t); t = re.sub(r'\n{3,}', '\n\n', t).strip()
            out[o] = t
        return out

def main():
    z = zipfile.ZipFile(EPUB); names = z.namelist()
    rd = lambda n: z.read(n).decode('utf-8')
    if ESV_DB.exists(): ESV_DB.unlink()
    db = connect(ESV_DB)
    db.executescript('''
    create table meta(k text primary key, v text);
    create table esv_verse(osis text primary key, book text, chapter int, verse int, ord int, text text, para_start int);
    create table esv_heading(id text primary key, osis text, kind text, text text, seq int);
    create table esv_footnote(id text primary key, osis text, text text);
    create table esv_xref(id text, from_osis text, to_start text, to_end text, label text);
    create table study_note(id text primary key, start_osis text, end_osis text, kind text, level int, book text, title text, text text, html_file text);
    create table note_link(note_id text, to_start text, to_end text, label text);
    create table article(id text primary key, kind text, book text, title text, file text);
    create table article_section(id text primary key, article_id text, seq int, title text, text text);
    create table article_link(section_id text, to_start text, to_end text, label text);
    create table media(id text primary key, kind text, title text, era text, caption text, table_text text, image text, book text, anchor_osis text, context text, file text);
    create table media_link(media_id text, to_start text, to_end text, label text);
    create table verse_mark(osis text, kind text, ref text);
    ''')
    meta = {'source': 'ESV Study Bible (Crossway, 2016 ePub), owner\'s purchased copy', 'license': 'Copyright Crossway. Personal, non-public use only.', 'epub_sha256': '979f95f69526efd145c30877baabfab22cea31880e1d37549852ea78f2251ca4', 'parser': 'esv_parse.py ' + BUILD_VERSION}
    db.executemany('insert into meta values(?,?)', meta.items())
    # ---------- Bible text
    texts = sorted(n for n in names if n.endswith('.text.xhtml'))
    by_book = defaultdict(list)
    for n in texts: by_book[int(n.split('/')[-1][1:3])].append(n)
    ordn = 0; hseq = 0
    for bno in sorted(by_book):
        book = OSIS[bno - 1]; p = TextParser(book)
        for n in sorted(by_book[bno]): p.feed(rd(n))
        out = p.finish()
        for o, t in out.items():
            ordn += 1; _, c, v = o.split('.')
            db.execute('insert or replace into esv_verse values(?,?,?,?,?,?,?)', (o, book, int(c), int(v), ordn, t, 0))
        for hd in p.heads:
            hseq += 1; db.execute('insert into esv_heading values(?,?,?,?,?)', ('hd:%s:%d' % (hd['osis'], hseq), hd['osis'], hd['kind'], hd['text'], hseq))
        for o, mks in p.marks.items():
            for k, r in mks: db.execute('insert into verse_mark values(?,?,?)', (o, k, r))
    # ---------- footnotes
    for n in names:
        if not n.endswith('.footnotes.xhtml'): continue
        s = rd(n)
        for m in re.finditer(r'<h4 class="new-note" id="f(\d{8})\.(\d+)">.*?</h4>\s*<p class="note">(.*?)</p>', s, re.S):
            body = re.sub(r'^\s*<span>\s*<a [^>]*>\[\d+\]</a>\s*<span class="footnote-ref">[^<]*</span>\s*', '', m.group(3))
            db.execute('insert or replace into esv_footnote values(?,?,?)', ('fn:%s.%s' % (vid(m.group(1)), m.group(2)), vid(m.group(1)), text_of(body)))
    # ---------- cross references
    for n in names:
        if not n.endswith('.crossrefs.xhtml'): continue
        s = rd(n)
        for m in re.finditer(r'<p class="crossref">(.*?)</p>', s, re.S):
            frag = m.group(1)
            parts = re.split(r'(<span class="crossref-letter"><a [^>]*id="c(\d{8})\.([a-z]+)"[^>]*>[a-z]+</a></span>)', frag)
            i = 1
            while i < len(parts):
                code, let, seg = parts[i + 1], parts[i + 2], parts[i + 3] if i + 3 < len(parts) else ''
                for st, en, lab in link_refs(seg):
                    db.execute('insert into esv_xref values(?,?,?,?,?)', ('cr:%s.%s' % (vid(code), let), vid(code), st, en, lab))
                i += 4
    # ---------- study notes (+ media inside study notes)
    def handle_objects(s, file, book, context):
        for m in re.finditer(r'<div class="object (map|chart|diagram|illustration)">(.*?)</div>', s, re.S):
            kind, body = m.group(1), m.group(2)
            hid = re.search(r'<h[2-4](?: [^>]*?id="([^"]+)")?[^>]*>(.*?)</h[2-4]>', body, re.S)
            mid = (hid.group(1) if hid and hid.group(1) else kind + '-' + h(file, body[:300])).replace('-resource', '')
            title = text_of(hid.group(2)) if hid else ''
            era = re.search(r'<p class="era">(.*?)</p>', body, re.S); cap = re.findall(r'<p class="caption">(.*?)</p>', body, re.S)
            img = re.search(r'<img [^>]*src="\.\./Images/([^"]+)"', body); tab = re.search(r'<table.*?</table>', body, re.S)
            # anchor: nearest preceding study-note id in this file
            prev = [x for x in re.finditer(r'id="n(\d{8})(?:-(\d{8}))?"', s[:m.start()])]
            anchor = vid(prev[-1].group(1)) if prev else None
            row = (('media:' + mid), kind, title, text_of(era.group(1)) if era else None, '\n'.join(text_of(c) for c in cap) or None,
                   text_of(tab.group(0)) if tab else None, img.group(1) if img else None, book, anchor, context, file.split('/')[-1])
            old = db.execute('select context from media where id=?', (row[0],)).fetchone()
            if old and old[0] != 'resource' : continue
            db.execute('insert or replace into media values(?,?,?,?,?,?,?,?,?,?,?)', row)
            db.execute('delete from media_link where media_id=?', (row[0],))
            for st, en, lab in link_refs(body): db.execute('insert into media_link values(?,?,?,?)', (row[0], st, en, lab))
    for n in sorted(names):
        if not n.endswith('.studynotes.xhtml'): continue
        s = rd(n); book = OSIS[int(n.split('/')[-1][1:3]) - 1]
        handle_objects(s, n, book, 'study_notes')
        s2 = re.sub(r'<div class="object.*?</div>', '', s, flags=re.S)
        paras = re.findall(r'<p class="([^"]*)"(?: id="([^"]*)")?>(.*?)</p>', s2, re.S)
        cur = None
        for cls, pid, body in paras:
            if pid and re.match(r'n\d{8}', pid):
                a = re.match(r'n(\d{8})(?:-(\d{8}))?', pid)
                st = vid(a.group(1)); en = vid(a.group(2)) if a.group(2) else st
                lvl = int(cls[-1]) if cls.startswith('outline-') else 0
                t = re.search(r'<span class="outline-\d">(?:<strong>.*?</strong>\s*<strong>.*?</strong>\s*)?(.*?)</span>', body, re.S)
                title = text_of(re.sub(r'<strong><small>.*?</small></strong>\s*<strong>.*?</strong>', '', t.group(1))) if t else None
                body2 = re.sub(r'^\s*(<span class="outline-\d">)?\s*<strong><small>[^<]*</small></strong>\s*<strong>.*?</strong>\s*', '', body, flags=re.S)
                cur = 'note:' + pid[1:]
                if db.execute('select 1 from study_note where id=?', (cur,)).fetchone(): cur = cur + '#' + h(n, body)
                db.execute('insert into study_note values(?,?,?,?,?,?,?,?,?)', (cur, st, en, 'outline' if lvl else 'study', lvl, book, title, text_of(body2), n.split('/')[-1]))
                for x in link_refs(body2): db.execute('insert into note_link values(?,?,?,?)', (cur,) + x)
            elif cur and cls in ('normal', 'no-indent', 'study-note', 'indent', 'block-quote'):
                db.execute("update study_note set text = text || char(10) || ? where id=?", (text_of(body), cur))
                for x in link_refs(body): db.execute('insert into note_link values(?,?,?,?)', (cur,) + x)
    # ---------- History of Salvation notes (d311–d339 area)
    for n in sorted(names):
        if not re.search(r'/d3\d\d\.resources', n): continue
        s = rd(n)
        for m in re.finditer(r'<div class="note" id="hs(\d{8})">(.*?)</div>', s, re.S):
            st = vid(m.group(1)); body = re.sub(r'^\s*<p[^>]*>\s*<strong>.*?</strong>\s*', '', m.group(2), flags=re.S)
            nid = 'note:hs' + m.group(1)
            if db.execute('select 1 from study_note where id=?', (nid,)).fetchone(): continue
            db.execute('insert into study_note values(?,?,?,?,?,?,?,?,?)', (nid, st, st, 'history_of_salvation', 0, st.split('.')[0], None, text_of(body), n.split('/')[-1]))
            for x in link_refs(body): db.execute('insert into note_link values(?,?,?,?)', (nid,) + x)
    # ---------- introductions and articles
    def sections(s, aid):
        s = re.sub(r'<div class="object.*?</div>', '', s, flags=re.S)
        chunks = re.split(r'<h2[^>]*>(.*?)</h2>', s, flags=re.S)
        out = [('Introduction', chunks[0])] + [(text_of(chunks[i]), chunks[i + 1]) for i in range(1, len(chunks) - 1, 2)]
        for i, (t, body) in enumerate(out):
            body_t = text_of(re.sub(r'<h1.*?</h1>', '', body, flags=re.S))
            if len(body_t) < 40: continue
            sid = '%s#s%02d' % (aid, i)
            db.execute('insert or replace into article_section values(?,?,?,?,?)', (sid, aid, i, t, body_t))
            for x in link_refs(body): db.execute('insert into article_link values(?,?,?,?)', (sid,) + x)
    for n in sorted(names):
        f = n.split('/')[-1]
        if f.endswith('.intros.xhtml'):
            s = rd(n); book = OSIS[int(f[1:3]) - 1]; aid = 'article:intro-' + book.lower()
            ttl = text_of(re.search(r'<h1[^>]*>(.*?)</h1>', s, re.S).group(1))
            db.execute('insert or replace into article values(?,?,?,?,?)', (aid, 'book_introduction', book, ttl, f))
            sections(s, aid); handle_objects(s, n, book, 'introduction')
        elif re.match(r'[acd]\d+\.resources\.xhtml', f):
            s = rd(n); num = int(re.sub(r'\D', '', f.split('.')[0]))
            h1 = re.search(r'<h1[^>]*>(.*?)</h1>', s, re.S)
            bk = None
            mm = re.search(r'id="(?:map|chart|diagram|illustration)-(\d\d)-', s)
            if mm and 1 <= int(mm.group(1)) <= 66: bk = OSIS[int(mm.group(1)) - 1]
            handle_objects(s, n, bk, 'resource')
            ttl = text_of(h1.group(1)) if h1 else ''
            if h1 and (8 <= num <= 17 or 247 <= num <= 253 or 297 <= num <= 311) :
                aid = 'article:' + slug(ttl)[:60]
                db.execute('insert or replace into article values(?,?,?,?,?)', (aid, 'section_introduction' if 'Introduction to' in ttl else 'article', None, ttl, f))
                sections(s, aid)
    db.commit()
    for t in ['esv_verse', 'esv_heading', 'esv_footnote', 'esv_xref', 'study_note', 'note_link', 'article', 'article_section', 'media', 'media_link', 'verse_mark']:
        print(t, db.execute('select count(*) from ' + t).fetchone()[0])

if __name__ == '__main__': main()
