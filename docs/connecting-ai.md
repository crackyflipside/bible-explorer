# Connecting AI to Bible Explorer

Bible Explorer uses local AI through Ollama by default. You can pick one or more connection modes below. Each mode and each setup section includes a prompt you can copy into your AI assistant.

Run commands from the repository root. The app reads environment variables from the process that starts it; it does not load a `.env` file. Restart the app after changing them.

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

While the app is running, the same object can be read with:

``` bash
curl "http://127.0.0.1:8796/api/ontology/object?id=verse:John.3.16"
```

## Choose a connection mode

Pick one or more of these modes. The ontology is the source of truth in every mode.

| Mode | How it reaches the ontology | May read | May write |
|---|---|---|---|
| 1. In-app local AI (Ollama, default) | The app resolves the question and gives the local model only the evidence | The evidence for that question | Nothing directly |
| 2. In-app Grok CLI (optional, online) | Same flow, through the CLI | The question and the evidence for that question | Nothing directly |
| 3. External assistant via MCP | `app/bible_mcp_server.py`, local stdio | Eight read-only tools | Nothing |
| 4. Coding agent in the repository | Direct file and database access | Repository files and local databases | Documented changes, with your approval |
| 5. Plain chat AI | No connection | Only what you paste | Nothing |

Conversation history, if the app saves it, is written by the app itself in the private layer, not by the model.

### Mode 1: In-app local AI (Ollama, default)

The app resolves the question through the ontology and passes only the evidence to the model. The model answers from that evidence and cites its sources.

```text
Prompt for your AI assistant

Goal: Set up and use Bible Explorer's in-app local AI.

In-app prompt: tell the model that it reads only the evidence the app gives it. The app resolves the question through the ontology first: data/ontology.sqlite (object_type, object, edge, relation, source, and UI index ui_node, ui_alias, ui_link, ui_shot), described by SCHEMA-DICTIONARY.md and schema/*.sql. The private layer is BIBLE_PRIVATE_DIR (default data-private/). The model writes nothing.

Bible Explorer listens on 127.0.0.1:8796 by default. Keep Local selected in Settings. Ask a question with app/config.json defaults: qwen3.5:9b for Ask and Entity, qwen3.5:4b for Help, through Ollama at BIBLE_OLLAMA_HOST (default http://127.0.0.1:11435). The model must answer only from the supplied evidence, cite verses and sources, and label interpretations.

Work step by step and wait for me to confirm each step before installing anything or changing settings.
Download software only from its official site, use a specific pinned version, and never pipe a remote install script into a shell.
Never ask me to paste an API key or login token into chat, a file, or the repository. Secrets go only in environment variables. Never commit .env or any .env* file.
Never add copyrighted text (for example the ESV) to the repository. Licensed data stays on my computer for personal use only.
Stop and ask me if anything does not match docs/connecting-ai.md or AGENTS.md.

Success check: /api/ai/backend shows the local backend, and a question about John 3:16 returns an answer that cites John 3:16 (KJV).
```

### Mode 2: In-app Grok CLI (optional, online)

The flow is the same. Only the question and the evidence are sent online, along with the app's answering instructions. If the CLI fails, the local model answers.

```text
Prompt for your AI assistant

Goal: Use Bible Explorer's optional in-app Grok CLI.

The app must first resolve my question through the ontology: data/ontology.sqlite (object_type, object, edge, relation, source, and UI index ui_node, ui_alias, ui_link, ui_shot), described by SCHEMA-DICTIONARY.md and schema/*.sql. The private layer is BIBLE_PRIVATE_DIR (default data-private/). Only the question and the evidence, plus the answering instructions, may go online. The model writes nothing.

Bible Explorer listens on 127.0.0.1:8796. The CLI path defaults to "grok"; I sign in myself with "grok login --device-auth" and choose xAI Grok in Settings. Warn me if licensed or personal text is included in the evidence. If the CLI fails or exceeds 120 seconds, the local model must answer.

Work step by step and wait for me to confirm each step before installing anything or changing settings.
Download software only from its official site, use a specific pinned version, and never pipe a remote install script into a shell.
Never ask me to paste an API key or login token into chat, a file, or the repository. Secrets go only in environment variables. Never commit .env or any .env* file.
Never add copyrighted text (for example the ESV) to the repository. Licensed data stays on my computer for personal use only.
Stop and ask me if anything does not match docs/connecting-ai.md or AGENTS.md.

Success check: An online question about John 3:16 returns a cited answer labeled as Grok Build CLI; when the CLI is unavailable, the local model answers and shows a notice.
```

