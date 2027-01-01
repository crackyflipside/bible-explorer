# Guide for coding agents

## The pseudo-ontology is the controller

The pseudo-ontology is the source of truth for every connection mode. It links books, chapters, verses, passages, people, places, events, themes, words, and the app's own screens.

- **Open ontology:** `data/ontology.sqlite`. Object types are in `object_type`; objects in `object`; links in `edge`; link types in `relation`. Other names are in `alias`, sources and licenses in `source`, and interpretation summaries in `interp_index`. There is no separate context-tag table: context is stored in fields such as `source_id`, `method`, `confidence`, `version`, `attribution`, and `props` (section 5 of `SCHEMA-DICTIONARY.md`). `BIBLE_ONTOLOGY_DB` overrides this file.
- **UI index:** in the same database: `ui_node` (screens and controls), `ui_alias`, `ui_link`, and `ui_shot`.
- **Private layer:** `BIBLE_PRIVATE_DIR`, default `data-private/` (`private_dir` in `app/config.json`). It holds licensed data (`esv.sqlite`, `ontology-esv.sqlite`), conversations, findings, and the user's library and relations (`library.sqlite`, created on first run). The repository ships five private databases as tracked, empty schemas. Once you add data to any private database, do not commit it. The library database, imported files, and study files are gitignored.
- **Definitions:** `schema/*.sql` has the private-layer DDL. `SCHEMA-DICTIONARY.md` is the human-readable list of types, properties, relations, UI entries, and counts. `SCHEMA.md` describes the data contract.

| Other database | Contents | Rebuild |
|---|---|---|
| `data/bible.sqlite` | KJV, ASV, WEB, Hebrew and Greek words, Strong's, OpenBible cross-references | `cd data-src && ./fetch.sh && cd ..`, then `python3 pipeline/import_open.py` and `python3 pipeline/sanity.py` |
| `data/ontology.sqlite` | Open ontology and UI index | `python3 ontology/build_open.py` (see `ontology/README.md`), then `python3 tools/build_ui_index.py data/ontology.sqlite` |
| `data/geo.sqlite` | Map gazetteer | `python3 ontology/geo_build.py` |
| `data/reference.sqlite` | Reference dictionaries | `python3 ontology/ref_build.py` |
| `data/commentary.sqlite` | Commentaries | `python3 tools/build_commentary.py` |
| `data/alt.sqlite` | Alternate-language texts | `python3 tools/build_alt.py` |
| `data/summaries.sqlite` | Entity summaries | `python3 ontology/ref/summ_load.py` (see its docstring) |

Skip the Tyndale dictionary and the Gill commentary module when rebuilding. See `DATA-LICENSES.md`.

**Tools**

- `python3 tools/ui_index.py --list` lists UI ids; `python3 tools/ui_index.py tab-study-notes` resolves one id or alias to its selector and the steps to open it.
- `python3 tools/build_ui_index.py data/ontology.sqlite` rebuilds the UI index from `tools/ui_index_def.py`.
- `python3 tools/audit_ui_index.py` checks the UI index. It must report no issues.
- `node tools/ui_shot.mjs <ui-id> <out.png> [url] [verse-osis]` takes a screenshot by UI id. Pass the app URL, for example `http://127.0.0.1:8796/`.

**Read-only API** (app at `http://127.0.0.1:8796`)

| Purpose | GET endpoint |
|---|---|
| One object and its links | `/api/ontology/object?id=verse:John.3.16` |
| Entities in a passage | `/api/ontology/passage?ref=John%203:16` or `?osis=John.3.16` |
| Passage text | `/api/passage?ref=John%203:16&tr=KJV` |
| Ontology table rows | `/api/ontology/rows?table=object&limit=10&offset=0` |
| Ontology metadata and sources | `/api/ontology/meta`, `/api/sources` |
| Cross-references | `/api/xrefs?osis=John.3.16&tr=KJV` |
| Interpretations | `/api/interp?id=verse:John.3.16` |
| Library | `/api/library/summary`, `/api/library/documents`, `/api/library/document?id=<id>&page=1`, `/api/library/chunk?id=<id>`, `/api/library/verse?osis=John.3.16`, `/api/library/markers?osis=John.3.16&book=John&chapter=3`, `/api/library/search?q=love`, `/api/library/coverage` |
| User relations | `/api/relations/types`, `/api/relations/links`, `/api/relations/links?kind=verse&id=John.3.16` |

**Controller rules**

