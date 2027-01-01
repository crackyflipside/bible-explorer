#!/usr/bin/env python3
"""ESV Study Bible ePub importer (standalone, Python 3.9+ stdlib only; identical on the test machine and on the owner's PC).

Reads the owner's own DRM-free ePub IN PLACE (opened read-only as a zip; never modified) and writes a PRIVATE SQLite file
(default <project>/data-private/esv.sqlite) plus extracted study-Bible images (default <project>/data-private/esvsb-media/).
Output is personal, local-only data: never commit, publish, template or share it. data-private/ is git-ignored.

Commands
  python esvsb_epub.py import EPUB [--out DB] [--media DIR] [--places BIBLE_SQLITE] [--no-media] [--no-extract]
  python esvsb_epub.py check  [--out DB] [--kjv BIBLE_SQLITE]     # counts, refs missing vs KJV, masked spot checks

OUTPUT SCHEMA (version esvsb-1.2; this docstring + SCHEMA below are the definition; SCHEMA.md "ESV Study Bible private db" mirrors it)
  meta(k, v)                      source, notice, epub_name/size, imported_at, schema_version, importer, counts
  esv_verse(osis PK, book, chapter, verse, text, source)          ESV text keyed by OSIS ref (e.g. John.3.16), unchanged words
  esv_title(osis PK, text, source)                                 Psalm superscriptions, keyed to the verse they precede
  esv_note(id PK, start_osis, end_osis, kind, anchor, file, text, source)   study notes with their verse range (kind = note class)
  esv_media(id PK, file, rel_path, kind, title, caption, era, alt, credit, book, start_osis, end_osis, source_xhtml,
            bytes, width, height, context_json, source)            images (maps, charts, timelines, illustrations, photos)
  esv_media_place(media_id, place_id, name)                        place names found in a caption, linked to bible.sqlite place ids
  esv_fts / esv_note_fts / esv_media_fts                           FTS5 indexes over verse text, note text, media title+caption
Every row carries source = 'ESV Study Bible (Crossway 2016)'.

ePub layout this parser expects (inspected on the PC with all letters masked):
  OEBPS/Text/bNN.PP.<Book>.text.xhtml        verse anchors id=vBBCCCVVV on <p class=heading>, <span class=verse-num> or <p>
  OEBPS/Text/bNN.PP.<Book>.studynotes.xhtml  notes <p id="nBBCCCVVV[-BBCCCVVV]">, continuation <p>s without an id
  OEBPS/Text/bNN.PP.<Book>.intros.xhtml, dNNN/cNNN/aNN.resources.xhtml   articles, charts and maps (images)
  Skipped in verse text: headings, psalm titles (stored separately), verse/chapter numbers, book name, cross-reference
  letters, footnote markers, and links to notes/resources. Book numbers 01-66 follow the Protestant order."""
import argparse, json, os, posixpath, re, sqlite3, struct, sys, time, zipfile
from html.parser import HTMLParser

SCHEMA_VERSION = 'esvsb-1.2'
SOURCE = 'ESV Study Bible (Crossway 2016)'
NOTICE = ('Scripture quotations are from the ESV® Bible (The Holy Bible, English Standard Version®), © 2001 by Crossway, a publishing ministry of '
          'Good News Publishers. Used by permission. All rights reserved. Study notes, maps, charts and illustrations from the ESV® Study Bible, '
          '© 2008 by Crossway. Personal, private use on this computer only.')
OSIS = ['Gen','Exod','Lev','Num','Deut','Josh','Judg','Ruth','1Sam','2Sam','1Kgs','2Kgs','1Chr','2Chr','Ezra','Neh','Esth','Job','Ps','Prov','Eccl',
        'Song','Isa','Jer','Lam','Ezek','Dan','Hos','Joel','Amos','Obad','Jonah','Mic','Nah','Hab','Zeph','Hag','Zech','Mal','Matt','Mark','Luke',
        'John','Acts','Rom','1Cor','2Cor','Gal','Eph','Phil','Col','1Thess','2Thess','1Tim','2Tim','Titus','Phlm','Heb','Jas','1Pet','2Pet','1John',
        '2John','3John','Jude','Rev']