### Mode 3: External assistant through the local read-only stdio MCP tool server

`app/bible_mcp_server.py` is read-only and local. It talks only over stdin and stdout, opens SQLite with `mode=ro` and `PRAGMA query_only`, and never opens a network listener. The Bible Explorer web server does not need to be running.

Register it in a generic MCP-capable client. Replace the placeholder paths; many clients use a configuration like this:

``` json
{
  "mcpServers": {
    "bible-explorer": {
      "command": "python3",
      "args": ["<absolute path to bible-explorer>/app/bible_mcp_server.py"]
    }
  }
}
```

On Windows, use `python` if that is how Python is installed. In JSON, escape backslashes or use forward slashes in paths. If the client should use different data, add an `env` object with `BIBLE_CONFIG`, `BIBLE_DATA_DB`, `BIBLE_PRIVATE_DIR`, `BIBLE_ESV_DB`, or `BIBLE_ONTOLOGY_DB`. The former entry point `app/grok_mcp_server.py` still works as a compatibility wrapper.

Allowlisted read-only tools:

| Tool | Returns |
|---|---|
| `lookup_passage` | Up to 30 verses for a reference |
| `search_verses` | Keyword search, up to 20 verses |
| `get_cross_references` | OpenBible.info cross-references |
| `get_word_morphology` | Hebrew or Greek words, lemmas, Strong's numbers, morphology |
| `concordance_strong` | Verses using a Strong's number |
| `search_entities` | People, places, events, themes, covenants, groups |
| `get_passage_entities` | Entities mentioned in a passage |
| `get_corpus_summary` | Available translations and counts |

The MCP server does not expose the UI index, the Content Library, or user links. If you load licensed text locally, these tools can return it to the external assistant. If that assistant runs online, the text it receives leaves your computer.

Test it with `python3 app/tests/test_mcp_stdio.py`.

```text
Prompt for your AI assistant

Goal: Connect an external assistant to Bible Explorer through its local read-only MCP server.

Use the ontology as the source of truth. Its locations are data/ontology.sqlite (object_type, object, edge, relation, source, and UI index ui_node, ui_alias, ui_link, ui_shot), SCHEMA-DICTIONARY.md, schema/*.sql, and the private layer BIBLE_PRIVATE_DIR (default data-private/). Start by calling get_corpus_summary. You may read only through the MCP tools listed below. Do not write anything.

Register app/bible_mcp_server.py with my MCP client as a stdio server: command python3, argument the absolute path to that file. Ask me before changing the client configuration. It must stay local and must never open a network listener. Allowed tools: lookup_passage, search_verses, get_cross_references, get_word_morphology, concordance_strong, search_entities, get_passage_entities, get_corpus_summary. Use translation KJV for examples. Cite verses and sources. If you need the UI index or Content Library, tell me to use the app, because MCP does not expose them.

Work step by step and wait for me to confirm each step before installing anything or changing settings.
Download software only from its official site, use a specific pinned version, and never pipe a remote install script into a shell.
Never ask me to paste an API key or login token into chat, a file, or the repository. Secrets go only in environment variables. Never commit .env or any .env* file.
Never add copyrighted text (for example the ESV) to the repository. Licensed data stays on my computer for personal use only.
Stop and ask me if anything does not match docs/connecting-ai.md or AGENTS.md.

Success check: The client lists exactly those eight tools, and lookup_passage with ref "John 3:16" and translation "KJV" returns John.3.16.
```

### Mode 4: Coding agent in the repository

A coding agent has direct file and database access and must follow `AGENTS.md`. It keeps the schema dictionary and UI index updated and audited after changes.

