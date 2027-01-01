"""BE-26b: public-domain commentaries from CrossWire SWORD zCom4 modules -> data/commentary.sqlite (plain text, verse ranges)."""
import struct, zlib, re, sqlite3, html, os
SRC = {'mhc': ('MHC/modules/comments/zcom4/mhc/', "Matthew Henry's Complete Commentary on the Whole Bible", 'Matthew Henry (1706-1721; completed by others after 1714)', 'MHC.zip', '6bcb936873ca144e317805e5c1677940fd86e2403f7c14517752e44f25c8882b'),
       'jfb': ('JFB/modules/comments/zcom/jfb/', 'Jamieson, Fausset and Brown, Commentary Critical and Explanatory on the Whole Bible', 'Robert Jamieson, A. R. Fausset and David Brown (1871)', 'JFB.zip', '6289a334d02d22cb2ace53e3a5f49946ed0dbf66c3168f2d4a20e64fd5542f3e')}
bible = sqlite3.connect('data/bible.sqlite')
books = []  # [(osis, testament, [verses per chapter])]
rows = bible.execute('select osis from verse order by rowid').fetchall()
order, vc = [], {}
for (o,) in rows:
    b, c, v = o.split('.'); c, v = int(c), int(v)
    if b not in vc: vc[b] = {}; order.append(b)
    vc[b][c] = max(vc[b].get(c, 0), v)
vc['Rom'][16] = 27; vc['Rom'][14] = 23   # KJV versification (SWORD): our table carries Rom 14:24-26 (the doxology placement in some witnesses)
NT0 = order.index('Matt')
def plain(t):
    t = re.sub(r'<title[^>]*>(.*?)</title>', r'\n\1\n', t, flags=re.S)
    t = re.sub(r'<(note)[^>]*>.*?</\1>', '', t, flags=re.S)
    t = re.sub(r'<div[^>]*type="x-p"[^>]*/>', '\n', t)
    t = re.sub(r'<[^>]+>', '', t); t = html.unescape(t)
    return re.sub(r'\n\s*\n+', '\n\n', re.sub(r'[ \t]+', ' ', t)).strip()
out = sqlite3.connect('data/commentary.sqlite.tmp'); out.executescript('drop table if exists comment; drop table if exists source; create table source(id text primary key, name text, author text, license text, url text, file text, sha256 text, attribution text); create table comment(id integer primary key, source_id text, start_osis text, end_osis text, book text, chapter int, v1 int, v2 int, text text); create virtual table comment_fts using fts5(text, content=comment, content_rowid=id, tokenize="porter");')
for sid, (path, name, author, f, sha) in SRC.items():
    out.execute('insert into source values(?,?,?,?,?,?,?,?)', (sid, name, author, 'Public Domain (CrossWire module DistributionLicense=Public Domain)', 'https://crosswire.org/ftpmirror/pub/sword/packages/rawzip/' + f, f, sha, name + ', public domain; text from the CrossWire Bible Society SWORD module.'))
    for test, bl in (('ot', order[:NT0]), ('nt', order[NT0:])):
        p = 'data-src/sword/' + path
        bzs, bzv, bzz = (open(p + test + x, 'rb').read() for x in ('.bzs', '.bzv', '.bzz'))
        cache = {}
        def ent(n):
            if n * 12 + 12 > len(bzv): return None
            b, o, s = struct.unpack('<III', bzv[n * 12:n * 12 + 12])
            if not s: return None
            if b not in cache:
                off, sz, _ = struct.unpack('<III', bzs[b * 12:b * 12 + 12]); cache.clear(); cache[b] = zlib.decompress(bzz[off:off + sz])
            return (b, o, s, cache[b][o:o + s].decode('utf-8', 'replace'))
        n = 2; prev = None; recs = []
        for b in bl:
            n += 1  # book intro
            for c in range(1, max(vc[b]) + 1):
                n += 1  # chapter intro
                prev = None
                for v in range(1, vc[b].get(c, 0) + 1):
                    e = ent(n); n += 1
                    if not e: prev = None; continue
                    if prev is not None and prev['key'] == e[:3]: prev['v2'] = v; continue
                    txt = plain(e[3])
                    if len(txt) < 3: prev = None; continue
                    prev = {'key': e[:3], 'b': b, 'c': c, 'v1': v, 'v2': v, 't': txt}; recs.append(prev)
        out.executemany('insert into comment(source_id,start_osis,end_osis,book,chapter,v1,v2,text) values(?,?,?,?,?,?,?,?)', [(sid, '%s.%d.%d' % (r['b'], r['c'], r['v1']), '%s.%d.%d' % (r['b'], r['c'], r['v2']), r['b'], r['c'], r['v1'], r['v2'], r['t']) for r in recs])
        out.commit()
# set end_osis/v2 by scanning: a comment covers until the next comment of the same source in the chapter (ranges merged above set v2 via prev)
# ---- Gill: MySword module (SQLite) from mysword-bible.info; text by John Gill (1690-1771), public domain by age. The module file itself states no license.
g = sqlite3.connect('data-src/sword/gill.cmt.mybible')
out.execute('insert into source values(?,?,?,?,?,?,?,?)', ('gill', "John Gill's Exposition of the Entire Bible", 'John Gill (1746-1748 NT, 1748-1763 OT)', 'Text public domain (author died 1771). Module compiled by Costas Stergiou (TheWord / MySword); the module file states no license of its own.', 'https://mysword-bible.info/download/getfile.php?file=gill.cmt.mybible.gz', 'gill.cmt.mybible.gz', 'f65f5117eed0e21aa9e97e1fbb3a175e5c8eb8c456a6c751685603e4537ed43d', "John Gill's Exposition of the Entire Bible, public domain text; MySword module version 1.1.2 (2022-07-06)."))
import html as _h
rows = []
for bk, ch, v1, v2, d in g.execute('select Book, Chapter, FromVerse, ToVerse, Data from commentary where Chapter>0 and FromVerse>0 order by Book, Chapter, FromVerse'):
    b = order[bk - 1]; t = re.sub(r'<(/P|BR|/p)\s*/?>', '\n\n', d); t = re.sub(r'<[^>]+>', '', t); t = re.sub(r'\n\s*\n+', '\n\n', re.sub(r'[ \t]+', ' ', _h.unescape(t))).strip()
    if len(t) < 3: continue
    rows.append(('gill', '%s.%d.%d' % (b, ch, v1), '%s.%d.%d' % (b, ch, max(v1, v2)), b, ch, v1, max(v1, v2), t))
out.executemany('insert into comment(source_id,start_osis,end_osis,book,chapter,v1,v2,text) values(?,?,?,?,?,?,?,?)', rows)
out.execute("insert into comment_fts(comment_fts) values('rebuild')"); out.execute('create index ci on comment(book, chapter, v1)')
out.commit()
out.commit(); out.execute('vacuum'); out.close(); os.replace('data/commentary.sqlite.tmp', 'data/commentary.sqlite')