SCHEMA = '''
create table meta(k text primary key, v text);
create table esv_verse(osis text primary key, book text, chapter int, verse int, text text, source text);
create table esv_title(osis text primary key, text text, source text);
create table esv_note(id integer primary key, start_osis text, end_osis text, kind text, anchor text, file text, text text, source text);
create table esv_media(id text primary key, file text, rel_path text, kind text, title text, caption text, era text, alt text, credit text, book text,
  start_osis text, end_osis text, source_xhtml text, bytes int, width int, height int, context_json text, source text);
create table esv_media_place(media_id text, place_id text, name text);
create index note_start on esv_note(start_osis); create index note_end on esv_note(end_osis);
create index media_start on esv_media(start_osis); create index media_book on esv_media(book); create index mp_place on esv_media_place(place_id);
create virtual table esv_fts using fts5(text, osis unindexed, content='esv_verse', tokenize='porter unicode61');
create virtual table esv_note_fts using fts5(text, content='esv_note', content_rowid='id', tokenize='porter unicode61');
create virtual table esv_media_fts using fts5(id unindexed, title, caption, kind unindexed, tokenize='porter unicode61');
'''
SKIP_CLASSES = {'heading', 'psalm-title', 'psalm-acrostic-title', 'psalm-book', 'crossref', 'footnote', 'book-name', 'chapter-num', 'verse-num'}
SKIP_TAGS = {'header', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'sup', 'script', 'style', 'head', 'title'}
VOID = {'br', 'img', 'meta', 'link', 'hr', 'input', 'wbr', 'col', 'area', 'source'}
BLOCK = {'p', 'div', 'figure', 'figcaption', 'table', 'tr', 'td', 'th', 'li', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'section', 'aside', 'caption', 'dt', 'dd'}
VID = re.compile(r'^v(\d{2})(\d{3})(\d{3})$'); NID = re.compile(r'^n(\d{2})(\d{3})(\d{3})(?:-(\d{2})(\d{3})(\d{3}))?$')
VHREF = re.compile(r'#v(\d{2})(\d{3})(\d{3})\b')
TEXT_FILE = re.compile(r'(^|/)b(\d{2})\.(\d{2})\.[^/]+\.text\.xhtml$'); NOTE_FILE = re.compile(r'(^|/)b(\d{2})\.(\d{2})\.[^/]+\.studynotes\.xhtml$')
BOOK_FILE = re.compile(r'(^|/)b(\d{2})\.(\d{2})\.[^/]+\.(\w+)\.xhtml$')
HEB_LETTERS = {'aleph', 'beth', 'gimel', 'daleth', 'he', 'waw', 'zayin', 'heth', 'teth', 'yod', 'kaph', 'lamed', 'mem', 'nun', 'samekh', 'ayin', 'pe',
               'tsadhe', 'qoph', 'resh', 'sin', 'shin', 'taw'}
NOTE_STOP = re.compile(r'caption|chart|figure|\bfig|\bmap|illus|image|credit|table|article|sidebar', re.I)
DECOR = re.compile(r'cover|icon|ornament|logo|divider|bullet|rule|spacer|dingbat|flourish|publisher', re.I)

def osis(b, c, v): return '%s.%d.%d' % (OSIS[int(b) - 1], int(c), int(v))
def clean(parts): return re.sub(r'[ \t\r\f\v]+', ' ', re.sub(r'\s*\n\s*', '\n', ''.join(parts))).strip()
def ws(s): return re.sub(r'\s+', ' ', s or '').strip()

