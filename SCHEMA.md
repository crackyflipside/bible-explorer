# Bible Explorer data contract (schema 0.1.0)

Design (stable ids, closed relation vocabulary, provenance on every fact, rebuildable SQLite index, analyst layer kept separate). Changelog at the bottom.

## Principles
1. **Ids are stable strings, never row numbers.** Verses use OSIS refs in KJV versification: `John.3.16`. Books use OSIS book ids (`Gen`, `1Sam`, `Ps`, `Matt`, `Rev`).
2. **Every fact carries provenance**: `source_id` (→ `source`: name, license, URL, pinned version, sha256, attribution) and, for derived facts, `method` + `confidence`.
3. **Text is never changed.** Translations are stored as published. Display cleanups (e.g. the KJV `¶` paragraph mark) happen only in the UI.
4. **Interpretation is not data.** Machine-extracted or AI-written content is labelled as such; scholarly views are stored as attributed claims (who holds the view, where it is published), never as plain facts. Only the analyst layer (the owner's notes) accepts human writes.
5. **Copyrighted text (ESV, any future NOG/GW) is never in this database.** It lives only in a private, capped cache (below).
6. **Versification is explicit.** KJV versification is the spine; where Hebrew/Greek/WEB number differently the mapping is recorded, not silently merged.

## Ontology (onto-1.0.0, one-time full build 2026-12-08) – two files
- `data/ontology.sqlite`: **open layer** (no ESV content): Book, Chapter, Verse, Lemma, Person, Place, Event, Group, Theme, DivineName, Covenant, Prophecy, CrossReference (OpenBible), plus Grok extraction and rules over open text.
- `data-private/ontology-esv.sqlite`: **private layer** (Crossway copyright; personal use): parsed ESV tables (`esv_verse`, `esv_heading`, `esv_footnote`, `esv_xref`, `study_note`, `note_link`, `article`, `article_section`, `article_link`, `media`, `media_link`, `verse_mark`) and ontology rows derived from them: Passage (pericopes from ESV headings + study-note outline sections), StudyNote, Article, Media, ESV CrossReference, chart-based `quotes`, note `mentions`, media `depicts`, History-of-Salvation `prefigures`.
- Same tables in both: `object(id, type, label, subtype, props json, source_id, method, confidence, version)`, `edge(id, src, rel, dst, ref_start, ref_end, source_id, method, confidence, version, attribution, note, props json)`, `alias`, `external_id`, `source`; open file also has `object_type`, `relation` (the closed vocabulary), `lemma_verse(lemma_id, osis, n)` (materialised Lemma `occurs_in`, 381,998 rows) and `run` (Grok batches).
- Edges may cross files (a private note `mentions` an open `person:` id); ids are globally unique, so attach both and join on id.

## Object types and stable ids
| Type | Id pattern | Layer | Source |
|---|---|---|---|
| Book | `book:Gen` | open | books.py |
| Chapter | `chapter:Gen.1` (part_of book) | open | KJV |
| Verse | `verse:John.3.16` (KJV versification; `verse:3John.1.15` = WEB/ESV-only numbering) | open | KJV/WEB |
| Passage | `passage:<start>-<end>`; subtype `pericope` (ESV heading) or `outline-1..3` (study-note outline) | private | ESV SB |
| Person | `person:<slug of Theographic displayTitle>`, `-<personID>` added when the name is ambiguous (e.g. `person:abraham`, `person:jehu-817`) | open | Theographic |
| Place | `place:<slug>[-<placeID or OpenBible id>]` (Theographic and OpenBible merged on openBibleUri) | open | Theographic + OpenBible geo |
| Event | `event:<slug>` (Theographic titles, Grok slugs; Grok slug colliding with Theographic gets `-g`) | open | Theographic, Grok |
| Group | `group:<slug>` (tribe, nation, sect, office, community) | open | Theographic, Grok |
| Theme | `theme:<slug>` with a Strong's lemma set | open | Grok (definitions), rule (tagging) |
| Lemma | `lemma:<extended Strong's>` (`lemma:H0430G`, `lemma:G0025`) | open | STEPBible |
| DivineName | `divine:<slug>` (`divine:yhwh`, `divine:el-shaddai`, `divine:yhwh-yireh`) | open | Grok + TAHOT/TAGNT tags |
| Covenant | `covenant:<slug>` (`covenant:abrahamic`) | open | Grok |
| Prophecy | `prophecy:<slug>`, subtype explicit / applied / ot-internal / traditional | open | Grok |
| CrossReference | reified edge: `xref:ob:<n>` (OpenBible, votes in props) / `xref:esv:<verse>.<letter>:<h>` (private) | both | OpenBible / ESV |
| StudyNote | `note:<BBCCCVVV>[-<BBCCCVVV>]`, `note:hs<BBCCCVVV>` (History of Salvation) | private | ESV SB |
| Media | `media:<ePub object id>` (map, chart, diagram, illustration; image file in props) | private | ESV SB |
| Article | `article:<slug>`, `article:intro-<book>`; sections `article:<slug>#sNN` | private | ESV SB |
| Source | `src:<slug>` | both | sources |

## Relations (closed vocabulary = `relation` table; ontology/vocab.py)
part_of, parent_of (props.role father/mother), spouse_of, sibling_of, member_of, born_at, died_at, participant_in, occurred_at, follows, occurs_in, described_in, located_at, same_as (props.reversible), cross_references, quotes, alludes_to, fulfills, promises, prefigures, parallel_to, about, cites, mentions, depicts, has_theme, uses_divine_name, party_to, sign_of, rules_over, succeeded_by, prophet_to, disciple_of, author_of, name_of, derived_from_note. Symmetric relations (spouse_of, sibling_of, parallel_to) are stored once with src < dst where possible. Verse→chapter membership is implicit in the id.

## Provenance model (every object and edge)
`source_id` (→ source: license, url, pinned version, sha256, attribution), `method` = `open-data import` | `rule` | `grok extraction`, `confidence` (0–1), `version` (= onto-1.0.0), `ref_start/ref_end` (the verse range the fact rests on), `attribution` (who holds a view, e.g. "ESV Study Bible (Crossway)", "Christian interpretive tradition (interpretation)"), `note` (rule used / evidence). Prophecy subtypes keep interpretation separate from text: `explicit` = the text itself says "fulfilled", `applied` = a NT writer applies it, `ot-internal`, `traditional` = interpretation only (confidence 0.5). `prefigures` and `author_of` always carry an attribution. Grok batches: ontology/runs/<batch>/{prompt.md, output.txt, rejected.jsonl}.

## Entity resolution and merge rules
1. Theographic ids are the spine for people/places/events; OpenBible places merge into Theographic places through `openBibleUri` (one object, both external ids); unmatched OpenBible places become their own objects.
2. Name → id resolution (Grok items, note mentions): exact label/alias match (KJV and modern spellings, "Mount/Valley of" variants), then the candidate with the most `occurs_in` mentions inside the item's verse window; ties are rejected, never guessed.
3. Duplicates are never deleted: `same_as` edges (Theographic canonicalPlace; Grok event vs Theographic event when ≥50% of verses overlap, method rule) are reversible and resolved at query time.

## Tables in data/bible.sqlite (0.1.0, frozen names; add columns, never rename)
`meta(k,v)`, `source`, `book`, `translation`, `verse`, `verse_text`, `verse_fts` (FTS5, porter), `word`, `lemma`, `xref`. Built by `pipeline/import_open.py` (≈9 s); checked by `pipeline/sanity.py` (writes data/sanity.json).

## ESV storage (copyright Crossway; https://api.esv.org/ conditions, checked 2026-12-08)
- Never in `data/`, `data-src/`, templates, skills, repos, exports, screenshots sent outside, or AI context packs.
- Private cache file `data-private/esv-cache.sqlite`, table `esv_verse(osis, book, text, fetched_at, last_used)`.
- Caps enforced in `app/esv.py`: ≤500 verses total and ≤ half of any one book; least-recently-used eviction; per page and per request ≤ min(500, half the book); client-side rate limit 60/min, 1,000/hour, 5,000/day.
- Display: unchanged text, "(ESV)" after each quotation, the full ESV notice on the page, link to www.esv.org. Key only from env `ESV_API_KEY`.

## Known data caveats (sanity run 2026-12-08)
- KJV 31,102 verses (23,145 OT / 7,957 NT), 66 books, 1,189 chapters: all as expected.
- ASV 31,086 (16 verses empty in the source file), WEB 31,098 (66 books; 3 WEB verses fall outside KJV numbering: Rom.14.24-26).
- 8 KJV verses have no Greek words because TAGNT numbers them differently (John.7.53, Rom.16.25-27, 2Cor.13.13-14, Phil.1.16-17) → versification map needed (phase 2, STEPBible TVTMS).
- 31 extended Strong numbers in the text have no TBESH/TBESG entry; 1 OpenBible "from" ref is outside KJV versification.

## Changelog
- 2026-12-08: interp-1.0.0 (version suffix `+interp-1.0.0`): accuracy reviewer's "contested readings" merged into data/ontology.sqlite (`ontology/fixes/apply_interp.py`, idempotent; log `ontology/fixes/changelog-interp.jsonl`; sources `src:accuracy-review`). 477 tags on verses, objects and edges: `props.interpretive_status` (contested | ambiguous | multiple_traditional_readings | textual_variant | canon_dispute | historicity_debated) and `props.interpretations` {dimensions, summary, readings[{tradition, position, key_refs, ref_checks, sources[{citation, source_verified true|false|"unchecked", verified_how, url}]}], key_texts, confidence, related_ids, provenance, source_id, display_rule}; host row method/confidence/source unchanged. New table `interp_index(id, kind, type, label, status, n_readings, textual_variant, source_id, provenance, inherited_from)`; fulfills edges inherit their prophecy's tag (`inherited_from`); disputed geo places get an 'ambiguous' tag. Corrections (category db-error): the 57 Jesus/Holy Spirit Old Testament occurs_in edges are re-typed `props.mention_kind='interpretive'` at confidence 0.5 (orig_confidence kept); Ps 109:6 Satan edge 0.3; author_of edges carry `props.authorship` status; person:danel-ezekiel split from Daniel with a disputed same_as; Lucifer is an epithet with a disputed same_as to Satan; 6 duplicate-event same_as edges; -4003 dates marked `chronology='Ussher tradition'`. geo.sqlite: `place.interpretive_status` column, table `place_merge`, duplicate Golgotha places folded into place:golgotha. No ESV text is stored in any of it.
- 2026-12-08: geo-1.0.0: new open db `data/geo.sqlite` (map gazetteer) built by `ontology/geo_build.py`; ontology.sqlite unchanged. See "Map gazetteer" below.
- 2026-12-08: fix-1.0.0 (accuracy review audit): method `correction` added (orig_method kept in props); `mentions` domain now includes Event; new groups tribe-of-ephraim, tribe-of-manasseh, kingdom-of-israel, kingdom-of-judah; person:james-the-less; same_as candidates carry props.status='disputed' + attribution; author_of carries props.status accepted/traditional/disputed + attribution; HoS links that are not typology are cross_references with props.hos_kind contrast/link; uses_divine_name props.sense God/ambiguous; member_of props.evidence member-named/anchor-only/unreferenced. Log: ontology/fixes/changelog.jsonl.
- 2026-12-08: onto-1.0.0 one-time full build: ontology.sqlite (open) + data-private/ontology-esv.sqlite (ESV-derived); object types, closed relation vocabulary, provenance model and merge rules above. Rebuild: ontology/README.md.
- 2026-12-08: 0.1.0 created (verses, texts, words, lemmas, cross references; ESV private cache; divine-name view).

## ESV Study Bible private db (data-private/esv.sqlite) — schema esvsb-1.2
Defined in `importers/esvsb_epub.py` (module docstring + `SCHEMA` constant; that file is the source of truth). Built from the owner's own DRM-free ePub, read in place; private, never committed or shared. The same script runs on the test machine and on the PC.
Tables: `meta`, `esv_verse(osis, book, chapter, verse, text, source)`, `esv_title(osis, text)` (psalm superscriptions), `esv_note(id, start_osis, end_osis, kind, anchor, file, text)` (kind: study-note / outline-N),
`esv_media(id, file, rel_path, kind, title, caption, era, alt, credit, book, start_osis, end_osis, source_xhtml, bytes, width, height, context_json)` (kind: map/chart/timeline/illustration/photo/image),
`esv_media_place(media_id, place_id, name)` → `place.id` in bible.sqlite (OpenBible geocoding), FTS: `esv_fts`, `esv_note_fts`, `esv_media_fts`. Every row: source = "ESV Study Bible (Crossway 2016)".
Images themselves live in data-private/esvsb-media/ (PC only). The app attaches this db read-only as `esv` when present; study notes are shown and given to the AI as Crossway's interpretation.
## Optional ontology db (data/ontology.sqlite)
Built separately (ontology/ worker). If the file exists the app attaches it read-only as `onto`; /api/ontology/meta lists its tables and counts, /api/ontology/rows?table= pages rows. Override path with BIBLE_ONTOLOGY_DB.
Changelog: 0.2.0 (2026-12-08) place + place_verse tables (OpenBible geocoding); esvsb-1.2 private db; optional ontology attach.

## Merged private db (data-private/esv.sqlite) — schema esvsb-2.0 (2026-12-08)
`pipeline/merge_esv.py` merges the importer db (esvsb-1.2: esv_verse, study_note, media, esv_media) with data-private/ontology-esv.sqlite (ESV-derived ontology: esv_note, article, article_section, esv_heading, esv_footnote, object/edge/... private layer) into ONE file. Inputs are read-only; output chmod 600. Adds `esv_verse.ord`, `para_start`; ontology meta keys prefixed `onto.`; FTS5 tables `study_note_fts`, `article_fts`, `heading_fts`. Counts: 31,086 verses, 17,764 study notes, 16,133 parsed notes, 98 articles / 709 sections, 2,564 headings, 3,848 footnotes, 538 media. The app attaches it as `esv` and, when ontology-esv.sqlite is absent, also as `oesv`. On the PC the old ontology-esv.sqlite is retired by the update (backed up first). Re-run the merge whenever either input changes.

## Embedding indexes (app/embed.py; built by tools/build_embeddings.py)
Per corpus `<name>.meta.json` (name, model, model_digest, dim 768, count, prefixes, layer, text_sha256, built_at), `.ids` (one id per line), `.i8` (int8 vector, per-vector `.scale` float32), `.bits` (sign bits for the Hamming prefilter). Query: Hamming top ~400 → exact int8 cosine → fused with keyword lists by reciprocal rank (k=60). Open corpora in data/embed/: `verses` (WEB text "Book c:v: text", ids = OSIS refs), `cards` (ontology objects: label, aliases, type, key relations, sample refs). Private corpora in data-private/embed/ (ESV-derived, never shared): `notes` (study_note ids), `articles` (article section chunks ≤1,400 chars, ids `section~n`). Model nomic-embed-text:v1.5 with prefixes `search_document: ` / `search_query: `; the PC must have the same model (digest 0a109f422b47) or the app turns semantic search off.

## Map gazetteer (data/geo.sqlite) — schema geo-1.0.0 (2026-12-08)
Open data only (OpenBible.info geocoding, Theographic, Pleiades, Natural Earth); rebuild `python3 ontology/geo_build.py` (~25 s, atomic replace). Place ids are the ontology's `place:*` ids. Every row carries `source_id` + `method` (+ `version`).
- `meta(k,v)`: version, tier_rules, coverage (json), ontology_version, note.
- `source`: id, name, license, url, about, version, file, sha256, attribution (src:openbible-geo, src:theographic, src:pleiades, src:natural-earth, src:geo-curated, src:geo-rules, src:grok-match).
- `place`: id, label, kind (point/region/water/line), feature_type, lat, lon (best site), tier (certain/probable/possible/unknown), score (OpenBible time_total of the best site), precision_m, modern_name, disputed (0/1), n_candidates, ob_id, pleiades_id, pleiades_km, theographic_km, mentions, note, coord_source_id, coord_method, tier_source_id, tier_method, modern_source_id, confidence, version.
- `candidate`: every proposed site per place (best and alternates) with lat/lon, score, votes, attribution (scholar/tradition, curated or OpenBible vote summary), km_from_best, source_id, method. Disputed sites are never collapsed.
- `geometry`: place_id, role (area / area_outer / area_core / line), simplified GeoJSON; for OpenBible buffer-style files only the circle around the best site is kept.
- `place_verse(place_id, osis, book, chapter, verse, ord)` (ord = canonical order), `place_link(place_id, other_id, kind)` (people/events from the ontology), `journey` (Abraham, Exodus, Paul 1–3, voyage to Rome: ordered stops [place, verse], labelled reconstructions), `basemap(layer, geojson)` (Natural Earth, clipped lon −12..62, lat 5..50), `grok_match` (gazetteer matches with accepted/rejected + reason).
- Tier rules: certain = best OpenBible score ≥500 and no rival >20% of it; probable = ≥250 and no rival >60%; possible = other located sites, single-source Theographic points, grok matches; unknown = no coordinates, or an unlocated reading ("not a place", "unknown location") outscores every located site (located sites kept as alternates). Theographic-only points become probable when Pleiades agrees within 5 km. Disputed = a rival ≥ max(80, 25% of the best) more than 3 km away, or ≥2 candidates with curated attributions.
- Private, not in this db: tile cache (`data-private/tile-cache.sqlite`), ESV Study Bible map links (read live from the private db).

## Reference db (data/reference.sqlite) — schema ref-1.0.0 (2026-12-08)
Open data only (public-domain dictionaries + Wikipedia/Wikidata titles, never article text). Rebuild `python3 ontology/ref_build.py` (atomic replace).
- `meta(k,v)`: version, built, coverage json, note.
- `source`: id, name, kind (dictionary/encyclopedia/names/topical/link), author, year, license, url, about, version, file, sha256, attribution, label (the dated-interpretation caveat), n_entries, n_refs, n_linked_entities.
- `entry`: id, source_id, key, title, html (zlib-compressed sanitized html), n_refs, guess (person/place cue for Hitchcock-style entries); `entry_fts` (contentless FTS5, porter) over title + text.
- `entry_ref(entry_id, osis, book, chapter, verse)`: verse references cited by an entry.
- `entity(id, type, label, mentions)`: copy of the ontology ids used by links.
- `entry_link(entry_id, object_id, method, confidence, evidence)`: methods name_match (11,112) and grok_match (14 hand-checked curated links); confidence carries the match quality (alias matches 0.6, dominant namesake 0.55); reject lists in ontology/ref_build.py.
- `wiki_link(object_id pk, title, qid, url, kind, method, confidence, source_id, evidence, checked)`: methods source_openbible_wikipedia (148), source_openbible_wikidata (740), grok_match (602, incl. the hand-checked curated list); every title validated as an existing non-list, non-disambiguation page.
- Private, not in this db: `data-private/wiki-cache.sqlite` (article html cache, LRU 80 MB).
- 2026-12-13 (BE-30): contested readings re-imported from tags.v2.jsonl by `ontology/fixes/apply_interp.py` (v2 is the default; `--v1` uses the old copy). Added inside `props.interpretations`: per source `check_status`, `flag` ('red' | 'yellow'), `flag_reason`, `flag_evidence`, `check_note`, `evidence_url`, `original_locator`; per tag `has_red_flag`, `has_yellow_flag`, `n_red`, `n_yellow`, `tags_version` 'v2', `source_check`. Report: `ontology/fixes/interp-ref-report-v2.json`. `/api/interp` adds `has_red_flag`, `n_red`, `n_yellow`; `/api/interp/passage` adds `has_red_flag` per verse.

## BE-36 classified findings and fix tickets (data-private/findings.sqlite)

Separate writable store in the private data area. The source databases are not changed to hold these records. Written by the background consistency checker (`app/consistency.py`, `app/findings.py`). View: click the "Checks:" item in the status bar, or `GET /api/consistency/findings?group=error_class|severity|object_type|source|status`.

| Table | Columns |
|---|---|
| finding | id (= check id, or `RT:<panel>`), check_id, error_class, cause, severity (error/warn/info), object_type, source, count, examples (JSON ids/refs), first_seen, last_seen, status (open/expected/fixed), note |
| ticket | id (BE36-Tnn), finding_id -> finding.id, title, class, severity, affected, proposed_fix, status (open/in progress/fixed/verified/won't fix), verification, priority, created, updated |
| finding_event | n, at, finding_id, event, detail |

Indexes: finding(error_class), finding(severity), finding(object_type), finding(source), finding(status); ticket(status), ticket(finding_id), ticket(class); finding_event(finding_id).

Retrieval indexes added (BE-36): `edge_src` on edge(src) and `edge_dst` on edge(dst) in data/ontology.sqlite and data-private/ontology-esv.sqlite. Link lookup by object: about 36-41 ms -> about 0.01-0.04 ms.

Schema dictionary (revised universal rule 2, 2026-12-24): see `SCHEMA-DICTIONARY.md` for object types with properties, instances per store, relationship types, context tags, file sizes, performance figures and the UI index.