```text
Prompt for your AI assistant

Goal: Make a change to Bible Explorer as a coding agent, following AGENTS.md.

Read first: AGENTS.md, SCHEMA-DICTIONARY.md, SCHEMA.md, schema/*.sql, and data/ontology.sqlite (open it read-only): object_type, object, edge, relation, source, and UI index ui_node, ui_alias, ui_link, ui_shot. The private layer is BIBLE_PRIVATE_DIR (default data-private/). You have direct access to files and databases. Write only the changes I approve, add data only through the documented schema with provenance fields, and do not commit private data.

Use UI index names through tools/ui_index.py for navigation, screenshots, and tests. Never invent object types or link types. Label user links as my interpretation. After changes, update SCHEMA-DICTIONARY.md, edit tools/ui_index_def.py if the UI changed, run python3 tools/build_ui_index.py data/ontology.sqlite, create a shots directory if missing, and run python3 tools/audit_ui_index.py. Run tests directly with python3.

Work step by step and wait for me to confirm each step before installing anything or changing settings.
Download software only from its official site, use a specific pinned version, and never pipe a remote install script into a shell.
Never ask me to paste an API key or login token into chat, a file, or the repository. Secrets go only in environment variables. Never commit .env or any .env* file.
Never add copyrighted text (for example the ESV) to the repository. Licensed data stays on my computer for personal use only.
Stop and ask me if anything does not match docs/connecting-ai.md or AGENTS.md.

Success check: The UI index audit reports no issues, the relevant tests pass, and git status shows no private data or .env files staged.
```

### Mode 5: Plain chat AI with no access

This mode only guides you through setup. The chat AI cannot read your data.

```text
Prompt for your AI assistant

Goal: Guide me through Bible Explorer in a plain chat without access to my computer.

You cannot read my files or databases. Never claim to have read them. Tell me to start by checking SCHEMA-DICTIONARY.md, which describes data/ontology.sqlite (object_type, object, edge, relation, source, and UI index ui_node, ui_alias, ui_link, ui_shot) and schema/*.sql. The private layer is BIBLE_PRIVATE_DIR (default data-private/). You cannot write anything; point me to those locations and use only what I report or paste here.

The app starts with python3 app/server.py and listens on 127.0.0.1:8796. Local Ollama is the default. Ask, Help, and Entity use the defaults in docs/connecting-ai.md unless changed: qwen3.5:9b for Ask and Entity, qwen3.5:4b for Help. Guide me one step at a time. Tell me where to find verse text, such as KJV John 3:16, rather than claiming to quote my copy.

Work step by step and wait for me to confirm each step before installing anything or changing settings.
Download software only from its official site, use a specific pinned version, and never pipe a remote install script into a shell.
Never ask me to paste an API key or login token into chat, a file, or the repository. Secrets go only in environment variables. Never commit .env or any .env* file.
Never add copyrighted text (for example the ESV) to the repository. Licensed data stays on my computer for personal use only.
Stop and ask me if anything does not match docs/connecting-ai.md or AGENTS.md.

Success check: I report that http://127.0.0.1:8796/api/ai/models shows reachable=true and lists my installed chat models.
```

## 1. Local Ollama (default)

Choose a specific Ollama release and download it from the official site, https://ollama.com/download, or from https://github.com/ollama/ollama/releases. Verify the file against the publisher's checksum when one is provided. Do not pipe an install script into a shell. Start Ollama and pull the models yourself; Bible Explorer never downloads models.

``` bash
ollama pull qwen3.5:9b
ollama pull qwen3.5:4b
ollama pull nomic-embed-text:v1.5
```

| Surface | Default model | Setting in `app/config.json` |
|---|---|---|
| Ask | `qwen3.5:9b` | `ai.answer_model` |
| Entity ("Ask local AI" on a person, place, or group) | `qwen3.5:9b` | `ai.answer_model` |
| Help | `qwen3.5:4b` | `ai.planner_model`, then `ai.help_model` |
| Planning and rewriting follow-up questions | `qwen3.5:4b` | `ai.planner_model`, then `ai.help_model` |
| Semantic search | `nomic-embed-text:v1.5` | `ai.embed_model` (optional) |