class TextParser(HTMLParser):
    def __init__(s):
        super().__init__(convert_charrefs=True); s.stack = []; s.skip = 0; s.cur = None; s.verses = {}; s.titles = {}; s.title_buf = None
    def handle_starttag(s, tag, attrs):
        a = dict(attrs); cls = set((a.get('class') or '').split()); m = VID.match(a.get('id') or '')
        if m: s.cur = osis(*m.groups())
        if tag in VOID: return
        href = a.get('href') or ''
        sk = tag in SKIP_TAGS or bool(cls & SKIP_CLASSES) or (tag == 'a' and bool(href) and '.text.xhtml' not in href)
        s.stack.append((tag, sk, 'psalm-title' in cls))
        if sk: s.skip += 1
        if 'psalm-title' in cls: s.title_buf = []
    def handle_startendtag(s, tag, attrs):
        m = VID.match(dict(attrs).get('id') or '')
        if m: s.cur = osis(*m.groups())
    def handle_endtag(s, tag):
        if tag in VOID: return
        while s.stack:
            t, sk, pt = s.stack.pop()
            if sk: s.skip -= 1
            if pt and s.title_buf is not None:
                nxt = s.cur
                s.titles[('pending', len(s.titles))] = ws(''.join(s.title_buf)); s.title_buf = None
            if t == tag: break
    def handle_data(s, d):
        if s.title_buf is not None: s.title_buf.append(d)
        if s.skip or not s.cur: return
        s.verses.setdefault(s.cur, []).append(d)

class NoteParser(HTMLParser):
    def __init__(s, fname):
        super().__init__(convert_charrefs=True); s.notes = []; s.cur = None; s.skip = 0; s.stack = []; s.f = fname
    def handle_starttag(s, tag, attrs):
        a = dict(attrs); m = NID.match(a.get('id') or '')
        if m:
            g = m.groups(); start = osis(*g[:3]); end = osis(*g[3:]) if g[3] else start
            s.cur = {'start': start, 'end': end, 'kind': ((a.get('class') or 'study-note').split() or ['study-note'])[0], 'anchor': a.get('id'), 'parts': []}; s.notes.append(s.cur)
        elif tag in ('img', 'figure', 'table', 'h1', 'h2', 'h3') or NOTE_STOP.search(a.get('class') or ''): s.cur = None   # images/charts/articles end a note
        if tag in VOID:
            if tag == 'br' and s.cur: s.cur['parts'].append('\n')
            return
        sk = tag in SKIP_TAGS; s.stack.append(sk)
        if sk: s.skip += 1
        if tag in BLOCK and s.cur and s.cur['parts']: s.cur['parts'].append('\n')
    def handle_endtag(s, tag):
        if tag in VOID or not s.stack: return
        if s.stack.pop(): s.skip -= 1
    def handle_data(s, d):
        if s.cur is not None and not s.skip: s.cur['parts'].append(d)

class MediaParser(HTMLParser):
    """Finds <img> tags and records context: the verse range in force (last note id / verse id), block texts before and after,
    alt/title, caption-like classes, and verse links (#vBBCCCVVV) near the image."""
    def __init__(s, fname):
        super().__init__(convert_charrefs=True); s.f = fname; s.imgs = []; s.range = None; s.blocks = []; s.buf = []; s.cls_stack = []
        s.block_cls = []; s.pending = []; s.links = []
    def _flush(s):
        t = ws(''.join(s.buf)); s.buf = []
        if not t: return
        cls = ' '.join(c for c in s.block_cls if c)
        s.blocks.append((t, cls, list(s.links))); s.links = []
        for im in s.pending:
            if len(im['after']) < 3: im['after'].append({'text': t[:600], 'cls': cls})
        s.pending = [im for im in s.pending if len(im['after']) < 3]
    def handle_starttag(s, tag, attrs):
        a = dict(attrs); i = a.get('id') or ''
        m = NID.match(i)
        if m: g = m.groups(); s.range = (osis(*g[:3]), osis(*g[3:]) if g[3] else osis(*g[:3]))
        m = VID.match(i)
        if m: s.range = (osis(*m.groups()), osis(*m.groups()))
        h = a.get('href') or ''; mv = VHREF.search(h)
        if mv: s.links.append(osis(*mv.groups()))
        if tag in BLOCK: s._flush(); s.block_cls.append(a.get('class') or tag)
        if tag == 'img':
            s._flush()
            im = {'src': a.get('src') or '', 'alt': a.get('alt') or '', 'title': a.get('title') or '', 'range': s.range, 'file': s.f,
                  'before': [{'text': t[:600], 'cls': c} for t, c, _ in s.blocks[-3:]], 'after': [], 'links': [l for _, _, ls in s.blocks[-2:] for l in ls],
                  'img_cls': a.get('class') or '', 'parent_cls': ' '.join(c for c in s.block_cls[-2:] if c)}
            s.imgs.append(im); s.pending.append(im)
    def handle_startendtag(s, tag, attrs): s.handle_starttag(tag, attrs)
    def handle_endtag(s, tag):
        if tag in BLOCK:
            s._flush()
            if s.block_cls: s.block_cls.pop()
    def handle_data(s, d): s.buf.append(d)
    def close(s): s._flush(); super().close()

