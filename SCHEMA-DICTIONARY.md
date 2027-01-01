# Bible Explorer schema dictionary

Build described: installed version **2026.12.24.0336** (BE-36), plus the UI index added on the test machine on Dec 24, 2026 at 11:27 AM ET (not installed on the PC).
Written Dec 24, 2026, about 11:35 AM ET, for the revised universal rule 2: an updated Markdown schema dictionary for every build that stores or organizes data.
Companion files: `SCHEMA.md` (data contract, design rules, changelog), `docs/ontology-pdf/Bible-Explorer-pseudo-ontology.pdf` (19-page PDF, 1:22 AM ET).

**Copyright note.** This file holds no ESV verse text and no ESV Study Bible note text. Private-layer rows are described by ids, types, counts and verse references only.

All databases were opened read-only. Counts, columns and JSON keys were read from the stored rows.

## 1. How the data is organized

Bible Explorer keeps a pseudo-ontology: a property graph in SQLite. Stable string ids (`person:abraham`, `verse:John.3.16`), a closed list of object types (`object_type`), a closed list of relationship types (`relation`), provenance on every row, and reversible identity links instead of deletes.

| Term | Meaning here | Where stored |
|---|---|---|
| Object type | A class of thing | `object.type`; declared list in `object_type` (18 declared, 16 with rows) |
| Object properties | Table columns plus keys inside the JSON `props` column | `object`, `edge`, and the tables of each store (T2) |
| Object instance | One row: an object, a link, or a record in a supporting store | T1, section 3 |
| Relationship type | A typed, directed link between two ids | `edge.rel`; declared in `relation` (T4) |
| Context tag | A stored label that says how to read a row: layer, source, method, attribution, versification, theme, scope, classification | section 5 |

