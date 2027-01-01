-- Empty schema for data-private/ontology-esv.sqlite (0 rows shipped). Generated from the private app schema; contains no content.
CREATE TABLE alias(object_id text, name text, source_id text);
CREATE TABLE article(id text primary key, kind text, book text, title text, file text);
CREATE TABLE article_link(section_id text, to_start text, to_end text, label text);
CREATE TABLE article_section(id text primary key, article_id text, seq int, title text, text text);
CREATE TABLE edge(id text primary key, src text not null, rel text not null, dst text not null, ref_start text, ref_end text,
  source_id text, method text, confidence real, version text, attribution text, note text, props text);
CREATE TABLE esv_footnote(id text primary key, osis text, text text);
CREATE TABLE esv_heading(id text primary key, osis text, kind text, text text, seq int);
CREATE TABLE esv_verse(osis text primary key, book text, chapter int, verse int, ord int, text text, para_start int);
CREATE TABLE esv_xref(id text, from_osis text, to_start text, to_end text, label text);
CREATE TABLE external_id(object_id text, scheme text, value text);
CREATE TABLE lemma_verse(lemma_id text, osis text, n int, primary key(lemma_id, osis)) without rowid;
CREATE TABLE media(id text primary key, kind text, title text, era text, caption text, table_text text, image text, book text, anchor_osis text, context text, file text);
CREATE TABLE media_link(media_id text, to_start text, to_end text, label text);
CREATE TABLE meta(k text primary key, v text);
CREATE TABLE note_link(note_id text, to_start text, to_end text, label text);
CREATE TABLE object(id text primary key, type text not null, label text, subtype text, props text, source_id text, method text, confidence real, version text);
CREATE TABLE object_type(type text primary key, id_pattern text);
CREATE TABLE relation(rel text primary key, domain text, range text, inverse text, meaning text);
CREATE TABLE run(id text primary key, kind text, books text, items_in int, items_ok int, items_rejected int, prompt_file text, output_file text, created text);
CREATE TABLE source(id text primary key, name text, license text, url text, about text, version text, file text, sha256 text, attribution text);
CREATE TABLE study_note(id text primary key, start_osis text, end_osis text, kind text, level int, book text, title text, text text, html_file text);
CREATE TABLE verse_mark(osis text, kind text, ref text);
CREATE INDEX edge_dst on edge(dst);
CREATE INDEX edge_src on edge(src);