1. Resolve intent through the ontology first: find the object type in `object_type`, the object in `object` or `alias`, the relation in `relation`, and the UI screen or control by name in `ui_node` or `ui_alias`.
2. Answer only from ontology data and the verse text it points to. Cite the verses and the sources.
3. Use UI index names for navigation, screenshots, and tests.
4. Add data only through the documented schema, filling in the provenance fields (`source_id`, `method`, `confidence`, `version`, and `attribution` where it applies).
5. Update `SCHEMA-DICTIONARY.md`, then rebuild and audit the UI index after any change.
6. Never invent object types or link types outside the schema.
7. Treat user-layer links as the user's own interpretation, and label them as such ("your link").

**Query the controller**

```bash
python3 - <<'PY'
import sqlite3
c = sqlite3.connect('file:data/ontology.sqlite?mode=ro', uri=True)
print(c.execute("select id, type, label, source_id from object where id = ?", ('verse:John.3.16',)).fetchall())
print(c.execute("select rel, dst, source_id from edge where src = ? limit 5", ('verse:John.3.16',)).fetchall())
print(c.execute("select id, kind, label from ui_node where id = ?", ('tab-study-notes',)).fetchall())
b = sqlite3.connect('file:data/bible.sqlite?mode=ro', uri=True)
print(b.execute("select text from verse_text where translation='KJV' and osis='John.3.16'").fetchone())
PY
```

### Connection modes

Users pick one or more modes. The ontology is the source of truth in all of them. `docs/connecting-ai.md` has a copy-paste prompt for each.

| Mode | May read | May write | Success check |
|---|---|---|---|
| 1. In-app local AI (Ollama, default) | Only the evidence the app gathered from the ontology | Nothing directly | Cited answer from that evidence |
| 2. In-app Grok CLI (optional, online) | Same flow; only the question and evidence go online, with the answering instructions | Nothing directly | Cited answer, or local fallback with a notice |
| 3. External assistant via MCP | Eight read-only tools in `app/bible_mcp_server.py`, local stdio only | Nothing | `python3 app/tests/test_mcp_stdio.py` passes |
| 4. Coding agent in the repository | Repository files and local databases | Documented changes approved by the user | `SCHEMA-DICTIONARY.md` updated, UI index audit clean, tests pass |
| 5. Plain chat AI with no access | Only what the user pastes; it must not claim to have read the data | Nothing | User reports the result of `/api/ai/models` |

<details>
<summary>Prompt for mode 1. In-app local AI (Ollama, default)</summary>

```text
Prompt for your AI assistant — mode 1. In-app local AI (Ollama, default)

Ontology locations: data/ontology.sqlite (object_type, object, edge, relation, source; UI index ui_node, ui_alias, ui_link, ui_shot), SCHEMA-DICTIONARY.md, schema/*.sql; private layer BIBLE_PRIVATE_DIR (default data-private/).
The app resolves my question through the ontology and passes only the evidence to the local model. Read only that evidence. Write nothing directly. Answer from the evidence, cite verses and sources, and label interpretations.
Work step by step and confirm before installing. Use official sources and pinned versions; never pipe remote install scripts into a shell. Keep secrets in environment variables only, never commit .env* files, and never add copyrighted text to the repository. Stop and ask if anything differs.
Success check: A question about John 3:16 returns a cited answer from the local model.
```

</details>

<details>
<summary>Prompt for mode 2. In-app Grok CLI (optional, online)</summary>

```text
Prompt for your AI assistant — mode 2. In-app Grok CLI (optional, online)

Ontology locations: data/ontology.sqlite (object_type, object, edge, relation, source; UI index ui_node, ui_alias, ui_link, ui_shot), SCHEMA-DICTIONARY.md, schema/*.sql; private layer BIBLE_PRIVATE_DIR (default data-private/).
Use the same flow as local AI. Send only my question and the evidence, with the answering instructions, to the Grok CLI. The model writes nothing directly. If the CLI fails, use the local model and show a notice.
Work step by step and confirm before installing. Use official sources and pinned versions; never pipe remote install scripts into a shell. Keep secrets in environment variables only, never commit .env* files, and never add copyrighted text to the repository. Stop and ask if anything differs.
Success check: The answer cites its verses and sources, or comes from the local model with a fallback notice.
```

</details>

<details>
<summary>Prompt for mode 3. External assistant via read-only MCP</summary>

```text
Prompt for your AI assistant — mode 3. External assistant via read-only MCP

Ontology locations: data/ontology.sqlite (object_type, object, edge, relation, source; UI index ui_node, ui_alias, ui_link, ui_shot), SCHEMA-DICTIONARY.md, schema/*.sql; private layer BIBLE_PRIVATE_DIR (default data-private/).
Launch app/bible_mcp_server.py locally over stdio. Read only through its eight tools: lookup_passage, search_verses, get_cross_references, get_word_morphology, concordance_strong, search_entities, get_passage_entities, get_corpus_summary. Write nothing and open no network listener.
Work step by step and confirm before installing. Use official sources and pinned versions; never pipe remote install scripts into a shell. Keep secrets in environment variables only, never commit .env* files, and never add copyrighted text to the repository. Stop and ask if anything differs.
Success check: lookup_passage for John 3:16 with translation KJV returns John.3.16.
```

