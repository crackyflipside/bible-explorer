#!/usr/bin/env python3
"""Build data/bible.sqlite from the pinned open datasets in data-src/ (never ESV: ESV is fetched live and capped, see SCHEMA.md).
Idempotent: rebuilds into a temp file then swaps. Every row carries source_id -> source table (license, url, pinned version, sha256).
Usage: python3 pipeline/import_open.py   (after data-src/fetch.sh)"""
import json, re, sqlite3, os, sys, time, hashlib
from pathlib import Path
HERE = Path(__file__).resolve().parent; ROOT = HERE.parent; SRC = ROOT / 'data-src'; X = SRC / 'x'
sys.path.insert(0, str(HERE)); from books import BOOKS, BY_OSIS, EBIBLE, STEP
OUT = ROOT / 'data' / 'bible.sqlite'; TMP = OUT.with_suffix('.tmp')
SCHEMA_VERSION = '0.2.0'
DDL = """
create table meta(k text primary key, v text);
create table source(id text primary key, name text, license text, url text, about text, version text, file text, sha256 text, attribution text);
create table book(osis text primary key, ord int, name text, testament text, chapters int, verses int);
create table translation(id text primary key, name text, license text, source_id text, copyrighted int, note text);
create table verse(osis text primary key, book text, chapter int, verse int, ord int, kjv int);
create table verse_text(translation text, osis text, text text, source_id text, primary key(translation, osis));
create virtual table verse_fts using fts5(text, translation unindexed, osis unindexed, content='verse_text', tokenize='porter unicode61');
create table word(id text primary key, osis text, pos int, lang text, surface text, translit text, gloss text, strong text, strongs_all text, morph text, wtype text, editions text, source_id text);
create table lemma(id text primary key, strong text, lang text, lemma text, translit text, morph text, gloss text, definition text, source_id text);
create table xref(id integer primary key, from_osis text, to_start text, to_end text, votes int, source_id text);
create table place(id text primary key, name text, types text, lon real, lat real, verse_count int, source_id text);
create table place_verse(place_id text, osis text);
create index place_name on place(name); create index pv_osis on place_verse(osis);
create index word_osis on word(osis); create index word_strong on word(strong); create index lemma_strong on lemma(strong);
create index xref_from on xref(from_osis); create index xref_to on xref(to_start); create index verse_ord on verse(ord);
"""
def sha_map():
    m = {}
    for l in (SRC / 'SHA256SUMS').read_text().splitlines():
        h, f = l.split(None, 1); m[f.strip()] = h
    return m
def one(glob):
    r = sorted(X.glob(glob)); assert r, glob; return r