def img_size(data):
    try:
        if data[:8] == b'\x89PNG\r\n\x1a\n': return struct.unpack('>II', data[16:24])
        if data[:2] == b'\xff\xd8':
            i = 2
            while i < len(data) - 9:
                if data[i] != 0xFF: i += 1; continue
                mk = data[i + 1]
                if mk in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                    h, w = struct.unpack('>HH', data[i + 5:i + 9]); return w, h
                i += 2 + struct.unpack('>H', data[i + 2:i + 4])[0]
    except Exception: pass
    return None, None

def infer_kind(name, text):
    n = name.lower(); t = (text or '').lower()
    if 'timeline' in n or re.search(r'\btimeline\b', t): return 'timeline'
    if n.startswith('map') or re.search(r'\bmap\b', n): return 'map'
    if n.startswith('chart') or 'diagram' in n: return 'chart'
    if re.search(r'photo|picture', n): return 'photo'
    if re.search(r'illus|reconstruct|render|model|drawing', n): return 'illustration'
    if re.search(r'\bmap\b', t): return 'map'
    if re.search(r'\bphoto(graph)?\b', t): return 'photo'
    if re.search(r'reconstruction|illustration|artist|model of|drawing', t): return 'illustration'
    if re.search(r'\bchart\b|\btable\b', t): return 'chart'
    return 'image'

def is_decorative(name, data, w, h):
    base = posixpath.splitext(posixpath.basename(name))[0].lower()
    if base in HEB_LETTERS or DECOR.search(base): return True
    if len(data) < 2500: return True
    if w and h and max(w, h) < 80: return True
    return False

def pick_caption(im):
    def good(t): return t and 6 <= len(t) <= 600
    for a in im['after']:
        if re.search(r'caption|fig|title|legend|credit', a['cls'], re.I) and good(a['text']): return a['text']
    if good(ws(im['alt'])) and not re.fullmatch(r'(image|figure|map|chart)?\s*\d*', ws(im['alt']), re.I): return ws(im['alt'])
    if good(ws(im['title'])): return ws(im['title'])
    for b in reversed(im['before']):
        if re.search(r'caption|fig|title|heading|chart|map', b['cls'], re.I) and good(b['text']): return b['text']
    if im['after'] and good(im['after'][0]['text']): return im['after'][0]['text'][:400]
    if im['before'] and good(im['before'][-1]['text']): return im['before'][-1]['text'][:400]
    return ''

def pick_title(im):
    for b in reversed(im['before']):
        if re.search(r'title|heading|h\d|chart|map', b['cls'], re.I) and 3 <= len(b['text']) <= 160: return b['text']
    return ''

def pick_credit(texts):
    for t in texts:
        m = re.search(r'((?:©|\(c\)|Copyright|Courtesy of|Photo(?:graph)? (?:by|courtesy)|Map by|Illustration by|Image by)[^.;\n]{0,120})', t, re.I)
        if m: return ws(m.group(1))
    return ''

