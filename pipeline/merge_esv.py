#!/usr/bin/env python3
"""Merge the two private ESV Study Bible dbs into ONE private db (schema esvsb-2.0), read-only on both inputs.
  python3 pipeline/merge_esv.py [--importer data-private/importer-test/esv.sqlite] [--onto data-private/ontology-esv.sqlite] [--out data-private/esv.sqlite]
Result = every importer table (esv_verse, esv_title, esv_note, esv_media, esv_media_place and their FTS) + every ontology-esv table
(esv_heading, esv_footnote, esv_xref, study_note, note_link, article, article_section, article_link, media, media_link, verse_mark,
object, edge, alias, external_id, source, ...) + new FTS indexes study_note_fts, article_fts, heading_fts.
Private (Crossway copyright, personal use): the output stays in data-private/ and is never shared. Built on a temp file, checked, then moved in place."""
import os, sqlite3, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
def arg(k, d):
    a = sys.argv; return a[a.index(k) + 1] if k in a else d
IMP = Path(arg('--importer', ROOT / 'data-private' / 'importer-test' / 'esv.sqlite'))
ONT = Path(arg('--onto', ROOT / 'data-private' / 'ontology-esv.sqlite'))
OUT = Path(arg('--out', ROOT / 'data-private' / 'esv.sqlite'))
tmp = OUT.with_suffix('.sqlite.tmp')
if tmp.exists(): tmp.unlink()
d = sqlite3.connect(str(tmp)); d.execute('pragma journal_mode=off'); d.execute('pragma synchronous=off')
d.execute("attach database ? as imp", ('file:%s?mode=ro' % IMP.as_posix(),)); d.execute("attach database ? as ont", ('file:%s?mode=ro' % ONT.as_posix(),))
def tables(schema): return [(r[0], r[1]) for r in d.execute("select name, sql from %s.sqlite_master where type='table' and sql is not null" % schema)]
imp_t = tables('imp'); counts = {}
for name, sql in imp_t:                                  # importer tables verbatim (FTS virtual tables recreated below)
    if name.startswith('esv_fts') or name.startswith('esv_note_fts') or name.startswith('esv_media_fts') or sql.upper().startswith('CREATE VIRTUAL'): continue
    d.execute(sql); d.execute('insert into main."%s" select * from imp."%s"' % (name, name)); counts[name] = d.execute('select count(*) from main."%s"' % name).fetchone()[0]
have = {n for n, _ in imp_t}
for name, sql in tables('ont'):
    if sql.upper().startswith('CREATE VIRTUAL') or '_fts' in name: continue
    if name in have:
        if name == 'esv_verse':                          # keep the importer text; add the ontology's ord + paragraph marks
            d.execute('alter table esv_verse add column ord int'); d.execute('alter table esv_verse add column para_start int')
            d.execute('update esv_verse set ord = (select o.ord from ont.esv_verse o where o.osis = esv_verse.osis), para_start = (select o.para_start from ont.esv_verse o where o.osis = esv_verse.osis)')
        elif name == 'meta':
            d.executemany('insert or replace into meta(k, v) values(?, ?)', [('onto.' + k, v) for k, v in d.execute('select k, v from ont.meta')])
        continue
    d.execute(sql); d.execute('insert into main."%s" select * from ont."%s"' % (name, name)); counts[name] = d.execute('select count(*) from main."%s"' % name).fetchone()[0]
for sql in ("create virtual table esv_fts using fts5(text, osis unindexed, content='esv_verse', tokenize='porter unicode61')", "insert into esv_fts(esv_fts) values('rebuild')",
            "create virtual table esv_note_fts using fts5(text, content='esv_note', content_rowid='id', tokenize='porter unicode61')", "insert into esv_note_fts(esv_note_fts) values('rebuild')",
            "create virtual table esv_media_fts using fts5(id unindexed, title, caption, kind unindexed, tokenize='porter unicode61')",
            "insert into esv_media_fts(id, title, caption, kind) select id, title, coalesce(caption,''), kind from esv_media",
            "create virtual table study_note_fts using fts5(title, text, id unindexed, start_osis unindexed, end_osis unindexed, tokenize='porter unicode61')",
            "insert into study_note_fts(title, text, id, start_osis, end_osis) select coalesce(title,''), text, id, start_osis, end_osis from study_note",
            "create virtual table article_fts using fts5(title, text, id unindexed, article_id unindexed, tokenize='porter unicode61')",
            "insert into article_fts(title, text, id, article_id) select coalesce(a.title,'') || ' - ' || coalesce(s.title,''), s.text, s.id, s.article_id from article_section s join article a on a.id = s.article_id",
            "create virtual table heading_fts using fts5(text, osis unindexed, tokenize='porter unicode61')", "insert into heading_fts(text, osis) select text, osis from esv_heading",
            "create index if not exists study_note_start on study_note(start_osis)", "create index if not exists study_note_end on study_note(end_osis)",
            "create index if not exists heading_osis on esv_heading(osis)", "create index if not exists footnote_osis on esv_footnote(osis)",
            "create index if not exists article_link_to on article_link(to_start)", "create index if not exists edge_src on edge(src)", "create index if not exists edge_dst on edge(dst)"):
    d.execute(sql)
d.executemany('insert or replace into meta(k, v) values(?, ?)', [('schema_version', 'esvsb-2.0'), ('merged_at', time.strftime('%Y-%m-%dT%H:%M:%S%z')),
              ('merged_from', '%s (%s) + %s (%s)' % (IMP.name, d.execute("select v from imp.meta where k='schema_version'").fetchone()[0], ONT.name, d.execute("select v from ont.meta where k='fixes'").fetchone() or 'onto')),
              ('merger', 'pipeline/merge_esv.py')])
d.commit(); d.execute('detach imp'); d.execute('detach ont')
ok = d.execute('pragma integrity_check').fetchone()[0]; d.execute('vacuum'); d.close()
if ok != 'ok': raise SystemExit('integrity check failed: %s' % ok)
os.replace(tmp, OUT); os.chmod(OUT, 0o600)
print('merged ->', OUT, '%.1f MB' % (OUT.stat().st_size / 1e6)); print(counts)