| Environment variable | Default | Meaning |
|---|---|---|
| `BIBLE_OLLAMA_HOST` | `ai.ollama_url`, `http://127.0.0.1:11435` | Ollama address. Must be `127.0.0.1`, `localhost`, or `::1` unless `ai.allow_remote` is true. The app does not read Ollama's own `OLLAMA_HOST`. |
| `BIBLE_OLLAMA_FALLBACK_HOST` | none, except that a loopback primary on port 11436 falls back to `http://127.0.0.1:11434` | Used when the primary address does not answer `/api/version`. Overrides `ai.ollama_fallback_url`. |
| `BIBLE_AI_MODEL` | unset | Overrides the answer model, and the small model too unless `BIBLE_PLANNER_MODEL` is set. |
| `BIBLE_PLANNER_MODEL` | unset | Overrides the model for Help, planning, and rewriting follow-ups. |
| `BIBLE_CONFIG` | `app/config.json` | Use another configuration file. |

A standard Ollama install uses port 11434. Point the app at it:

``` bash
export BIBLE_OLLAMA_HOST=http://127.0.0.1:11434
python3 app/server.py
```

Windows PowerShell:

``` powershell
$env:BIBLE_OLLAMA_HOST = "http://127.0.0.1:11434"
python app/server.py
```

The Windows launcher `pc/BibleExplorer.ps1` sets the host to a bridge at `http://127.0.0.1:11436` and the fallback to `http://127.0.0.1:11434`. If nothing is running on 11436, the app uses the fallback. `./ctl.sh start` defaults to port 11435 and the small `qwen3.5:2b` model unless those variables are set.

**Model dropdowns.** Ask, Help, and the entity panel each list installed chat models, excluding embedding models, and each remembers its choice. If a chosen model is no longer installed, that panel uses its default and tells you. Planning continues to use the small model.

**Context size.** The context window is `ai.num_ctx` (16,384 tokens), or the model's own smaller limit. The app reserves room for the answer, instructions, conversation history, and a safety margin of about 18% (at least 800 tokens). Evidence is capped at `ai.evidence_tokens` (7,000) and shrinks for smaller models. Deep mode reserves additional room for thinking (`ai.deep_extra_tokens`, 2,500). Before sending, the lowest-ranked snippets are dropped if the prompt is still too long. Help has its own budget of 2,500 tokens (`ai.help.context_tokens`).

```text
Prompt for your AI assistant

Goal: Connect Bible Explorer to local Ollama.

Read first and use as the source of truth: SCHEMA-DICTIONARY.md and SCHEMA.md; data/ontology.sqlite (object_type, object, edge, relation, source, and the UI index ui_node, ui_alias, ui_link, ui_shot); schema/*.sql; and the private-layer location, BIBLE_PRIVATE_DIR (default data-private/). If you have no access to my computer, tell me to read those locations and do not claim to have read them. Open databases read-only and do not write Bible data.

The app listens on 127.0.0.1:8796 (python3 app/server.py). Help me install a pinned Ollama release downloaded from https://ollama.com/download. Then have me run ollama pull qwen3.5:9b (Ask and Entity), ollama pull qwen3.5:4b (Help and planning), and optionally ollama pull nomic-embed-text:v1.5. The app never pulls models. It defaults to http://127.0.0.1:11435; for a standard Ollama install, set BIBLE_OLLAMA_HOST=http://127.0.0.1:11434 in the terminal that starts the app. Keep local AI as the default.

Work step by step and wait for me to confirm each step before installing anything or changing settings.
Download software only from its official site, use a specific pinned version, and never pipe a remote install script into a shell.
Never ask me to paste an API key or login token into chat, a file, or the repository. Secrets go only in environment variables. Never commit .env or any .env* file.
Never add copyrighted text (for example the ESV) to the repository. Licensed data stays on my computer for personal use only.
Stop and ask me if anything does not match docs/connecting-ai.md or AGENTS.md.

Success check: /api/ai/models returns reachable=true and lists qwen3.5:9b and qwen3.5:4b, and the AI chip in the title bar shows the local AI online.
```

## 2. Optional bridged local model

You can run another local model, for example with llama.cpp, behind an Ollama-compatible bridge. The bridge must provide:

- `GET /api/version`, a JSON object with a `version` field.
- `GET /api/tags`, with a `models` list. Each model needs a `name`; the app also reads `details.context_length` and `capabilities` when present to adapt context size and filter out embedding models.
- `POST /api/chat`, returning streamed newline-delimited JSON with `message.content`. PDF classification sends `stream: false` and reads one JSON response.
- `GET /api/ps`, optional, for the view of loaded models.
- `POST /api/embed`, only if no fallback is configured and you use semantic search.