def load_places(path):
    if not path or not os.path.isfile(path): return {}
    db = sqlite3.connect('file:%s?mode=ro' % path, uri=True)
    try: rows = db.execute('select id, name, verse_count from place').fetchall()
    except sqlite3.Error: return {}
    out = {}
    for pid, name, vc in rows:
        k = re.sub(r'\s*\d+$', '', name or '').strip()
        if len(k) >= 3 and (k not in out or (vc or 0) > out[k][1]): out[k] = (pid, vc or 0)
    return out

def find_places(text, places):
    found, seen = [], set()
    for m in re.finditer(r"\b([A-Z][a-z'’]+(?:[ -](?:of |el-|al-)?[A-Z][a-z'’]+){0,2})\b", text or ''):
        cand = m.group(1); tries = [cand] + cand.split()
        for t in tries:
            if t in places and t not in seen: seen.add(t); found.append((places[t][0], t)); break
    return found

def do_import(epub, out, media_dir, places_db, with_media=True, extract=True):
    t0 = time.time(); z = zipfile.ZipFile(epub, 'r')          # read-only; the ePub is never written
    names = z.namelist()
    if any(n.lower().endswith('encryption.xml') for n in names): sys.exit('ePub contains encryption.xml (DRM); refusing.')
    tfiles = sorted(n for n in names if TEXT_FILE.search(n)); nfiles = sorted(n for n in names if NOTE_FILE.search(n))
    verses, titles, notes = {}, {}, []
    for n in tfiles:
        p = TextParser(); p.feed(z.read(n).decode('utf-8', 'replace')); p.close()
        for k, v in p.verses.items(): verses.setdefault(k, []).extend(v)
    # psalm titles: second pass keyed to the next verse anchor
    for n in tfiles:
        if '.Psalm' not in n: continue
        src = z.read(n).decode('utf-8', 'replace')
        for m in re.finditer(r'<p[^>]*class="psalm-title"[^>]*>(.*?)</p>', src, re.S):
            nxt = VID.search(src[m.end():m.end() + 4000]) or re.search(r'id="v(\d{2})(\d{3})(\d{3})"', src[m.end():m.end() + 4000])
            prev = list(re.finditer(r'id="v(\d{2})(\d{3})(\d{3})"', src[:m.start()]))
            g = prev[-1].groups() if prev else (nxt.groups() if nxt else None)
            if g: titles[osis(*g)] = ws(re.sub(r'<[^>]+>', ' ', m.group(1)))
    for n in nfiles:
        p = NoteParser(posixpath.basename(n)); p.feed(z.read(n).decode('utf-8', 'replace')); p.close(); notes.extend((posixpath.basename(n), x) for x in p.notes)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True); tmp = out + '.tmp'
    if os.path.exists(tmp): os.remove(tmp)
    db = sqlite3.connect(tmp); db.executescript(SCHEMA)
    for k, parts in verses.items():
        txt = clean(parts)
        if txt:
            b, c, v = k.split('.'); db.execute('insert into esv_verse values(?,?,?,?,?,?)', (k, b, int(c), int(v), txt, SOURCE))
    for k, t in titles.items(): db.execute('insert or replace into esv_title values(?,?,?)', (k, t, SOURCE))
    for f, x in notes:
        txt = clean(x['parts'])
        if txt: db.execute('insert into esv_note(start_osis,end_osis,kind,anchor,file,text,source) values(?,?,?,?,?,?,?)', (x['start'], x['end'], x['kind'], x['anchor'], f, txt, SOURCE))
    nm = nskip = 0; kinds = {}; last_verse = {}
    for k in verses:
        b, c, v = k.split('.'); cur = last_verse.get(b)
        if not cur or (int(c), int(v)) > tuple(int(x) for x in cur.split('.')[1:]): last_verse[b] = k
    if with_media:
        places = load_places(places_db)
        if extract: os.makedirs(media_dir, exist_ok=True)
        by_src = {}
        for n in names:
            if not n.endswith('.xhtml'): continue
            p = MediaParser(posixpath.basename(n)); p.feed(z.read(n).decode('utf-8', 'replace')); p.close()
            for im in p.imgs:
                full = posixpath.normpath(posixpath.join(posixpath.dirname(n), im['src']))
                by_src.setdefault(full, []).append((n, im))
        for full, refs in sorted(by_src.items()):
            if full not in names: continue
            data = z.read(full); w, h = img_size(data); base = posixpath.basename(full)
            if is_decorative(full, data, w, h): nskip += 1; continue
            refs.sort(key=lambda r: (0 if NOTE_FILE.search(r[0]) else 1 if BOOK_FILE.search(r[0]) else 2))   # prefer the book's own notes/intro
            n, im = refs[0]; bm = BOOK_FILE.search(n); book = OSIS[int(bm.group(2)) - 1] if bm else None
            fb = re.match(r'(?:map|diagram|chart|illustration|timeline)-(\d{2})-', base)
            if not book and fb and 1 <= int(fb.group(1)) <= 66: book = OSIS[int(fb.group(1)) - 1]
            if bm and bm.group(4) == 'intros': rng = ('%s.1.1' % book, last_verse.get(book))   # book introduction: whole book
            else: rng = im['range'] if bm else None
            if not rng and im['links']: rng = (im['links'][0], im['links'][-1])
            caption = pick_caption(im); title = pick_title(im); era = ''
            if re.fullmatch(r'\(?(c\.\s*)?[\d/–-]+\s*(B\.C\.|A\.D\.)?.{0,20}\)?', title or '') or re.search(r'\b(B\.C\.|A\.D\.)', title or '') and len(title) < 30:
                era, title = title.strip('() '), caption if len(caption) < 120 else ''
            ctx_texts = [x['text'] for x in im['before'] + im['after']]
            credit = pick_credit([caption] + ctx_texts); kind = infer_kind(base, ' '.join([title, caption]))
            kinds[kind] = kinds.get(kind, 0) + 1
            if extract:
                with open(os.path.join(media_dir, base), 'wb') as fh: fh.write(data)
            mid = 'esvsb:' + posixpath.splitext(base)[0]
            ctx = {'refs': [r[0] for r in refs], 'before': im['before'], 'after': im['after'], 'img_class': im['img_cls'], 'parent_class': im['parent_cls'], 'links': im['links']}
            db.execute('insert or replace into esv_media values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)', (mid, base, 'esvsb-media/' + base, kind, title, caption, era, ws(im['alt']), credit,
                       book or (rng[0].split('.')[0] if rng else None), rng[0] if rng else None, (rng[1] or rng[0]) if rng else None, posixpath.basename(n), len(data), w, h,
                       json.dumps(ctx, ensure_ascii=False), SOURCE))
            db.execute('insert into esv_media_fts(id,title,caption,kind) values(?,?,?,?)', (mid, title, caption, kind))
            for pid, nm_ in find_places(' '.join([title, caption]), places): db.execute('insert into esv_media_place values(?,?,?)', (mid, pid, nm_))
            nm += 1
    db.execute("insert into esv_fts(esv_fts) values('rebuild')"); db.execute("insert into esv_note_fts(esv_note_fts) values('rebuild')")
    st = os.stat(epub)
    for k, v in (('source', SOURCE), ('notice', NOTICE), ('schema_version', SCHEMA_VERSION), ('epub_name', os.path.basename(epub)), ('epub_size', str(st.st_size)),
                 ('imported_at', time.strftime('%Y-%m-%dT%H:%M:%S%z')), ('importer', 'importers/esvsb_epub.py'), ('text_files', str(len(tfiles))), ('note_files', str(len(nfiles))),
                 ('media', str(nm)), ('media_skipped_decorative', str(nskip)), ('media_kinds', json.dumps(kinds))):
        db.execute('insert into meta values(?,?)', (k, v))
    db.commit(); db.close(); os.replace(tmp, out)
    print('imported %d text files, %d note files: %d verses, %d psalm titles, %d notes; media %d kept (%s), %d decorative skipped; %.1fs -> %s'
          % (len(tfiles), len(nfiles), len(verses), len(titles), len(notes), nm, kinds, nskip, time.time() - t0, out))