</details>

<details>
<summary>Prompt for mode 4. Coding agent in the repository</summary>

```text
Prompt for your AI assistant — mode 4. Coding agent in the repository

Ontology locations: data/ontology.sqlite (object_type, object, edge, relation, source; UI index ui_node, ui_alias, ui_link, ui_shot), SCHEMA-DICTIONARY.md, schema/*.sql; private layer BIBLE_PRIVATE_DIR (default data-private/).
Follow AGENTS.md. You have direct file and database access. Read what the task needs, and write only documented changes I approve, with provenance. Update SCHEMA-DICTIONARY.md, rebuild the UI index with tools/build_ui_index.py, and run tools/audit_ui_index.py after changes.
Work step by step and confirm before installing. Use official sources and pinned versions; never pipe remote install scripts into a shell. Keep secrets in environment variables only, never commit .env* files, and never add copyrighted text to the repository. Stop and ask if anything differs.
Success check: The UI index audit reports no issues and the relevant tests pass with python3.
```

</details>

<details>
<summary>Prompt for mode 5. Plain chat AI with no access</summary>

```text
Prompt for your AI assistant — mode 5. Plain chat AI with no access

Point the user to these locations: Ontology locations: data/ontology.sqlite (object_type, object, edge, relation, source; UI index ui_node, ui_alias, ui_link, ui_shot), SCHEMA-DICTIONARY.md, schema/*.sql; private layer BIBLE_PRIVATE_DIR (default data-private/).
You have no access to my computer or data. Guide me through setup only, point me to the locations above, and never claim to have read the data. Read only what I paste. Write nothing.
Work step by step and confirm before installing. Use official sources and pinned versions; never pipe remote install scripts into a shell. Keep secrets in environment variables only, never commit .env* files, and never add copyrighted text to the repository. Stop and ask if anything differs.
Success check: I report what http://127.0.0.1:8796/api/ai/models shows.
```

</details>

## Project layout

- `app/`: Python server (`app/server.py`), data store, AI, and ingestion. `app/config.json`: defaults.
- `app/static/`: browser interface. `app/help/`: help pages. `app/tests/`: tests.
- `app/doc_ingest.py`, `app/library.py`, `app/library_api.py`: PDF ingest, Content Library, and user relations.
- `app/bible_mcp_server.py`: read-only local stdio MCP server.
- `pipeline/`, `ontology/`, `importers/`, `tools/`: data builds and maintenance tools.
- `schema/`: DDL for the private layer. `data/`: rebuilt open data. `data-private/`: private layer.
- `docs/`: documentation. `pc/`: Windows launcher.

## Run and test

Python 3.11 or newer. Rebuild the open data as described above, then:

``` bash
python3 app/server.py
for t in app/tests/test_*.py; do python3 "$t" || echo "FAILED: $t"; done
```

Run tests directly with `python3`; pytest is not required. Tests that need data which is not shipped should skip. Use another port such as `BIBLE_PORT=8797` for a second server, and keep it on `127.0.0.1`.

## Keeping the ontology and UI consistent

When data storage changes, update `SCHEMA-DICTIONARY.md` and the relevant DDL in `schema/`. When a screen or control is added, renamed, moved, or removed, update `tools/ui_index_def.py`. Then run:

``` bash
python3 tools/build_ui_index.py data/ontology.sqlite
mkdir -p shots
python3 tools/audit_ui_index.py
```

The audit must report no issues. Keep the existing UI design system when changing the interface.

## AI defaults

Local AI (Ollama) is the default. The Grok Build CLI is an optional online backend that the user turns on. Do not change these defaults. See `docs/connecting-ai.md`.

## Privacy and licensing

- Keep the server on `127.0.0.1`. Secrets come only from environment variables. Never put keys or tokens in chat, files, or commits. Never commit `.env` or any `.env*` file; only the placeholder `.env.example` is committed.
- Never add copyrighted text, such as the ESV, or user documents, conversations, or personal study data to the repository. Licensed data stays local and for personal use. Test with public-domain text, such as KJV.
- Before publishing or distributing, scan the whole tree and history for personal data and secrets, and commit only a scrubbed copy.
- Download dependencies only from official sources, pin versions, and never pipe remote install scripts into a shell.
- The code is GPL-3.0-or-later (`LICENSE`). Data and third-party libraries keep their own licenses (`DATA-LICENSES.md`).
- Stop and ask the user if the repository does not match this guide.