Bind the bridge to `127.0.0.1`, set `BIBLE_OLLAMA_HOST` to it, and optionally set `BIBLE_OLLAMA_FALLBACK_HOST` to normal Ollama. When a fallback is configured, embeddings go to the fallback. A bridge that forwards prompts outside your computer breaks the local-only default.

``` bash
export BIBLE_OLLAMA_HOST=http://127.0.0.1:11436
export BIBLE_OLLAMA_FALLBACK_HOST=http://127.0.0.1:11434
python3 app/server.py
```

```text
Prompt for your AI assistant

Goal: Use a local model through an Ollama-compatible bridge.

Read first and use as the source of truth: SCHEMA-DICTIONARY.md and SCHEMA.md; data/ontology.sqlite (object_type, object, edge, relation, source, and the UI index ui_node, ui_alias, ui_link, ui_shot); schema/*.sql; and the private-layer location, BIBLE_PRIVATE_DIR (default data-private/). If you have no access to my computer, tell me to read those locations and do not claim to have read them. Open databases read-only and do not write Bible data.

Bible Explorer listens on 127.0.0.1:8796. Set up an Ollama-compatible bridge on 127.0.0.1, for example for a local llama.cpp model. It needs GET /api/version, GET /api/tags (model names and details.context_length), and POST /api/chat (streamed NDJSON). Set BIBLE_OLLAMA_HOST to the bridge and BIBLE_OLLAMA_FALLBACK_HOST=http://127.0.0.1:11434 for direct Ollama. The app caps context at ai.num_ctx, default 16384. Do not expose the bridge to the network.

Work step by step and wait for me to confirm each step before installing anything or changing settings.
Download software only from its official site, use a specific pinned version, and never pipe a remote install script into a shell.
Never ask me to paste an API key or login token into chat, a file, or the repository. Secrets go only in environment variables. Never commit .env or any .env* file.
Never add copyrighted text (for example the ESV) to the repository. Licensed data stays on my computer for personal use only.
Stop and ask me if anything does not match docs/connecting-ai.md or AGENTS.md.

Success check: /api/ai/models lists the bridged model, and with the bridge stopped /api/ai/status shows bridge_fallback=true.
```

## 3. Optional online backend: Grok Build CLI

1. Install a specific version of the Grok Build CLI from xAI's official distribution. Sign in yourself in your own terminal:

       grok login --device-auth

2. Open **Settings** in the title bar or the **AI backend** chip. Choose **xAI Grok (online, optional) — Grok Build CLI**. Leave the CLI path as `grok` to use the program on PATH, or enter an absolute path. Press **Save**. The non-secret choice is stored in `<private_dir>/ai-backend.json`.
3. Press **Test Grok CLI**. It sends one small test request.

Only the question and the evidence context for that question, together with the app's answering instructions, are sent to the CLI. No secrets are sent. If the evidence includes licensed text, that text leaves your computer; use local AI to keep it local.

If the CLI is missing, signed out, returns an error, or takes longer than 120 seconds (`BIBLE_GROK_CLI_TIMEOUT`), the local model answers and shows a notice. The CLI runs once per user request or test and never in the background. Bible Explorer stores no API key. Return to **Local** in the same settings at any time.

```text
Prompt for your AI assistant

Goal: Set up the optional Grok Build CLI backend.

Read first and use as the source of truth: SCHEMA-DICTIONARY.md and SCHEMA.md; data/ontology.sqlite (object_type, object, edge, relation, source, and the UI index ui_node, ui_alias, ui_link, ui_shot); schema/*.sql; and the private-layer location, BIBLE_PRIVATE_DIR (default data-private/). If you have no access to my computer, tell me to read those locations and do not claim to have read them. Open databases read-only and do not write Bible data.

Bible Explorer listens on 127.0.0.1:8796, and local AI stays the default. Help me install a pinned Grok Build CLI from xAI's official distribution. I will run "grok login --device-auth" myself; do not read the CLI's login files. Guide me to Settings, choose xAI Grok, leave the CLI path as grok or enter its absolute path, press Save, then Test Grok CLI. Only the question and evidence context, with the app's instructions, go online. The CLI never runs in the background and the app stores no API key. After 120 seconds or an error, the local model answers.

Work step by step and wait for me to confirm each step before installing anything or changing settings.
Download software only from its official site, use a specific pinned version, and never pipe a remote install script into a shell.
Never ask me to paste an API key or login token into chat, a file, or the repository. Secrets go only in environment variables. Never commit .env or any .env* file.
Never add copyrighted text (for example the ESV) to the repository. Licensed data stays on my computer for personal use only.
Stop and ask me if anything does not match docs/connecting-ai.md or AGENTS.md.

Success check: Test Grok CLI succeeds, /api/ai/backend reports grok_cli, and I know how to switch back to Local.
```