def masked(t):
    w = (t or '').split(); return '%d words, first "%s", last "%s"' % (len(w), w[0] if w else '', w[-1] if w else '')

def do_check(out, kjv_db):
    db = sqlite3.connect('file:%s?mode=ro' % out, uri=True)
    esv = [r[0] for r in db.execute('select osis from esv_verse')]
    print('books', db.execute('select count(distinct book) from esv_verse').fetchone()[0], '| esv verses', len(esv))
    if kjv_db and os.path.isfile(kjv_db):
        k = sqlite3.connect('file:%s?mode=ro' % kjv_db, uri=True)
        order = {o: i for o, i in k.execute('select osis, ord from verse')}
        kjv = {r[0] for r in k.execute("select osis from verse_text where translation='KJV'")}; e = set(esv)
        miss = sorted(kjv - e, key=lambda o: order.get(o, 0)); extra = sorted(e - kjv)
        print('kjv verses', len(kjv)); print('in KJV, not ESV (%d): %s%s' % (len(miss), ' '.join(miss[:150]), ' ...' if len(miss) > 150 else '')); print('in ESV, not KJV (%d): %s%s' % (len(extra), ' '.join(extra[:150]), ' ...' if len(extra) > 150 else ''))
    print('psalm titles', db.execute('select count(*) from esv_title').fetchone()[0])
    print('notes', db.execute('select count(*) from esv_note').fetchone()[0], 'by kind', db.execute('select kind, count(*) from esv_note group by kind order by 2 desc').fetchall())
    print('verses with leftover markers ([ or †)', db.execute("select count(*) from esv_verse where text like '%[%' or text like '%†%'").fetchone()[0],
          '| very short verses (<8 chars)', db.execute('select count(*) from esv_verse where length(text)<8').fetchone()[0])
    print('media', db.execute('select count(*) from esv_media').fetchone()[0], 'by kind', db.execute('select kind, count(*) from esv_media group by kind order by 2 desc').fetchall(),
          '| with verse range', db.execute('select count(*) from esv_media where start_osis is not null').fetchone()[0],
          '| with caption', db.execute("select count(*) from esv_media where caption<>''").fetchone()[0],
          '| place links', db.execute('select count(*) from esv_media_place').fetchone()[0])
    for o in ('Gen.1.1', 'Ps.23.1', 'John.3.16', 'Jude.1.25'):
        r = db.execute('select text from esv_verse where osis=?', (o,)).fetchone(); print('spot', o, masked(r[0]) if r else 'MISSING')
    print('meta', dict(db.execute("select k, v from meta where k in ('schema_version','imported_at','epub_size','media_skipped_decorative')").fetchall()))

if __name__ == '__main__':
    here = os.path.dirname(os.path.abspath(__file__)); root = os.path.dirname(here)
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0]); ap.add_argument('cmd', choices=['import', 'check']); ap.add_argument('epub', nargs='?')
    ap.add_argument('--out', default=os.path.join(root, 'data-private', 'esv.sqlite')); ap.add_argument('--media', default=os.path.join(root, 'data-private', 'esvsb-media'))
    ap.add_argument('--places', default=os.path.join(root, 'data', 'bible.sqlite')); ap.add_argument('--kjv', default=os.path.join(root, 'data', 'bible.sqlite'))
    ap.add_argument('--no-media', action='store_true'); ap.add_argument('--no-extract', action='store_true', help='index images but do not write image files')
    a = ap.parse_args()
    if a.cmd == 'import':
        if not a.epub: sys.exit('give the ePub path')
        do_import(a.epub, a.out, a.media, a.places, not a.no_media, not a.no_extract)
    else: do_check(a.out, a.kjv)