Two layers: **open** (`data/ontology.sqlite`, no ESV content) and **private** (`data-private/ontology-esv.sqlite`, derived from the owner's ESV Study Bible ePub; Crossway copyright, personal use only). Ids are unique across both, so links may cross layers by id.

## 2. Object types and their properties

### T1. Object types, subtypes and JSON property keys (instances per type)

Common columns of every object row (`object` table): `id`, `type`, `label`, `subtype`, `props` (JSON), `source_id`, `method`, `confidence`, `version`.

| Type | Layer | Instances | Id pattern | Subtypes (count) | JSON props keys (rows carrying the key) |
|---|---|---:|---|---|---|
| Verse | open | 31,106 | `verse:<OSIS ref>` | (none) 31,102, non-kjv-numbering 4 | ord (31,105), interpretations (147), interpretive_status (147), note (1) |
| Lemma | open | 21,232 | `lemma:<extended Strong's, e.g. H0430G, G0025>` | hbo 11,682, grc 9,550 | lemma (21,232), translit (21,232), morph (21,232), gloss (21,232) |
| Person | open | 3,070 | `person:<slug of Theographic displayTitle>[-<theographic personID> if ambiguous]` | Male 2,875, Female 193, epithet 1, (none) 1 | gender (3,068), minYear (3,068), maxYear (3,068), isProperName (3,045), dates_note (86), birthYear (71), deathYear (61), interpretations (34), interpretive_status (34), surname (14), note (3), chronology (2), date_status (2), epithet (1), split_from (1), strongs (1) |
| Place | open | 1,537 | `place:<slug>[-<n>]` | (none) 553, City 441, Region 119, settlement 116, Landmark 54, Mountain 43 … | openbible (1,493), kjvName (1,296), esvName (1,272), latitude (1,246), longitude (1,246), featureType (743), precision (542), interpretations (314), interpretive_status (314), comment (215), featureSubType (67), merge_note (3), merged_into (3) |
| Chapter | open | 1,189 | `chapter:<Book>.<c>` | (none) 1,189 | book (1,189), chapter (1,189) |
| Event | open | 779 | `event:<slug>` | (none) 779 | dates_note (501), duration (501), startDate (501), range (278), interpretations (54), interpretive_status (54), notes (26), chronology (4), date_status (4) |
| Prophecy | open | 93 | `prophecy:<slug> (a promise/prediction with its OT anchor; fulfillment edges point to NT/OT verses)` | applied 36, explicit 24, ot-internal 20, traditional 13 | attribution (93), claim (93), evidence (93), fulfilment (93), promise (93), interpretations (48), interpretive_status (48) |
| Book | open | 66 | `book:<OSIS book>` | OT 39, NT 27 | chapters (66), ord (66), verses (66), interpretations (46), interpretive_status (46) |
| Group | open | 55 | `group:<slug> (people group, nation, tribe, sect, office)` | (none) 23, nation 11, office 9, people 4, tribe 3, community 2 … | kind (32), note (4), interpretations (1), interpretive_status (1) |
| Theme | open | 50 | `theme:<slug>` | (none) 50 | strongs (50), description (50), curator (50), interpretations (16), interpretive_status (16) |
| DivineName | open | 35 | `divine:<slug>` | compound 18, name 17 | anchor (35), gloss (35), original (35), strongs (35), interpretations (7), interpretive_status (7) |
| Covenant | open | 11 | `covenant:<slug>` | (none) 11 | description (11), sign (11), interpretations (5), interpretive_status (5) |
| StudyNote | private | 0 (not shipped) | `note:<BBCCCVVV[-BBCCCVVV]> (private)` | study, history_of_salvation, outline | start, end |
| Passage | private | 0 (not shipped) | `passage:<start>-<end>` | pericope, outline-3, outline-1, outline-4 | start, end, from_note |
| Media | private | 0 (not shipped) | `media:<epub object id> (private)` | chart, map, illustration, diagram | image, era, book, anchor, has_table |
| Article | private | 0 (not shipped) | `article:<slug> (private)` | book_introduction, article, section_introduction | book |
| CrossReference | both | 0 objects | `xref:ob:<n> (OpenBible, reified edge) / xref:esv:<verse>.<letter> (private)` | – | Cross reference (declared, stored as link rows, not objects) |
| Source | both | 0 objects | `src:<slug>` | – | Data source (declared, stored in the source table) |

### T2. Tables and columns of every store

**`data/ontology.sqlite`**: open ontology (pseudo-ontology, open layer) + UI index. File size 149,893,120 B (142.9 MB).

| Table | Rows | Columns |
|---|---:|---|
| alias | 3,557 | object_id, name, source_id |
| edge | 446,460 | id, src, rel, dst, ref_start, ref_end, source_id, method, confidence, version, attribution, note, props |
| external_id | 6,358 | object_id, scheme, value |
| interp_index | 827 | id, kind, type, label, status, n_readings, textual_variant, source_id, provenance, inherited_from |
| lemma_verse | 381,998 | lemma_id, osis, n |
| meta | 6 | k, v |
| object | 59,223 | id, type, label, subtype, props, source_id, method, confidence, version |
| object_type | 18 | type, id_pattern |
| relation | 36 | rel, domain, range, inverse, meaning |
| run | 9 | id, kind, books, items_in, items_ok, items_rejected, prompt_file, output_file, created |
| source | 17 | id, name, license, url, about, version, file, sha256, attribution |
| ui_alias | 103 | alias, ui_id, kind |
| ui_link | 327 | ui_id, rel, target, target_kind |
| ui_node | 163 | id, kind, label, description, selector, fallback_selector, screen, parent, nav_control, nav_instruction, open_steps, title_prefix, dynamic, deprecated_to, version |
| ui_shot | 948 | file, ui_id, basis |

**`data-private/ontology-esv.sqlite`**: private ontology (ESV Study Bible derived; Crossway copyright, personal use). Shipped as an empty schema (0 rows, not shipped content); DDL in `schema/`.

| Table | Rows | Columns |
|---|---:|---|
| alias | 0 (not shipped) | object_id, name, source_id |
| article | 0 (not shipped) | id, kind, book, title, file |
| article_link | 0 (not shipped) | section_id, to_start, to_end, label |
| article_section | 0 (not shipped) | id, article_id, seq, title, text |
| edge | 0 (not shipped) | id, src, rel, dst, ref_start, ref_end, source_id, method, confidence, version, attribution, note, props |
| esv_footnote | 0 (not shipped) | id, osis, text |
| esv_heading | 0 (not shipped) | id, osis, kind, text, seq |
| esv_verse | 0 (not shipped) | osis, book, chapter, verse, ord, text, para_start |
| esv_xref | 0 (not shipped) | id, from_osis, to_start, to_end, label |
| external_id | 0 (not shipped) | object_id, scheme, value |
| lemma_verse | 0 (not shipped) | lemma_id, osis, n |
| media | 0 (not shipped) | id, kind, title, era, caption, table_text, image, book, anchor_osis, context, file |
| media_link | 0 (not shipped) | media_id, to_start, to_end, label |
| meta | 0 (not shipped) | k, v |
| note_link | 0 (not shipped) | note_id, to_start, to_end, label |
| object | 0 (not shipped) | id, type, label, subtype, props, source_id, method, confidence, version |
| object_type | 0 (not shipped) | type, id_pattern |
| relation | 0 (not shipped) | rel, domain, range, inverse, meaning |
| run | 0 (not shipped) | id, kind, books, items_in, items_ok, items_rejected, prompt_file, output_file, created |
| source | 0 (not shipped) | id, name, license, url, about, version, file, sha256, attribution |
| study_note | 0 (not shipped) | id, start_osis, end_osis, kind, level, book, title, text, html_file |
| verse_mark | 0 (not shipped) | osis, kind, ref |

**`data-private/esv.sqlite`**: private merged ESV Study Bible db (esvsb-2.0): parsed ESV tables + a copy of the private ontology tables. Shipped as an empty schema (0 rows, not shipped content); DDL in `schema/`.

| Table | Rows | Columns |
|---|---:|---|
| alias | 0 (not shipped) | object_id, name, source_id |
| article | 0 (not shipped) | id, kind, book, title, file |
| article_fts | 0 (not shipped) | title, text, id, article_id |
| article_link | 0 (not shipped) | section_id, to_start, to_end, label |
| article_section | 0 (not shipped) | id, article_id, seq, title, text |
| edge | 0 (not shipped) | id, src, rel, dst, ref_start, ref_end, source_id, method, confidence, version, attribution, note, props |
| esv_footnote | 0 (not shipped) | id, osis, text |
| esv_fts | 0 (not shipped) | text, osis |
| esv_heading | 0 (not shipped) | id, osis, kind, text, seq |
| esv_media | 0 (not shipped) | id, file, rel_path, kind, title, caption, era, alt, credit, book, start_osis, end_osis, source_xhtml, bytes, width, height, context_json, source |
| esv_media_fts | 0 (not shipped) | id, title, caption, kind |
| esv_media_place | 0 (not shipped) | media_id, place_id, name |
| esv_note | 0 (not shipped) | id, start_osis, end_osis, kind, anchor, file, text, source |
| esv_note_fts | 0 (not shipped) | text |
| esv_title | 0 (not shipped) | osis, text, source |
| esv_verse | 0 (not shipped) | osis, book, chapter, verse, text, source, ord, para_start |
| esv_xref | 0 (not shipped) | id, from_osis, to_start, to_end, label |
| external_id | 0 (not shipped) | object_id, scheme, value |
| heading_fts | 0 (not shipped) | text, osis |
| lemma_verse | 0 (not shipped) | lemma_id, osis, n |
| media | 0 (not shipped) | id, kind, title, era, caption, table_text, image, book, anchor_osis, context, file |
| media_link | 0 (not shipped) | media_id, to_start, to_end, label |
| meta | 0 (not shipped) | k, v |
| note_link | 0 (not shipped) | note_id, to_start, to_end, label |
| object | 0 (not shipped) | id, type, label, subtype, props, source_id, method, confidence, version |
| object_type | 0 (not shipped) | type, id_pattern |
| relation | 0 (not shipped) | rel, domain, range, inverse, meaning |
| run | 0 (not shipped) | id, kind, books, items_in, items_ok, items_rejected, prompt_file, output_file, created |
| source | 0 (not shipped) | id, name, license, url, about, version, file, sha256, attribution |
| study_note | 0 (not shipped) | id, start_osis, end_osis, kind, level, book, title, text, html_file |
| study_note_fts | 0 (not shipped) | title, text, id, start_osis, end_osis |
| verse_mark | 0 (not shipped) | osis, kind, ref |

**`data/bible.sqlite`**: verse spine, KJV/ASV/WEB texts, Hebrew/Greek words, lemmas, OpenBible cross references. File size 157,249,536 B (150.0 MB).

| Table | Rows | Columns |
|---|---:|---|
| book | 66 | osis, ord, name, testament, chapters, verses |
| lemma | 21,232 | id, strong, lang, lemma, translit, morph, gloss, definition, source_id |
| meta | 3 | k, v |
| place | 1,342 | id, name, types, lon, lat, verse_count, source_id |
| place_verse | 8,742 | place_id, osis |
| source | 13 | id, name, license, url, about, version, file, sha256, attribution |
| translation | 4 | id, name, license, source_id, copyrighted, note |
| verse | 31,105 | osis, book, chapter, verse, ord, kjv |
| verse_fts | 93,286 | text, translation, osis |
| verse_text | 93,286 | translation, osis, text, source_id |
| word | 447,318 | id, osis, pos, lang, surface, translit, gloss, strong, strongs_all, morph, wtype, editions, source_id |
| xref | 344,799 | id, from_osis, to_start, to_end, votes, source_id |

**`data/alt.sqlite`**: alternate-language texts: Greek LXX, Latin Vulgate, Delitzsch Hebrew NT. File size 67,661,824 B (64.5 MB).

| Table | Rows | Columns |
|---|---:|---|
| alt_verse | 62,438 | lang, osis, src_ref, ord, text, english, note, source_id |
| alt_word | 585,426 | lang, osis, ord, pos, surface, translit, lemma, strong, gloss, gloss_kind, morph, divine |
| meta | 1 | k, v |
| source | 4 | id, name, license, url, about, version, file, sha256, attribution |
| textual_note | 9 | osis, lang, kind, title, note, cites |

**`data/commentary.sqlite`**: public-domain commentaries (Matthew Henry, JFB, Gill). File size 152,739,840 B (145.7 MB).

| Table | Rows | Columns |
|---|---:|---|
| comment | 52,221 | id, source_id, start_osis, end_osis, book, chapter, v1, v2, text |
| comment_fts | 52,221 | text |
| source | 3 | id, name, author, license, url, file, sha256, attribution |

**`data/reference.sqlite`**: public-domain dictionaries/encyclopedias, entry links, Wikipedia links, summaries. File size 90,906,624 B (86.7 MB).

| Table | Rows | Columns |
|---|---:|---|
| entity | 4,351 | id, type, label, mentions |
| entry | 40,539 | id, source_id, key, title, html, n_refs, guess |
| entry_fts | 40,539 | title, text |
| entry_link | 16,668 | entry_id, object_id, method, confidence, evidence |
| entry_ref | 297,427 | entry_id, osis, book, chapter, verse |
| meta | 4 | k, v |
| source | 13 | id, name, kind, author, year, license, url, about, version, file, sha256, attribution, label, n_entries, n_refs, n_linked_entities |
| summaries | 3,919 | object_id, method, text, meaning, verses, sources, entry_ids, caveat, built, version, n_sentences, grounded, entry_keys |
| summary_source | 6 | id, tag, ord, style, name, year |
| wiki_link | 1,490 | object_id, title, qid, url, kind, method, confidence, source_id, evidence, checked |

**`data/summaries.sqlite`**: earlier copy of entity summaries. File size 2,686,976 B (2.6 MB).

| Table | Rows | Columns |
|---|---:|---|
| summaries | 4,031 | object_id, method, text, meaning, verses, sources, entry_ids, caveat, built, version, n_sentences, grounded, entry_keys |
| summary_source | 10 | id, tag, ord, style, name, year |

**`data/geo.sqlite`**: map gazetteer. File size 6,242,304 B (6.0 MB).

| Table | Rows | Columns |
|---|---:|---|
| basemap | 7 | layer, geojson, source_id, note |
| candidate | 3,776 | id, place_id, rank, label, modern_name, lat, lon, score, km_from_best, is_best, attribution, votes, source_id, method, confidence, version, note |
| geometry | 1,001 | place_id, role, geojson, source_id, method, version, note |
| grok_match | 101 | place_id, target, target_id, lat, lon, accepted, reason, method, version |
| journey | 6 | id, label, person, color, stops, note, source_id, method, attribution, version |
| meta | 7 | k, v |
| place | 1,534 | id, label, kind, feature_type, lat, lon, tier, score, precision_m, modern_name, disputed, n_candidates, ob_id, pleiades_id, pleiades_km, theographic_km, mentions, note, coord_source_id, coord_method, tier_source_id, tier_method, modern_source_id, confidence, version, interpretive_status |
| place_link | 2,136 | place_id, other_id, other_type, label, rel, n, ref, sort |
| place_merge | 3 | dup_id, into_id, dup_label, reason, merged_at |
| place_verse | 10,236 | place_id, osis, book, chapter, verse, ord |
| source | 7 | id, name, license, url, about, version, file, sha256, attribution |

**`data-private/findings.sqlite`**: classified findings and fix tickets (private dir used by the local test server; data-private/findings.sqlite does not exist on the test machine). Shipped as an empty schema (0 rows, not shipped content); DDL in `schema/`.

| Table | Rows | Columns |
|---|---:|---|
| finding | 0 (not shipped) | id, check_id, error_class, cause, severity, object_type, source, count, examples, first_seen, last_seen, status, note |
| finding_event | 0 (not shipped) | n, at, finding_id, event, detail |
| sqlite_sequence | 0 (not shipped) | name, seq |
| ticket | 0 (not shipped) | id, finding_id, title, class, severity, affected, proposed_fix, status, verification, priority, created, updated |

**`data-private/conversations.sqlite`**: Ask conversations (analyst/user data). Shipped as an empty schema (0 rows, not shipped content); DDL in `schema/`.

| Table | Rows | Columns |
|---|---:|---|
| conversation | 0 (not shipped) | id, title, created, updated, summary, summary_upto, scope |
| turn | 0 (not shipped) | id, conv_id, seq, role, text, context, meta, created |

### T3. Embedding indexes (prepared for semantic search by the app and AI)

| Corpus | Folder | Layer | Model | Vectors | Files (.i8 + .bits + .ids + .scale + .meta.json) |
|---|---|---|---|---:|---:|
| cards | data/embed | open | nomic-embed-text:v1.5, dim 768 | 5,629 | 4,990,647 B (4.8 MB) |
| verses | data/embed | open | nomic-embed-text:v1.5, dim 768 | 31,105 | 27,305,874 B (26.0 MB) |
| articles | data-private/embed | private | nomic-embed-text:v1.5, dim 768 | 0 (not shipped) | not shipped |
| notes | data-private/embed | private | nomic-embed-text:v1.5, dim 768 | 0 (not shipped) | not shipped |

## 3. Instances per type and per store

"Imported" = copied from a source file. "Derived" = made by rules, Grok extraction or audit corrections. "Prepared for the app/AI" = built from the imported data for search, display or AI context.

| Store | Instance kind | Instances | Origin |
|---|---|---:|---|
| data/ontology.sqlite `object` | ontology objects, open layer (12 types, T1) | 59,223 | imported 58,722; Grok extraction 495; correction 6 |
| data/ontology.sqlite `edge` | links, open layer | 446,460 | imported 415,040; rule 20,733; correction 8,085; Grok extraction 2,602 |
| data/ontology.sqlite `lemma_verse` | Lemma occurs_in verse (materialised) | 381,998 | derived; 16,992 lemmas, 31,210 verse ids |
| data/ontology.sqlite `alias` | other names of objects | 3,557 | imported; covers 3,091 objects |
| data/ontology.sqlite `external_id` | ids in outside datasets | 6,358 | imported (Theographic 4,865; OpenBible 1,493) |
| data/ontology.sqlite `interp_index` | contested/ambiguous reading index | 827 | derived from the accuracy reviewer review |
| data/ontology.sqlite `run` | Grok extraction batches | 9 | build log |
| data/ontology.sqlite `source` | sources with licenses | 17 | imported/declared |
| data/ontology.sqlite `ui_node` / `ui_alias` / `ui_link` / `ui_shot` | UI index: screens + focus areas / aliases / UI links / screenshot links | 211 / 120 / 435 / 0 | prepared for docs, help and screenshots (section 7) |
| data-private/ontology-esv.sqlite `object` | ontology objects, private layer (4 types) | 0 (not shipped) | not shipped |
| data-private/ontology-esv.sqlite `edge` | links, private layer | 0 (not shipped) | not shipped |
| data-private/ontology-esv.sqlite parsed tables | esv_verse 0; study_note 0; note_link 0; esv_xref 0; esv_heading 0; esv_footnote 0; article 0; article_section 0; article_link 0; media 0; media_link 0; verse_mark 0 (all 0, not shipped) | 0 (not shipped) | imported from the ePub |
| data-private/esv.sqlite | merged private db: the same private ontology rows plus parsed tables, esv_note 0, esv_media 0, esv_title 0, and FTS indexes | 0 (not shipped) | imported; copy used by the app for study notes, articles and media |
| data/bible.sqlite | verse spine 31,105; verse_text 93,286 (KJV 31,102, ASV 31,086, WEB 31,098); word 447,318 (Hebrew 305,573, Greek 141,745); lemma 21,232; xref 344,799; place 1,342; place_verse 8,742; book 66 | see left | imported; verse_fts 93,286 prepared for search |
| data/alt.sqlite | alt_verse 62,438 (LXX 23,186; Vulgate 31,295; Delitzsch 7,957); alt_word 585,426 (LXX 475,793; Delitzsch 109,633); textual_note 9 | see left | imported |
| data/commentary.sqlite | comment 52,221 (Gill 31,090; JFB 16,882; Matthew Henry 4,249) | 52,221 | imported; comment_fts prepared for search |
| data/reference.sqlite | entry 40,539; entry_ref 297,427; entry_link 16,668; entity 4,351; wiki_link 1,490; summaries 3,919 | see left | imported; links and summaries derived |
| data/summaries.sqlite | summaries 4,031 | 4,031 | derived (earlier copy) |
| data/geo.sqlite | place 1,534; candidate 3,776; geometry 1,001; place_verse 10,236; place_link 2,136; journey 6; basemap 7; grok_match 101; place_merge 3 | see left | imported and derived |
| data/embed | verses 31,105 vectors; cards 5,629 vectors | 36,734 | prepared for semantic search (open) |
| data-private/embed | notes 0 vectors; articles 0 vectors (not shipped) | 0 (not shipped) | prepared for semantic search (private) |
| findings.sqlite (private dir; local test server uses data-private) | finding 0; ticket 0; finding_event 0 | 0 (not shipped) | derived by the background checker, classified (section 5) |
| data-private/conversations.sqlite | conversation 0; turn 0 | 0 (not shipped) | user/analyst data |
| data-private/study.json, view-state.json | personal notes, highlights, bookmarks, tags, history; last view | 0 (not shipped) | user data |
| data/*.json | divine_equivalents (36 names), speakers, theme_seeds (9 themes), timeline_ranges, sanity | see left | prepared lookups |

Ontology totals: 80,696 objects and 633,002 links across both layers.

## 4. Relationship types (links)

Direction is source → target as stored. Symmetric relations (spouse_of, sibling_of, parallel_to) are stored once. Cross references are stored as link rows whose ids are `xref:ob:<n>` or `xref:esv:<verse>.<letter>:<hash>`.

### T4. Relationship types (links)

| Relation | Meaning | Declared source → target | Inverse | Actual source → target (count) | Open links | Private links | Total | Source(s) | Method(s) |
|---|---|---|---|---|---:|---:|---:|---|---|
| cross_references | reified CrossReference (votes / ESV letter) | Verse → Verse | cross_referenced_by | Verse → Verse | 344,799 | 0 (not shipped) | 344,799 | src:esvsb, src:openbible-xref | correction, open-data import |
| cites | a verse reference inside a note/article/caption | StudyNote|Article|Media → Verse | cited_by | StudyNote → Verse, Article → Verse, Media → Verse | 0 | 0 (not shipped) | 0 | src:esvsb | open-data import |
| occurs_in | object is mentioned / narrated in the verse | Person|Place|Event|Group|Theme|DivineName|Covenant|Lemma → Verse|Passage | mentions | Person → Verse, Place → Verse, Group → Verse, DivineName → Verse | 44,677 | 0 (not shipped) | 44,677 | src:grok-extraction, src:openbible-geo, src:theographic | correction, grok extraction, open-data import |
| described_in | primary narrative of the object | Event|Covenant|Prophecy → Verse|Passage | describes | Event → Verse, Covenant → Verse | 18,965 | 0 (not shipped) | 18,965 | src:grok-extraction, src:theographic | grok extraction, open-data import |
| about | commentary or media keyed to a verse range | StudyNote|Article|Media → Verse|Passage|Book | has_note | StudyNote → Verse, Media → Verse, Media → Book, Article → Book | 0 | 0 (not shipped) | 0 | src:esvsb | open-data import |
| mentions | entity named in a note/caption | StudyNote|Media|Article|Event → Person|Place|Event|Group | mentioned_by | StudyNote → Person, StudyNote → Place, StudyNote → Group, Event → Person | 1 | 0 (not shipped) | 1 | src:esvsb, src:grok-extraction | correction, rule |
| has_theme | thematic tag (rule or Grok); interpretation-level | Verse|Passage|Book|Event → Theme | theme_of | Verse → Theme, Event → Theme | 14,166 | 0 (not shipped) | 14,166 | src:grok-extraction, src:onto-rules | grok extraction, rule |
| uses_divine_name | Hebrew/Greek divine name or title in the verse | Verse → DivineName | used_in | Verse → DivineName | 10,949 | 0 (not shipped) | 10,949 | src:accuracy-audit, src:onto-rules | correction, rule |
| part_of | containment | Verse|Chapter|Passage|Place|Event|Group → Chapter|Book|Place|Event|Group | has_part | Passage → Passage, Passage → Book, Chapter → Book, Event → Event … | 2,063 | 0 (not shipped) | 2,063 | src:accuracy-audit, src:esvsb, src:grok-extraction, src:kjv-ebible, src:onto-rules, src:theographic | correction, grok extraction, open-data import, rule |
| sibling_of | full or half sibling (symmetric) | Person → Person | sibling_of | Person → Person | 2,574 | 0 (not shipped) | 2,574 | src:theographic | open-data import |
| parent_of | biological/legal parent (genealogical) | Person → Person | child_of | Person → Person | 1,785 | 0 (not shipped) | 1,785 | src:theographic | open-data import |
| participant_in | – | Person|Group|DivineName → Event | has_participant | Person → Event, Group → Event | 1,726 | 0 (not shipped) | 1,726 | src:grok-extraction, src:theographic | correction, grok extraction, open-data import |
| derived_from_note | fact drawn from a study note (attribution ESV Study Bible) | * → StudyNote | source_of | Passage → StudyNote | 0 | 0 (not shipped) | 0 | src:esvsb | rule |
| author_of | traditional/attributed authorship (Theographic chaptersWritten or Grok) | Person → Book|Chapter | authored_by | Person → Chapter, Person → Book | 1,247 | 0 (not shipped) | 1,247 | src:grok-extraction, src:theographic | correction |
| prefigures | typology; always an attributed interpretation | Verse|Person|Event → Verse|Person|Event | prefigured_by | Verse → Verse, Person → Person | 5 | 0 (not shipped) | 5 | src:accuracy-audit, src:esvsb, src:grok-extraction | correction |
| member_of | membership of tribe/nation/sect/office | Person|Group → Group | has_member | Person → Group | 917 | 0 (not shipped) | 917 | src:grok-extraction, src:theographic | correction, grok extraction |
| occurred_at | – | Event → Place | site_of | Event → Place | 834 | 0 (not shipped) | 834 | src:grok-extraction, src:theographic | correction, grok extraction, open-data import |
| quotes | NT (or later OT) text explicitly quotes the earlier verse | Verse → Verse | quoted_by | Verse → Verse | 231 | 0 (not shipped) | 231 | src:esvsb, src:grok-extraction | correction, grok extraction, rule |
| depicts | – | Media → Place|Event|Person | depicted_in | Media → Place, Media → Person, Media → Group | 0 | 0 (not shipped) | 0 | src:esvsb | correction, rule |
| follows | chronological order (Theographic) | Event → Event | precedes | Event → Event | 500 | 0 (not shipped) | 500 | src:theographic | open-data import |
| same_as | reversible identity merge with method+confidence | * → * | same_as | Place → Place, Event → Event, Person → Person | 318 | 0 (not shipped) | 318 | src:accuracy-audit, src:accuracy-review, src:onto-rules, src:theographic | correction, open-data import, rule |
| fulfills | presented in Scripture or by an attributed source as fulfilling | Verse|Event → Prophecy|Verse | fulfilled_by | Verse → Prophecy | 140 | 0 (not shipped) | 140 | src:grok-extraction | grok extraction |
| spouse_of | married/partner (symmetric) | Person → Person | spouse_of | Person → Person | 107 | 0 (not shipped) | 107 | src:grok-extraction, src:theographic | grok extraction, open-data import |
| parallel_to | synoptic / Kings–Chronicles parallels (symmetric) | Passage|Verse → Passage|Verse | parallel_to | Verse → Verse | 96 | 0 (not shipped) | 96 | src:grok-extraction | grok extraction |
| promises | the anchor text of a prophecy/covenant promise | Prophecy|Covenant → Verse | promised_in | Prophecy → Verse | 93 | 0 (not shipped) | 93 | src:grok-extraction | grok extraction |
| born_at | – | Person → Place | birthplace_of | Person → Place | 79 | 0 (not shipped) | 79 | src:grok-extraction, src:theographic | grok extraction, open-data import |
| died_at | – | Person → Place | deathplace_of | Person → Place | 46 | 0 (not shipped) | 46 | src:theographic | open-data import |
| alludes_to | verbal or thematic allusion (weaker than quotes) | Verse → Verse | alluded_to_by | Verse → Verse | 46 | 0 (not shipped) | 46 | src:grok-extraction | grok extraction |
| succeeded_by | office succession | Person → Person | succeeds | Person → Person | 21 | 0 (not shipped) | 21 | src:grok-extraction | correction, grok extraction |
| party_to | – | Person|Group|DivineName → Covenant | has_party | Person → Covenant, DivineName → Covenant, Group → Covenant | 20 | 0 (not shipped) | 20 | src:grok-extraction | grok extraction |
| located_at | identified with a modern site (OpenBible) or near | Place → Place | location_of | Place → Place | 19 | 0 (not shipped) | 19 | src:theographic | open-data import |
| disciple_of | – | Person → Person | teacher_of | Person → Person | 16 | 0 (not shipped) | 16 | src:grok-extraction | grok extraction |
| prophet_to | – | Person → Group|Place|Person | addressed_by | Person → Person, Person → Group, Person → Place | 14 | 0 (not shipped) | 14 | src:grok-extraction | grok extraction |
| rules_over | king/governor | Person → Place|Group | ruled_by | Person → Place | 6 | 0 (not shipped) | 6 | src:grok-extraction | grok extraction |
| name_of | lemma that names the entity | Lemma → Person|Place|DivineName|Group | has_lemma | – | 0 | 0 (not shipped) | 0 |  |  |
| sign_of | – | * → Covenant | has_sign | – | 0 | 0 (not shipped) | 0 |  |  |
| **Total** | | | | | **446,460** | 0 (not shipped) | **446,460** | | |

Declared relations: 36. Relations with stored links: 34. Declared but with no stored links: name_of, sign_of.

## 5. Context tags

Bible Explorer has no field named "context tags". The stored fields below play that role: each one tells the app, the AI or a reader how to treat a row and what context it belongs to.

| Context tag | What it tells you | Values | Stored in |
|---|---|---|---|
| Layer | Open data or private ESV-derived data | open, private | Which file holds the row: `data/ontology.sqlite` (open) or `data-private/ontology-esv.sqlite` / `esv.sqlite` (private). Embedding `*.meta.json` field `layer`. |
| Source | Where the row came from, with license | 17 open sources (e.g. `src:theographic`, `src:openbible-xref`, `src:stepbible-tahot`), private `src:esvsb` | `source_id` on objects, links and rows of every store → `source` (name, license, url, version, sha256, attribution) |
| Method | How the row was made | open-data import, rule, grok extraction, correction | `method` on `object` and `edge`; `props.orig_method` keeps the method before a correction |
| Confidence | How sure the fact is | 0 to 1 | `confidence` on `object` and `edge`; `entry_link.confidence`, `wiki_link.confidence` |
| Version | Which build or fix wrote the row | onto-1.0.0, +fix-1.0.0, +interp-1.0.0 | `version` |
| Attribution | Who holds a view | e.g. "ESV Study Bible (Crossway)", "OpenBible.info (CC BY)", tradition names | `edge.attribution` (346,257 open links, 166,001 private links), `props.attribution` (all 93 Prophecy objects), `candidate.attribution`, `journey.attribution` |
| Interpretation label | Marks interpretation rather than plain fact | Prophecy subtype explicit / applied / ot-internal / traditional; link types prefigures, fulfills, has_theme are interpretation-level | `object.subtype` (Prophecy), `relation.meaning`, UI labels ("interpretation") |
| Contested-reading status | Whether readings differ, and how | ambiguous 342, multiple_traditional_readings 195, contested 171, textual_variant 80, historicity_debated 27, canon_dispute 12 (interp_index) | `interp_index.status`; `props.interpretive_status` and `props.interpretations` on objects and links; `interpretations.has_red_flag`, `has_yellow_flag`, `n_red`, `n_yellow` (source checks) |
| Versification | Which verse numbering a row uses | KJV spine; WEB/ESV-only numbering; source-edition refs | `verse.kjv`, Verse `subtype` = non-kjv-numbering (4), `alt_verse.src_ref`, findings with error_class "versification difference" |
| Theme tag | Study theme attached to a verse or event | 50 themes | `has_theme` links (14,166); Theme `props.strongs`; `data/theme_seeds.json` |
| Subtype | Finer class used for filtering | e.g. Book OT/NT, Lemma hbo/grc, StudyNote study/outline/history_of_salvation, Media chart/map | `object.subtype` (T1) |
| Divine-name layer | Divine name or title used in a verse | 35 divine names | `uses_divine_name` links (10,949); `alt_word.divine`, `word` Strong's tags |
| Map certainty | How certain a place location is | certain 916, probable 350, possible 230, unknown 38; disputed | `geo.place.tier`, `geo.place.disputed`, `geo.place.interpretive_status` |
| Ask context scope | Which passages go with a question | open passage; added passages; "only search within" | `conversation.scope`; `turn.context` (JSON: label, verses); `turn.meta` (cited, unsupported, model) |
| Finding classification | How a found error is classified | error_class, cause, severity (error/warn/info), object_type, source, status (open/expected/fixed/verified) | `findings.sqlite`: `finding` and `ticket` (status open/in progress/fixed/verified/won't fix) |
| UI context | Which screen or panel shows a thing | 163 UI ids | `ui_node`, `ui_link` rel `shows` (section 7) |

## 6. Numbers: file sizes and performance

### 6.1 File sizes

| File | Bytes | MB |
|---|---:|---:|
| data/bible.sqlite | 0 (not shipped) | 150.0 |
| data/commentary.sqlite | 0 (not shipped) | 145.7 |
| data/ontology.sqlite (with UI index) | 0 (not shipped) | 142.9 |
| data-private/esv.sqlite | 0 (not shipped) | 111.0 |
| data/reference.sqlite | 0 (not shipped) | 86.7 |
| data-private/ontology-esv.sqlite | 0 (not shipped) | 78.7 |
| data/alt.sqlite | 0 (not shipped) | 64.5 |
| data/embed (verses + cards) | 0 (not shipped) | 30.8 |
| data-private/embed (notes + articles) | 0 (not shipped) | 16.5 |
| data-private/esvsb.epub | 0 (not shipped) | 84.7 |
| data/geo.sqlite | 0 (not shipped) | 6.0 |
| data-private/tile-cache.sqlite | 0 (not shipped) | 6.5 |
| data/summaries.sqlite | 0 (not shipped) | 2.6 |
| data-private/conversations.sqlite | 0 (not shipped) | 1.6 |
| data-private/findings.sqlite | 0 (not shipped) | 0.1 |

### 6.2 Performance

Measured Dec 24, 2026, about 11:25 AM ET, on the test machine (8 CPU cores), Python sqlite3 (SQLite 3.46.1), databases opened read-only, page cache warm. Each lookup ran 5 warm-up calls, then 100 to 400 timed calls with different keys; the table gives the median and 95th percentile per call. Script: `build-notes-be39/perf.py`, output `build-notes-be39/perf.txt`.

| Lookup | Median ms | p95 ms |
|---|---:|---:|
| Open ontology: links of one object, out + in (400 Person ids), uses edge_src / edge_dst | 0.010 | 0.030 |
| Open ontology: links of one Verse object | 0.049 | 0.134 |
| Private ontology: links of one StudyNote object | 0.009 | 0.021 |
| Open ontology: object by id | 0.007 | 0.008 |
| bible.sqlite: verse text for one verse with translation given (KJV/ASV/WEB) | 0.009 | – |
| bible.sqlite: verse text for one verse, all translations, filtered by osis only (scans verse_text: key is translation + osis) | 6.147 | 6.869 |
| bible.sqlite: original-language words of one verse | 0.026 | 0.039 |
| bible.sqlite: OpenBible cross references from one verse | 0.017 | 0.029 |
| Open ontology: lemma occurrences (lemma_verse) | 0.006 | 0.040 |
| bible.sqlite: FTS5 word search, KJV | 0.071 | 0.100 |
| bible.sqlite: FTS5 phrase search, all translations | 0.104 | 0.108 |
| reference.sqlite: dictionary FTS search | 0.026 | 0.241 |
| commentary.sqlite: commentary FTS search | 0.028 | 0.251 |

Query plan for link lookup: `SEARCH edge USING INDEX edge_src` and `SEARCH edge USING INDEX edge_dst`. Before those indexes (BE-36) a link lookup took about 36 to 41 ms.
Finding: fetching a verse by osis without naming the translation scans all 93,286 verse_text rows (about 6 ms). Naming the translation makes it about 0.01 ms. An index on verse_text(osis) would fix it; not changed here.

## 7. UI index (screens and controls in the pseudo-ontology)

Modelled on Code Explorer's `runtime/app/ui_ontology.py`: stable semantic ids for screens and focus areas, each with label, description, current selector, aliases, parent screen, navigation control and instruction, and open steps. Docs, help and screenshot scripts use the ids, not raw selectors, so a UI change only needs the index updated (plus aliases for old ids).

Storage: four new tables in `data/ontology.sqlite` (`ui_node`, `ui_alias`, `ui_link`, `ui_shot`), not new rows in `object`. Reasons: the audit check O1 flags objects whose type is not in `object_type`, and UI rows are not Bible data; separate tables leave all Bible object and link counts unchanged and are still listed by `/api/ontology/meta`.

| Item | Count |
|---|---:|
| UI nodes | 211 |
| Screens (panels, tabs, drawer views, menus, popups) | 47 |
| Focus areas (buttons, inputs, dropdowns, lists) | 164 |
| Aliases | 120 |
| UI links | 435 |
| Screenshot links (screenshots not shipped) | 0 |
| Selector audit (`tools/audit_ui_index.py`) | 212 selectors checked, 0 issues |

Tools: `tools/ui_index_def.py` (definition), `tools/build_ui_index.py` (writes the tables), `tools/ui_index.py <id>` (returns selector, steps to open, data types shown, screenshots; follows aliases), `tools/audit_ui_index.py`, `tools/ui_shot.mjs <id> <out.png>` (screenshot through the id).

### T5. UI index tables (new in this build step, in data/ontology.sqlite)

| Table | Rows | Columns |
|---|---:|---|
| ui_node | 211 | id, kind, label, description, selector, fallback_selector, screen, parent, nav_control, nav_instruction, open_steps, title_prefix, dynamic, deprecated_to, version |
| ui_alias | 120 | alias, ui_id, kind |
| ui_link | 435 | ui_id, rel, target, target_kind |
| ui_shot | 0 | file, ui_id, basis |

### T6. UI screens (ui_node, kind = screen)

| UI id | Label | Selector | Parent | How to open | Shows (object types) |
|---|---|---|---|---|---|
| `alternate-language` | Alternate language panel | `#words-panel` | side-column | Click a verse in the reader. | Lemma, Verse |
| `app` | Bible Explorer window | `body` | – | Open the app in the browser (local test server http://127.0.0.1:8799). | Book, Chapter, Verse |
| `article-view` | Article drawer | `#drawer` | drawer | Open the Articles tab and click an article. | Article |
| `ask-panel` | Ask (local AI) panel | `#ask-panel` | app | Always visible. | Article, StudyNote, Verse |
| `books-list` | Books list | `#rail` | app | Always visible. | Book, Chapter |
| `context-picker` | Add context popup | `#scope-pop` | ask-panel | Click + Context in the Ask panel. | Book, Chapter, Passage |
| `data-checks` | Data checks drawer (findings and tickets) | `#drawer` | drawer | Click the Checks item in the status bar. | – |
| `drawer` | Right-hand drawer | `#drawer` | app | Always visible. | – |
| `entity-card` | Entity card drawer | `#drawer` | drawer | Open the People · places · events tab and click an entity chip. | Event, Group, Person, Place, Theme |
| `family-graph` | Family and relationships drawer | `#drawer` | drawer | Open the Tools menu in the reader header and click Family. | Group, Person |
| `gallery` | Gallery drawer | `#drawer` | drawer | Open the Tools menu in the reader header and click Gallery. | Media |
| `graph-cross-reference-arcs` | Cross-reference arcs drawer | `#drawer` | drawer | Open the Tools menu in the reader header and click Cross-reference arcs. | Book, CrossReference, Verse |
| `graph-heatmap` | Heatmap drawer | `#drawer` | drawer | Open the Tools menu in the reader header and click Heatmaps. | Chapter, Lemma, Theme |
| `graph-passage-network` | Passage network drawer | `#drawer` | drawer | Select a verse, open the Tools menu and click Passage network. | CrossReference, Verse |
| `graph-people-places` | People, places and events drawer | `#drawer` | drawer | Open the Tools menu in the reader header and click People & places. | Event, Person, Place |
| `graph-quotations` | Quotations, fulfilments and parallels drawer | `#drawer` | drawer | Open the Tools menu in the reader header and click Quotations & fulfilments. | Prophecy, Verse |
| `help-chat` | Help drawer (Help chat) | `#drawer` | drawer | Click Help in the title bar (or press F1). | – |
| `interpretations-drawer` | Interpretations drawer | `#drawer` | drawer | Click an interpretation badge (in the reader or on an entity card). | Person, Place, Prophecy, Verse |
| `map-in-map-drawer` | In-map drawer | `#map-drawer` | map-panel | Open the map, then click View more, a verse reference or a Reference button in the map side panel. | Place, Verse |
| `map-panel` | Map panel | `#map-panel` | app | Click Map in the toolbar (or press M). | Event, Person, Place |
| `media-viewer` | Media viewer drawer | `#drawer` | drawer | Open the Maps & media tab and click an image. | Media |
| `menu-tools` | Tools menu | `#menu-tools .bemenu-pop` | reader | Click Tools ▾ in the reader header. | – |
| `menu-verse` | Verse menu | `#menu-verse .bemenu-pop` | reader | Click Verse ▾ in the reader header. | Verse |
| `menu-view` | View menu | `#menu-view .bemenu-pop` | reader | Click View ▾ in the reader header. | – |
| `passage-guide` | Passage guide drawer | `#drawer` | drawer | Open the Tools menu in the reader header and click Passage guide. | CrossReference, Event, Lemma, Media, Person, Place, StudyNote, Theme, Verse |
| `reader` | Reader | `#reader` | app | Always visible. | Book, Chapter, DivineName, Verse |
| `reference-panel` | Reference panel | `#ref-panel` | app | Click Reference in the title bar. | Event, Person, Place |
| `search-everything` | Search everything drawer | `#drawer` | drawer | Open the Tools menu in the reader header and click Search all. | Article, StudyNote, Verse |
| `selection-menu` | Selection menu (Ask local AI) | `#selmenu` | reader | Select some text in the reader or a panel. | Verse |
| `side-column` | Side column | `#side` | app | Always visible. | – |
| `side-tabs` | Side tabs | `#side-tabs` | side-column | Always visible. | – |
| `sources-licenses` | Sources & licenses drawer | `#drawer` | drawer | Click Sources & licenses in the status bar. | Source |
| `speakers-legend` | Speakers legend | `#spk-legend` | reader | Open the Tools menu and click Speakers. | Person, Verse |
| `status-bar` | Status bar | `#status` | app | Always visible. | Source |
| `tab-articles` | Articles tab | `#art-panel` | side-column | Click the Articles tab in the side column. | Article, Book |
| `tab-cross-references` | Cross references tab | `#xref-panel` | side-column | Click the Cross references tab in the side column, then click a verse. | CrossReference, Verse |
| `tab-maps-media` | Maps & media tab | `#media-panel` | side-column | Click the Maps & media tab in the side column. | Media, Passage |
| `tab-people-places-events` | People · places · events tab | `#ents-panel` | side-column | Click the People · places · events tab in the side column. | DivineName, Event, Group, Passage, Person, Place, Theme |
| `tab-study-notes` | Study notes tab | `#notes-panel` | side-column | Click the Study notes tab in the side column, then click a verse. | StudyNote, Verse |
| `timeline` | Timeline drawer | `#drawer` | drawer | Open the Tools menu in the reader header and click Timeline. | Event, Person |
| `title-bar` | Title bar | `#titlebar` | app | Always visible. | – |
| `toolbar` | Toolbar | `#toolbar` | app | Always visible. | Verse |
| `topics-browser` | Topics drawer | `#drawer` | drawer | Open the Tools menu in the reader header and click Topics. | Verse |

### T7. UI focus areas (ui_node, kind = focus)

| UI id | Label | Selector | Screen |
|---|---|---|---|
| `alt-language-alt-btn` | Alternate text button | `#alt-sw button[data-alt=alt]` | alternate-language |
| `alt-language-latin-btn` | Latin button | `#alt-sw button[data-alt=lat]` | alternate-language |
| `alt-language-original-btn` | Original language button | `#alt-sw button[data-alt=orig]` | alternate-language |
| `alt-language-switch` | Alternate language switch | `#alt-sw` | alternate-language |
| `tts-play-btn` | Hear button | `#tts-play` | alternate-language |
| `words-body` | Alternate language text | `#words-body` | alternate-language |
| `words-source` | Alternate language source line | `#words-src` | alternate-language |
| `resize-books` | Books list resize handle | `#rz-books` | app |
| `resize-side` | Side column resize handle | `#rz-side` | app |
| `ask-btn` | Ask button | `#ask-btn` | ask-panel |
| `ask-context-add-btn` | + Context button | `#ask-scope-add` | ask-panel |
| `ask-context-chip` | Open-passage context chip | `#ask-ctx` | ask-panel |
| `ask-conversations-select` | Past conversations dropdown | `#ask-convs` | ask-panel |
| `ask-deep-checkbox` | Deep checkbox | `#ask-deep` | ask-panel |
| `ask-input` | Question box | `#ask-input` | ask-panel |
| `ask-mode-select` | Answer mode dropdown | `#ask-mode` | ask-panel |
| `ask-model-select` | AI model dropdown (Ask) | `#ask-model-sel` | ask-panel |
| `ask-new-chat-btn` | New chat button | `#ask-new` | ask-panel |
| `ask-output` | Answer area | `#ask-out` | ask-panel |
| `ask-scope-chips` | Added context chips | `#ask-scope` | ask-panel |
| `ask-stop-btn` | Stop button | `#ask-stop` | ask-panel |
| `resize-ask` | Ask panel resize handle | `#ask-resize` | ask-panel |
| `book-item` | Book entry | `#book-tree .bk` | books-list |
| `chapter-links` | Chapter links | `#book-tree .chs a` | books-list |
| `scope-add-btn` | Add (book/chapters) | `#scope-addbtn` | context-picker |
| `scope-book-select` | Context book dropdown | `#scope-book` | context-picker |
| `scope-mode-choice` | Add to context / Only search within | `.scope-mode` | context-picker |
| `scope-quick-picks` | Quick picks | `#scope-quick` | context-picker |
| `scope-typed-input` | Typed references box | `#scope-typed` | context-picker |
| `drawer-body` | Drawer content | `#drawer-body` | drawer |
| `drawer-close-btn` | Drawer close button | `#drawer-close` | drawer |
| `drawer-title` | Drawer title | `#drawer-title` | drawer |
| `help-model-select` | AI model dropdown (Help) | `#help-model-sel` | help-chat |
| `help-output` | Help answer area | `#help-out` | help-chat |
| `help-question-input` | Help question box | `#help-q` | help-chat |
| `map-base-select` | Base map dropdown | `#map-base` | map-panel |
| `map-basemap-switch` | Satellite / Plain / Terrain switch | `#map-seg` | map-panel |
| `map-canvas` | Map canvas | `#map-leaflet` | map-panel |
| `map-close-btn` | Close map button | `#map-close` | map-panel |
| `map-filter-chip` | Map filter chip | `#map-filter-chip` | map-panel |
| `map-journey-select` | Journey dropdown | `#map-journey` | map-panel |
| `map-place-search` | Find a place box | `#map-q` | map-panel |
| `map-show-select` | Show filter dropdown | `#map-mode` | map-panel |
| `map-side-list` | Map side list | `#map-side` | map-panel |
| `tools-arcs-btn` | Cross-reference arcs | `#vz-arcs-btn` | menu-tools |
| `tools-family-btn` | Family | `#fg-btn` | menu-tools |
| `tools-gallery-btn` | Gallery | `#menu-tools #gallery-btn` | menu-tools |
| `tools-graphs-section` | Graphs section | `#vz-sec` | menu-tools |
| `tools-heatmap-btn` | Heatmaps | `#vz-heat-btn` | menu-tools |
| `tools-links-btn` | Quotations & fulfilments | `#vz-links-btn` | menu-tools |
| `tools-network-btn` | Passage network | `#vz-net-btn` | menu-tools |
| `tools-passage-guide-btn` | Passage guide | `#guide-btn` | menu-tools |
| `tools-people-btn` | People & places | `#vz-ppl-btn` | menu-tools |
| `tools-search-all-btn` | Search all | `#sa-btn` | menu-tools |
| `tools-speakers-btn` | Speakers | `#spk-btn` | menu-tools |
| `tools-timeline-btn` | Timeline | `#tl-btn` | menu-tools |
| `tools-topics-btn` | Topics | `#topics-btn` | menu-tools |
| `study-bar` | Verse study bar | `#study-bar` | menu-verse |
| `verse-bookmark-btn` | Bookmark button | `#study-bar button[data-a=bm]` | menu-verse |
| `verse-highlight-select` | Highlight dropdown | `#study-bar select[data-a=hl]` | menu-verse |
| `verse-note-btn` | Note button | `#study-bar button[data-a=note]` | menu-verse |
| `verse-tag-btn` | Tag button | `#study-bar button[data-a=tag]` | menu-verse |
| `font-larger-btn` | Larger text | `#font-up` | menu-view |
| `font-smaller-btn` | Smaller text | `#font-dn` | menu-view |
| `history-select` | Recent and saved passages dropdown | `#hist-sel` | menu-view |
| `layout-select` | Saved layouts dropdown | `#lay-sel` | menu-view |
| `reader-map-btn` | Map this chapter | `#reader-map-btn` | menu-view |
| `view-layout-bar` | Text size and layouts | `.lay-bar` | menu-view |
| `chapter-next-btn` | Next chapter button | `#ch-next` | reader |
| `chapter-prev-btn` | Previous chapter button | `#ch-prev` | reader |
| `esv-notice` | ESV copyright notice | `#esv-notice` | reader |
| `interpretation-badge` | Interpretation badge | `.ibadge` | reader |
| `menu-tools-btn` | Tools ▾ menu button | `#menu-tools .bemenu-btn` | reader |
| `menu-verse-btn` | Verse ▾ menu button | `#menu-verse .bemenu-btn` | reader |
| `menu-view-btn` | View ▾ menu button | `#menu-view .bemenu-btn` | reader |
| `reader-body` | Reader text area | `#reader-body` | reader |
| `reader-note` | Reader note | `#reader-note` | reader |
| `reader-title` | Reader title | `#reader-title` | reader |
| `reader-verse-row` | Verse row | `#reader-body tr[data-o]` | reader |
| `verse-number` | Verse number cell | `#reader-body td.vn` | reader |
| `entity-ask-input` | Ask about this entry box | `#sm-q` | reference-panel |
| `entity-ask-model-select` | AI model dropdown (entry) | `#sm-model-sel` | reference-panel |
| `reference-body` | Reference entry area | `#ref-body` | reference-panel |
| `reference-close-btn` | Close Reference button | `#ref-close` | reference-panel |
| `reference-search-input` | Dictionary search box | `#ref-q` | reference-panel |
| `reference-tabs` | Reference source tabs | `#ref-tabs` | reference-panel |
| `selection-hear-btn` | Hear in alternate language | `#tts-sel` | selection-menu |
| `resize-alternate-language` | Alternate language resize handle | `#rz-words` | side-column |
| `side-tab-articles` | Articles tab button | `#side-tabs button[data-tab=art-panel]` | side-tabs |
| `side-tab-cross-references` | Cross references tab button | `#side-tabs button[data-tab=xref-panel]` | side-tabs |
| `side-tab-maps-media` | Maps & media tab button | `#side-tabs button[data-tab=media-panel]` | side-tabs |
| `side-tab-people-places-events` | People · places · events tab button | `#side-tabs button[data-tab=ents-panel]` | side-tabs |
| `side-tab-study-notes` | Study notes tab button | `#side-tabs button[data-tab=notes-panel]` | side-tabs |
| `sources-link` | Sources & licenses link | `#sources-link` | status-bar |
| `status-checks` | Checks item | `#st-consistency` | status-bar |
| `status-data` | Data summary | `#st-data` | status-bar |
| `article-link` | Article link | `#art-body .art-open` | tab-articles |
| `articles-body` | Articles list | `#art-body` | tab-articles |
| `articles-search-input` | Article search box | `#art-q` | tab-articles |
| `xref-body` | Cross references list | `#xref-body` | tab-cross-references |
| `xref-votes-input` | Minimum votes filter | `#xref-votes` | tab-cross-references |
| `media-body` | Maps & media grid | `#media-body` | tab-maps-media |
| `media-card` | Media card | `#media-body .mcard` | tab-maps-media |
| `media-open-gallery-btn` | Open gallery button | `#gallery-btn2` | tab-maps-media |
| `entity-chip` | Entity chip | `#ents-body .chip.ent` | tab-people-places-events |
| `ents-body` | Entities list | `#ents-body` | tab-people-places-events |
| `notes-body` | Study notes list | `#notes-body` | tab-study-notes |
| `notes-title` | Study notes passage label | `#notes-title` | tab-study-notes |
| `ai-status-chip` | AI status chip | `#ai-chip` | title-bar |
| `breadcrumb` | Reference breadcrumb | `#crumb` | title-bar |
| `esv-status-chip` | ESV status chip | `#esv-chip` | title-bar |
| `help-btn` | Help button | `#help-btn` | title-bar |
| `reference-btn` | Reference button | `#ref-btn` | title-bar |
| `theme-btn` | Light / dark button | `#theme-btn` | title-bar |
| `divine-names-checkbox` | Divine names checkbox | `#names-box` | toolbar |
| `gallery-btn` | Gallery button (toolbar) | `#gallery-btn` | toolbar |
| `map-btn` | Map button | `#map-btn` | toolbar |
| `reference-input` | Reference box | `#ref-input` | toolbar |
| `search-input` | Word search box | `#search-input` | toolbar |
| `translation-checkboxes` | Translation checkboxes | `#tr-boxes` | toolbar |

### T8. Screenshots linked to UI ids (ui_shot), by UI id

Screenshots are not shipped in this copy (0 screenshot links). The screenshot index is rebuilt locally by `tools/build_ui_index.py` when a `shots/` folder exists.

## 7a. UI Design Tokens

Defined in app/static/theme.css. The same data-theme attribute sets the global theme or overrides an individual panel. This table lists the main tokens; theme.css contains the full set of component, highlight, speaker, grammar, map, and visualization tokens.

| Token | Role | Light value | Dark value |
|---|---|---|---|
| `--fs` | Default UI text | `13px` | `13px` |
| `--fs-small` | Minimum text size; captions and badges | `12px` | `12px` |
| `--reader-fs` | Bible reader text | `14px` | `14px` |
| `--bg` | Page background | `#dce4ef` | `#1a1c20` |
| `--panel` | Panel background | `#f3f6fa` | `#1e2026` |
| `--panel-alt` | Alternate panel background | `#e9eef5` | `#262830` |
| `--fg` | Primary text | `#1b1e24` | `#e6e7ea` |
| `--fg-muted` | Muted text (alias of --fg-dim) | `#515965` | `#bec2c9` |
| `--fg-faint` | Secondary and source text | `#565e68` | `#b6bbc1` |
| `--link` | Links | `#0b59c0` | `#89beff` |
| `--accent` | Accent text and controls | `#1e5aa8` | `#8ac0f0` |
| `--accent-fg` | Text on accent background | `#ffffff` | `#101820` |
| `--sel-bg` | Selected item background | `#d0dcee` | `#243b59` |
| `--hl-sel` | Selected reader verse | `#cfdbec` | `#243b59` |
| `--hover-bg` | Hover background | `#e6f0fc` | `#262d36` |
| `--focus` | Keyboard focus outline | `#0b4fa8` | `#a8d4ff` |
| `--ok` | Success status | `#276b33` | `#79cd85` |
| `--warn` | Warning status | `#825500` | `#e7b15a` |
| `--bad` | Error status | `#a03030` | `#f5a69d` |
| `--spec` | Speculation status | `#7a3ea8` | `#d5abed` |
| `--analyst` | Analyst annotation status | `#795807` | `#d6b85b` |
| `--timeline-tick` | Timeline tick labels | `#595f65` | `#b9bcbe` |
| `--visualization-bg` | Timeline and visualization background | `#fbfbfc` | `#1e2026` |
| `--confidence-certain-bg` | Map confidence: certain | `#1a7f37` | `#1a7f37` |
| `--confidence-probable-bg` | Map confidence: probable | `#2f6fd6` | `#2f6fd6` |
| `--confidence-possible-bg` | Map confidence: possible | `#a36800` | `#a36800` |
| `--confidence-unknown-bg` | Map confidence: unknown | `#757575` | `#757575` |
| `--badge-interpretation-fg` | Interpretation badge text | `#6b4e00` | `#f5d98e` |
| `--badge-interpretation-bg` | Interpretation badge background | `#fff6d8` | `#3b321b` |
| `--flag-danger-bg` | Source-check error badge | `#c62828` | `#b32626` |
| `--flag-warning-bg` | Source-check warning badge | `#fff1b8` | `#493d19` |
| `--control-min` | Minimum control height and button width | `24px` | `24px` |
| `--control-height` | Title bar and toolbar control height | `28px` | `28px` |
| `--space-*` | Spacing scale | `--space-0` 0, `--space-05` 2px, `--space-1` 4px, `--space-2` 8px, `--space-3` 12px, `--space-4` 16px, `--space-5` 24px, `--space-6` 32px, `--space-7` 40px, `--space-8` 48px, `--space-9` 64px, `--space-10` 80px | Same |
| `--radius-sm`, `--radius-md`, `--radius-lg`, `--radius-pill`, `--radius-round` | Corner radii | 4px, 8px, 12px, 999px, 50% | Same |
| `--overlay-top`, `--overlay-bottom` | Fixed drawer and map boundaries, measured from title and status bars by layout.js | Runtime measurements | Same |

Static verification (build-notes-be41/verify_ui_spec.py): raw hex colors outside theme.css 194 → 0; font declarations below 12px 86 → 0; off-scale margin, padding, and gap declarations 168 → 0. The bundled Leaflet stylesheet is unchanged and checksum-verified; application CSS overrides its controls.

Stylesheet sizes: theme.css 3,693 → 17,363 bytes; app.css 26,327 → 35,759 bytes. UI index unchanged: 163 nodes, 164 selectors checked, 0 issues.


## 7b. AI Backend Setting, Grok Build CLI Status & Audit Schema

Updated in BE-43 (box copy only; see `docs/grok-mcp-security.md`):

- **Backend setting** (`<private_dir>/ai-backend.json`, non-secret): `backend` (`local` default | `grok_cli`), `cli_path` (absolute path to the Grok Build CLI, default `grok`).
- **CLI status object** (`GET /api/ai/backend`, `GET /api/grok/status`): `backend`, `default_backend`, `backends` ([{id, label}]), `cli_path`, `default_cli_path`, `cli_found` (bool, file-existence check only), `cli_check` (`file_exists_only`), `timeout_s`, `login_hint`, `cli_status_text`.
- **Answer events**: `final.backend_notice` (string or null) — set when Grok CLI mode fell back to the local model, e.g. "Grok CLI unavailable (not found) — answered with local model qwen3.5:9b"; `final.label` says "Grok Build CLI" when the CLI answered.
- **Model defaults**: local again — Ask/Entity `qwen3.5:9b`, Help `qwen3.5:4b`. The cloud model list was removed.
- **Security module** `app/grok_bridge.py` (`GrokGuard`): loopback guards, per-boot session token, single-use turn nonce, audit ring buffer (`seq`, `at`, `event`, `ok`, `model`, `tool`, `latency_ms`, `detail`; last 200, memory only).
- **Local stdio MCP server** `app/bible_mcp_server.py`: kept (8 read-only Bible tools); no app path calls it now.


## 7c. Distant Kinship Bridge Endpoints & UI Index (Box Copy)

Added for the 8 approved Distant Kinship bridges (all read-only, loopback `127.0.0.1`, open-layer / attributed interpretation):
- `GET /api/timeline/passage?book=<OSIS>&chapter=<n>` — returns historical `Event` records linked via `described_in` to verses in the open chapter (`events_by_osis`) for Reader verse timeline markers (Bridge 6).
- `GET /api/commentary?osis=<OSIS>&source=<source_id>&book=<OSIS>&chapter=<n>` — enhanced read-only commentary endpoint supporting optional `source` filtering, chapter-level lookup, and a `sources` metadata list for the Commentary side tab (Bridge 1).
- `GET /api/xrefs?osis=<OSIS>&min_votes=<n>&limit=<n>&tr=<tr?>` — enhanced to also return curated ontology edges (`quotes`, `fulfills`, `parallel_to`, `alludes_to`) with `source_id` and `method` for method/source filter chips (Bridge 2).
- **UI index updated** (`tools/ui_index_def.py` → `data/ontology.sqlite`): **186 nodes** (46 screens, 140 focus controls), 187 selectors checked, 118 aliases, 378 links, 0 audit issues. Added screen `tab-commentary` and 11 controls (`side-tab-commentary`, `comm-scope-select`, `comm-source-chips`, `xref-method-chips`, `book-intro-btn`, `book-media-btn`, `verse-media-pill`, `reader-entities-bar`, `entity-summary-popover`, `verse-timeline-pill`, `journey-commentary-btn`).
## 7d. Languages, UI strings, AI Translation and language packs (BE-47, box copy, Jan 1, 2027)

New tables in data/ontology.sqlite (Bible data tables unchanged):

| Table | Object type / record | Properties (columns) | Instances |
|---|---|---|---|
| i18n_locale | Locale | code, name, native_name, dir, ui_catalog, commentary_file, ait_file | 33 curated languages |
| i18n_ui_string | UI string | key, english, kind (ui_string / ui_index_label), ui_id | English source strings plus one "ui:<id>" key per UI index entry |
| i18n_ui_translation | UI translation | lang, key, text, status (translated / machine draft / accepted), origin (shipped / user / draft) | shipped Spanish; user rows live in the private folder |
| i18n_book_name | Book display name (UI labels only) | lang, osis, name | 66 Spanish book names |
| i18n_data_label | Localized display name for an ontology object | lang, object_id, text, status | display-name layer; English fallback |
| i18n_setting | Language setting | name, value, meaning | ui_language, output_language |
| ui_label_i18n | Localized UI index name | ui_id, lang, label | filled from the catalogs so screens can be found by name in any language |

User data (private folder, not in the ontology): i18n/settings.json, i18n/overrides/<lang>.json, i18n/custom/<lang>.json, i18n/drafts/<lang>.json, i18n/labels/<lang>.json.

Per-language files in data/i18n/: commentary_<lang>.sqlite (translation, translation_fts, meta) and ait_<lang>.sqlite (ait_verse, ait_heading, ait_profile, ait_glossary, ait_run, meta). See data/i18n/README.md.

UI index: added screens translations-tool, language-packs, command-palette, ait-profile, ait-verse-detail, ait-batch and related controls.

## 8. Changelog

- 2026-12-24 11:35 AM ET: first schema dictionary for installed build 2026.12.24.0336 (revised universal rule 2): object types with properties, instances per store, relationship types, context tags, file sizes, measured performance, and the new UI index.
- 2026-12-26 06:43 PM ET: BE-41, box copy only (not installed on the PC): applied the unified UI design system; added section 7a with light and dark UI design tokens. No database schema, stored data, or UI index selectors changed.
- 2026-12-27 10:40 PM ET: BE-42, box copy only (not installed on the PC): added high-security stdio Grok MCP server (`app/bible_mcp_server.py`), Grok bridge (`app/grok_bridge.py`), `docs/grok-mcp-security.md`, Grok default model selection (preserving all local Ollama models), and the Grok MCP Security & Audit drawer (`app/static/grok-mcp.js`). Added section 7b and updated the UI index ({"nodes": 166, "screens": 44, "focus": 122, "selectors_checked": 167, "aliases": 109, "links": 331, "screenshot_links": 948, "screenshot_files_linked": 829, "screenshot_files_total": 830}).
- 2026-12-30 04:10 PM ET: BE-43, box copy only (not installed on the PC): added the optional Grok Build CLI backend with a Settings switcher (Local default | xAI Grok CLI), removed the cloud API bridge, restored local model defaults, added fallback notices, and updated section 7b and the UI index (174 nodes, 175 selectors checked, 0 issues).
- 2026-12-31 11:00 PM ET: Distant Kinship Analysis (run 1, box copy only; documentation only, no app code or DB schema modified): inventoried 45 screens and 133 controls (129 indexed + 4 reconciled from `index.html`), captured live desktop/mobile DOM geometry, traced 409 code-derived UI→Data links across 27 domain data classes (20 open + 7 schema-grounded), clustered into 6 spectral clusters using local `nomic-ai/nomic-embed-text-v1.5` (768-dim, `fastembed 0.10.1`), ranked 351 class pairs (r = −0.218, 27 actionable pairs with gap ≥ 0.25), and proposed 8 bridge features awaiting the owner's approval. Artifacts in `build-notes-be44-dka/` (`dka_results.json`, `ranked_pairs.csv`, `ui_data_links.csv`, `distant-kinship-analysis-report.md`).
- 2026-12-31 11:22 PM ET: Built all 8 approved Distant Kinship bridges on the test machine copy (`app/static/bridges.js`, hooks in `index.html`, `app.js`, `app.css`, `be26cde.js`, `viz.js`, `guide.js`, `map-drawer.js`, read-only backend helpers in `app/store.py` and `app/server.py`), added `app/tests/test_bridges.py` (9/9 passing; all 11 suites passing), verified UI Design System Spec (0 raw hex, 0 fonts < 12px, 0 off-scale spacing, 61/61 light & dark contrast), updated UI index (186 nodes, 46 screens, 140 focus controls, 0 issues), and re-scored DKA (see `build-notes-be45/dka_results.json`).


## 9. GitHub copy: private layer empty, Content Library, document ingest, user relationships

Governing rule: the Content Library and the user's relationships are the user's own input for shaping their understanding back onto the Bible's own structure. Every imported chunk and every user link must resolve to the canonical Bible structure (book, chapter, verse, or passage, as OSIS ids or ranges), either directly or through the anchors of its endpoints. A chunk or link that cannot be resolved is flagged **unanchored**. The user layer stays separate from source data and is labelled "your link".

### 9.1 Private layer in this copy

The private-layer databases ship as empty schemas (0 rows): `data-private/esv.sqlite`, `data-private/ontology-esv.sqlite`, `data-private/conversations.sqlite`, `data-private/findings.sqlite`, `data-private/esv-cache.sqlite`. Their DDL is also in `schema/`. No ESV verse text, study notes, articles, media, cached API responses, conversations, findings, or user study data are shipped. When no licensed data is loaded, the Study notes, Maps & media and Articles tabs show "No licensed data loaded. See docs/adding-licensed-translations.md". The ESV API client stays, and reads `ESV_API_KEY` from the environment only; with no key it makes no network call.

### 9.2 New object types (user library, private layer `data-private/library.sqlite`)

| Type | Layer | Instances shipped | Id pattern | Properties |
|---|---|---:|---|---|
| LibraryDocument | private (user) | 0 | `libdoc:<id>` | title, doc_type (study Bible, commentary, article, book, other), license (or "personal use"), file_name, file_sha256, page_count, chunk_count, anchor_count, status, ingest_backend, ingest_model, created, updated, error |
| LibraryChunk | private (user) | 0 | `libchunk:<id>` | doc_id, seq, page, text, kind, start_osis, end_osis, anchor_method, anchor_status (anchored / unanchored), suggestion, entities, provenance (file, page, license, backend) |
| Collection | private (user) | 0 | `collection:<id>` | name, created; documents linked through library_doc_collection |
| UserRelationType | private (user) | 0 | `urel:<id>` | name, inverse_name, description, directed, src_types, dst_types, color_token, maps_to (optional built-in relation), created_by = user, created, updated |
| UserLink | private (user) | 0 | `ulink:<id>` | rel_id (built-in or user type), src_kind, src_id, dst_kind, dst_id, note, anchor_start, anchor_end, anchor_status, created_by = user, created, updated |

Tags are stored as `library_tag` plus `library_doc_tag` links. The store follows the ontology object/edge/source pattern (tables `object`, `edge`, `source`, `object_type`).

### 9.3 Tables in `data-private/library.sqlite` (created on first run, gitignored, 0 shipped)

| Table | Rows shipped | Columns |
|---|---:|---|
| library_document | 0 | id, title, doc_type, license, file_name, file_sha256, stored_path, page_count, chunk_count, anchor_count, status, ingest_backend, ingest_model, created, updated, error |
| library_chunk | 0 | id, doc_id, seq, page, text, kind, start_osis, end_osis, anchor_method, anchor_status, suggestion, entities, provenance |
| library_chunk_fts | 0 | text, chunk_id, doc_id |
| library_collection | 0 | id, name, created |
| library_doc_collection | 0 | doc_id, collection_id |
| library_tag | 0 | id, name |
| library_doc_tag | 0 | doc_id, tag_id |
| user_relation_type | 0 | id, name, inverse_name, description, directed, src_types, dst_types, color_token, maps_to, created_by, created, updated |
| user_link | 0 | id, rel_id, src_kind, src_id, dst_kind, dst_id, note, anchor_start, anchor_end, anchor_status, created_by, created, updated |
| object, edge, source, object_type, relation, alias, external_id, meta | 0 user rows | same columns as the ontology store |

### 9.4 Anchoring and roll-up

- A chunk is anchored when its text names a reference, or when an earlier chunk on the same page named one (carried forward within the page only). Otherwise it is unanchored.
- A user link is anchored from its endpoints: verses and passages directly; chunks through their chunk anchor; documents and collections through the anchors of their chunks; entities through the verses where the ontology places them. If either endpoint has no anchor, the link is unanchored.
- Unanchored items can be anchored by picking a verse or range, or by accepting a local-AI suggestion that the user confirms.
- A user relation type may map to one built-in relation (`maps_to`). Roll-ups by chapter count user links under the mapped built-in relation, while the link itself stays labelled "your link". Built-in relation rows are never changed, and a user type cannot reuse a built-in relation name.
- Reader markers: a subtle per-verse count of anchored library chunks and user links, behind the "My material" toggle (off by default). The chapter roll-up counts how the user's material attaches to the open chapter.
- Anchor coverage: per document, chunks, anchored, unanchored, coverage percent, and the books and chapters touched.

### 9.5 UI index additions

1 screen (`content-library`) and 24 focus areas for the library, import, coverage, relationships, Reader marker toggle, markers, roll-up, entity "your links", and the licensed-data empty state. Rebuilt index: 211 nodes (47 screens, 164 focus areas), audit 0 issues.

- 2026-12-31: GitHub copy: private-layer instance counts set to 0 (not shipped); added section 9 for the Content Library, document ingest agent, user relationships and anchoring rule (0 shipped instances); UI index rebuilt with the Content Library screen and controls.
- 2027-01-01 BE-47: interface languages, translations tool, AI output language, AI Translation (AIT), commentary translation, language packs (section 7d).