def main():
    t0 = time.time(); OUT.parent.mkdir(exist_ok=True)
    if TMP.exists(): TMP.unlink()
    db = sqlite3.connect(TMP); db.executescript(DDL); sums = sha_map()
    for s in json.load(open(HERE / 'sources.json', encoding='utf-8')):
        db.execute('insert into source values(?,?,?,?,?,?,?,?,?)', (s['id'], s['name'], s['license'], s['url'], s.get('about'), s['version'], s['file'], sums.get(s['file']), s['attribution']))
    def osis(b, c, v): return '%s.%d.%d' % (b, c, v)
    # ---- English public-domain translations (eBible VPL: "GEN 1:1 text")
    trs = [('KJV', 'King James Version (1769)', 'eng-kjv2006', 'src:kjv-ebible'), ('ASV', 'American Standard Version (1901)', 'eng-asv', 'src:asv-ebible'), ('WEB', 'World English Bible', 'eng-web', 'src:web-ebible')]
    db.execute("insert into translation values('ESV','English Standard Version','Copyright Crossway. Private personal-use copy from the owner-purchased ESV Study Bible ePub (data-private only; never public). Optional live ESV API slot follows Crossway ESV API terms.',null,1,'ESV text and notes come only from the private ePub import (pipeline/merge_esv.py); never in data/, templates or shared files')")
    pat = re.compile(r'^([1-3A-Z]{3}) (\d+):(\d+) ?(.*)$'); verses = {}
    for tid, name, code, sid in trs:
        db.execute('insert into translation values(?,?,?,?,0,null)', (tid, name, 'Public Domain', sid)); n = 0
        for line in open(X / (code + '_vpl') / (code + '_vpl.txt'), encoding='utf-8-sig'):
            m = pat.match(line.rstrip('\n'))
            if not m: continue
            b = EBIBLE.get(m.group(1))
            if not b: continue                     # deuterocanon in WEB: skipped (66-book scope)
            o = osis(b, int(m.group(2)), int(m.group(3))); txt = m.group(4).strip()
            if not txt: continue
            if o not in verses: verses[o] = (b, int(m.group(2)), int(m.group(3)), tid == 'KJV')
            db.execute('insert into verse_text values(?,?,?,?)', (tid, o, txt, sid)); n += 1
        print(tid, n, 'verses')
    rows = sorted(verses.items(), key=lambda kv: (BY_OSIS[kv[1][0]][0], kv[1][1], kv[1][2]))
    for i, (o, (b, c, v, k)) in enumerate(rows): db.execute('insert into verse values(?,?,?,?,?,?)', (o, b, c, v, i + 1, 1 if k else 0))
    for i, (o, name, t, *_ ) in enumerate(BOOKS):
        ch, nv = db.execute('select max(chapter), count(*) from verse where book=? and kjv=1', (o,)).fetchone()
        db.execute('insert into book values(?,?,?,?,?,?)', (o, i + 1, name, t, ch, nv))
    db.execute("insert into verse_fts(verse_fts) values('rebuild')")
    # ---- STEPBible TAHOT / TAGNT words (English versification ref; Hebrew ref in parentheses when it differs)
    step = one('STEPBible-Data-*/Translators Amalgamated OT+NT')[0]
    ref = re.compile(r'^([1-3]?[A-Z][a-z]{1,2})\.(\d+)\.(\d+)(?:\([^)]*\))?#(\d+)=(\S+)$')
    unknown = set(); nw = 0
    for f in sorted(step.glob('TA[HG]*.txt')):
        heb = f.name.startswith('TAHOT'); sid = 'src:stepbible-tahot' if heb else 'src:stepbible-tagnt'
        for line in open(f, encoding='utf-8'):
            cols = line.rstrip('\n').split('\t'); m = ref.match(cols[0])
            if not m: continue
            b = STEP.get(m.group(1))
            if not b: unknown.add(m.group(1)); continue
            o = osis(b, int(m.group(2)), int(m.group(3))); pos = int(m.group(4)); wt = m.group(5)
            wid = '%s:%s#%02d' % ('heb' if heb else 'grk', o, pos)
            if heb:   # Ref, Hebrew, Translit, Translation, dStrongs, Grammar, ...
                strongs_all = cols[4]; main = re.findall(r'\{(H\d+[A-Z]?)\}', strongs_all); main = main[0] if main else (re.findall(r'H\d+[A-Z]?', strongs_all) or [''])[0]
                row = (wid, o, pos, 'hbo', cols[1], cols[2], cols[3], main, strongs_all, cols[5], wt, None, sid)
            else:     # Word&Type, Greek (translit), English, dStrongs=Grammar, Dictionary=Gloss, editions, ...
                g = re.match(r'^(.*?)\s*\((.*)\)$', cols[1]); sg, tr = (g.group(1), g.group(2)) if g else (cols[1], '')
                st, _, morph = cols[3].partition('=')
                row = (wid, o, pos, 'grc', sg, tr, cols[2], st, cols[3], morph, wt, cols[5], sid)
            db.execute('insert or replace into word values(?,?,?,?,?,?,?,?,?,?,?,?,?)', row); nw += 1
    if unknown: print('WARN unknown STEP book codes', sorted(unknown))
    # ---- STEPBible brief lexicons TBESH / TBESG: eStrong, dStrong=..., uStrong, word, translit, morph, gloss, definition
    lex = one('STEPBible-Data-*/Lexicons')[0]; nl = 0
    for f, lang, sid in ((next(lex.glob('TBESH*')), 'hbo', 'src:stepbible-tbesh'), (next(lex.glob('TBESG*')), 'grc', 'src:stepbible-tbesg')):
        for line in open(f, encoding='utf-8'):
            c = line.rstrip('\n').split('\t')
            if len(c) < 8 or not re.match(r'^[HG]\d{4}', c[0]): continue
            d = c[1].split('=')[0].strip()
            if not re.match(r'^[HG]\d{4}[A-Za-z]?$', d): continue
            db.execute('insert or ignore into lemma values(?,?,?,?,?,?,?,?,?)', ('lex:' + d, d, lang, c[3], c[4], c[5], c[6], re.sub(r'<[^>]+>', ' ', c[7]).strip()[:4000], sid)); nl += 1
    # ---- OpenBible cross references: From Verse, To Verse (or range), Votes
    xr = X / 'openbible-cross-references' / 'cross_references.txt'; nx = 0
    obook = {b[0]: b[0] for b in BOOKS}
    for line in open(xr, encoding='utf-8'):
        c = line.rstrip('\n').split('\t')
        if len(c) < 3 or not c[2].lstrip('-').isdigit(): continue
        a, _, z = c[1].partition('-')
        if c[0].split('.')[0] not in obook or a.split('.')[0] not in obook: continue
        db.execute('insert into xref(from_osis,to_start,to_end,votes,source_id) values(?,?,?,?,?)', (c[0], a, z or a, int(c[2]), 'src:openbible-xref')); nx += 1
    # ---- OpenBible geocoding: ancient places (best identification's point) and their verses
    np_ = 0
    for line in open(one('Bible-Geocoding-Data-*/data/ancient.jsonl')[0], encoding='utf-8'):
        r = json.loads(line); lon = lat = None
        for ide in r.get('identifications') or []:
            for res in ide.get('resolutions') or []:
                ll = res.get('lonlat')
                if ll: lon, lat = [float(x) for x in ll.split(',')]; break
            if lon is not None: break
        pid = 'place:' + r['url_slug']; vs = [v['osis'] for v in r.get('verses') or [] if v.get('osis')]
        db.execute('insert or ignore into place values(?,?,?,?,?,?,?)', (pid, r['friendly_id'], ','.join(r.get('types') or []), lon, lat, len(vs), 'src:openbible-geo'))
        for o in vs: db.execute('insert into place_verse values(?,?)', (pid, o))
        np_ += 1
    print('places', np_)
    for k, v in (('schema_version', SCHEMA_VERSION), ('built_at', time.strftime('%Y-%m-%dT%H:%M:%S%z')), ('builder', 'pipeline/import_open.py')):
        db.execute('insert into meta values(?,?)', (k, v))
    db.commit(); db.execute('vacuum'); db.close(); os.replace(TMP, OUT)
    print('words', nw, 'lemmas', nl, 'xrefs', nx, 'in %.1fs' % (time.time() - t0))
if __name__ == '__main__': main()