## 4. Verifying the connection

- The **AI** chip in the title bar shows the local AI health check.
- `http://127.0.0.1:8796/api/ai/status` shows `reachable`, `ollama_url`, `primary_url`, `bridge_fallback`, `model_installed`, and any `error`.
- `http://127.0.0.1:8796/api/ai/models` shows `reachable`, the `defaults` for `ask`, `help`, and `entity`, each dropdown's `surfaces`, and `installed_chat_models`.
- `http://127.0.0.1:8796/api/ai/backend` shows the selected backend without starting the CLI.
- `http://127.0.0.1:8796/api/ai/ps` shows the models currently loaded.

```text
Prompt for your AI assistant

Goal: Verify Bible Explorer's AI connection.

Read first and use as the source of truth: SCHEMA-DICTIONARY.md and SCHEMA.md; data/ontology.sqlite (object_type, object, edge, relation, source, and the UI index ui_node, ui_alias, ui_link, ui_shot); schema/*.sql; and the private-layer location, BIBLE_PRIVATE_DIR (default data-private/). If you have no access to my computer, tell me to read those locations and do not claim to have read them. Open databases read-only and do not write Bible data.

Bible Explorer listens on 127.0.0.1:8796. Read /api/ai/status, /api/ai/models, /api/ai/backend, and /api/ai/ps. Explain reachable, ollama_url, bridge_fallback, model_installed, and the defaults for ask, help, and entity. Do not change settings, and do not press Test Grok CLI without asking me, because it sends an online request.

Work step by step and wait for me to confirm each step before installing anything or changing settings.
Download software only from its official site, use a specific pinned version, and never pipe a remote install script into a shell.
Never ask me to paste an API key or login token into chat, a file, or the repository. Secrets go only in environment variables. Never commit .env or any .env* file.
Never add copyrighted text (for example the ESV) to the repository. Licensed data stays on my computer for personal use only.
Stop and ask me if anything does not match docs/connecting-ai.md or AGENTS.md.

Success check: /api/ai/status and /api/ai/models report reachable=true, and asking about John 3:16 returns an answer citing that verse.
```

## 5. PDF ingest and the Content Library

Importing a PDF uses references only by default. Open **Content Library → Import PDF** to choose references only, local AI (Ollama), or Grok CLI. In the app, local classification uses the app's Ollama address and the small planning model, or `BIBLE_AI_MODEL` if set. Grok CLI is refused unless you selected it in AI backend settings. Classification sends up to 3,000 characters of each chunk. If it fails, the reference-based result remains.

Command line:

``` bash
python3 tools/ingest_pdf.py ingest FILE.pdf --classifier ollama
```

If `BIBLE_OLLAMA_HOST` is unset, this command uses `http://127.0.0.1:11434`. Anchor suggestions in the library default to local AI and are applied only after the user confirms them. See [ingesting your own PDFs](ingesting-your-own-pdfs.md) and [Content Library](content-library.md).

```text
Prompt for your AI assistant

Goal: Import my own PDF into Bible Explorer's Content Library.

Read first and use as the source of truth: SCHEMA-DICTIONARY.md and SCHEMA.md; data/ontology.sqlite (object_type, object, edge, relation, source, and the UI index ui_node, ui_alias, ui_link, ui_shot); schema/*.sql; and the private-layer location, BIBLE_PRIVATE_DIR (default data-private/). If you have no access to my computer, tell me to read those locations and do not claim to have read them. Open databases read-only and do not write Bible data. You may import only the document I choose, through the app or tools/ingest_pdf.py.

Confirm that I own the PDF or may use it for personal use. The app listens on 127.0.0.1:8796; use Content Library > Import PDF, or python3 tools/ingest_pdf.py ingest FILE.pdf --classifier none (or --classifier ollama or --classifier grok_cli) (default none; requires Poppler pdftotext). Grok CLI works only if I selected it in AI backend settings. The library is data-private/library.sqlite. Every chunk should anchor to the Bible or be marked unanchored, and I confirm any suggested anchor. Ask before removing a document.

Work step by step and wait for me to confirm each step before installing anything or changing settings.
Download software only from its official site, use a specific pinned version, and never pipe a remote install script into a shell.
Never ask me to paste an API key or login token into chat, a file, or the repository. Secrets go only in environment variables. Never commit .env or any .env* file.
Never add copyrighted text (for example the ESV) to the repository. Licensed data stays on my computer for personal use only.
Stop and ask me if anything does not match docs/connecting-ai.md or AGENTS.md.

Success check: /api/library/documents lists the document, /api/library/coverage shows anchored and unanchored chunks, and git status shows no imported content.
```

## 6. Privacy and security

- The server binds to `127.0.0.1` by default (`BIBLE_HOST`; port `BIBLE_PORT`, default 8796). It refuses a non-loopback address without `BIBLE_PASSWORD`. Keep it local.
- Secrets such as the optional `ESV_API_KEY` come only from environment variables. `.env` and `.env.*` are gitignored; only the empty placeholder `.env.example` is committed.
- Licensed text stays on your computer for personal use only, unless you choose the online backend or send it to an external assistant.
- PDF ingest follows the backend rules in section 5.

## 7. Troubleshooting

| Problem | What to do |
|---|---|
| Model missing | Run the `ollama pull <model>` command shown in the error, on the same Ollama the app uses, or pick an installed model. |
| Context too large | Shorten the question or added context, turn off Deep, or choose a model with a larger context. Check that a bridge reports the real `context_length`. |
| Ollama not running | Start Ollama and check `BIBLE_OLLAMA_HOST`. The app defaults to port 11435; a standard Ollama install uses 11434. |
| Grok CLI signed out | Run `grok login --device-auth` in your own terminal, then press **Test Grok CLI**, or switch to Local. |
| Port in use | Stop the earlier Bible Explorer server, or start on another port: `BIBLE_PORT=8797 python3 app/server.py` (PowerShell: `$env:BIBLE_PORT = "8797"`). |

```text
Prompt for your AI assistant

Goal: Troubleshoot Bible Explorer's AI connection.

Read first and use as the source of truth: SCHEMA-DICTIONARY.md and SCHEMA.md; data/ontology.sqlite (object_type, object, edge, relation, source, and the UI index ui_node, ui_alias, ui_link, ui_shot); schema/*.sql; and the private-layer location, BIBLE_PRIVATE_DIR (default data-private/). If you have no access to my computer, tell me to read those locations and do not claim to have read them. Open databases read-only and do not write Bible data.

Bible Explorer listens on 127.0.0.1:8796 by default. Ask me for the symptom and the output of /api/ai/status. Model missing: ollama pull <model>. Context too large: shorten the question or turn off Deep; ai.num_ctx defaults to 16384. Ollama not running: start Ollama and check BIBLE_OLLAMA_HOST (app default http://127.0.0.1:11435). CLI signed out: I run grok login --device-auth myself. Port in use: stop the earlier Bible Explorer server or set another BIBLE_PORT. Do not stop unrelated processes or delete data.

Work step by step and wait for me to confirm each step before installing anything or changing settings.
Download software only from its official site, use a specific pinned version, and never pipe a remote install script into a shell.
Never ask me to paste an API key or login token into chat, a file, or the repository. Secrets go only in environment variables. Never commit .env or any .env* file.
Never add copyrighted text (for example the ESV) to the repository. Licensed data stays on my computer for personal use only.
Stop and ask me if anything does not match docs/connecting-ai.md or AGENTS.md.

Success check: /api/ai/models reports reachable=true on the chosen port, and a question about John 3:16 returns a cited answer.
```
