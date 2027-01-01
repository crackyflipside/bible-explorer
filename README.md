# Bible Explorer

A local desktop Bible study and investigation explorer. It runs as a small Python server on your own computer and opens in your browser. It is meant for personal, single-user use.

Local AI comes first: answers are produced by a local model through Ollama, and answers cite the verses they use. The Grok Build CLI (`grok`) can be turned on as an optional online backend in Settings. It is never required, and local AI stays the default.

## Connecting AI

Local AI through Ollama is the default. You can also connect a local model through an Ollama-compatible bridge, turn on the optional online Grok Build CLI, or let an external assistant read the data through the local read-only MCP server. See [docs/connecting-ai.md](docs/connecting-ai.md), which includes a prompt for each connection mode that you can paste into your own AI assistant. Coding agents should read [AGENTS.md](AGENTS.md).

## The pseudo-ontology is the controller

The ontology is the source of truth in every connection mode. The open layer is `data/ontology.sqlite` (`object_type`, `object`, `edge`, `relation`, and the UI index `ui_node`, `ui_alias`, `ui_link`, `ui_shot`). The private layer is `data-private/` (`BIBLE_PRIVATE_DIR` overrides it) and ships empty. Definitions are in `SCHEMA-DICTIONARY.md` and `schema/`. Pick one or more modes; the link in each row opens that mode's prompt.

| Mode | Access |
|---|---|
| [In-app local AI](docs/connecting-ai.md#mode-1-in-app-local-ai-ollama-default) (default) | The app resolves the question through the ontology; the model reads only the evidence and cites it |
| [In-app Grok CLI](docs/connecting-ai.md#mode-2-in-app-grok-cli-optional-online) (optional) | Same flow; only the question and evidence go online, with local fallback |
| [External assistant via MCP](docs/connecting-ai.md#mode-3-external-assistant-through-the-local-read-only-stdio-mcp-tool-server) | Read-only local stdio server, `app/bible_mcp_server.py` |
| [Coding agent](docs/connecting-ai.md#mode-4-coding-agent-in-the-repository) | Direct files and databases, following [AGENTS.md](AGENTS.md) |
| [Plain chat AI](docs/connecting-ai.md#mode-5-plain-chat-ai-with-no-access) | Guided setup only; no access to your data |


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

## What ships in this copy

- The application code, UI, API routes, help pages, tests, and build scripts.
- Schemas for every store, including the private layer. The private-layer databases (`data-private/esv.sqlite`, `ontology-esv.sqlite`, `conversations.sqlite`, `findings.sqlite`, `esv-cache.sqlite`) ship **empty**: schema only, 0 rows. The same DDL is in `schema/`.
- No ESV text, ESV Study Bible notes, articles, maps or images, cached ESV responses, conversations, findings, or personal study data.
- No generated open databases. They are large, so they are rebuilt locally (see below).

Where a screen would show licensed data and none is loaded, it shows: "No licensed data loaded. See docs/adding-licensed-translations.md".

## Start on Windows

`Bible Explorer.exe` in this folder starts Bible Explorer on Windows (64-bit). Double-click it. It finds Python, starts the app server through `pc\BibleExplorer.ps1`, and opens the app in a browser.

- **First run and SmartScreen.** The exe is not code-signed, so Windows SmartScreen may say "Windows protected your PC". Check that the file's SHA256 matches the value below, then click **More info** and **Run anyway**. If the file's Properties show "This file came from another computer", you can also tick **Unblock**.
- **Requirements.** Python 3.11 or newer. The launcher looks in `python\` inside this folder first, then the `py` launcher, then `python` on PATH, then the standard per-user install. For local AI, start Ollama (it is used if it answers on 127.0.0.1:11434), or put a portable Ollama at `ollama\ollama.exe`. The port comes from `app\config.json` (default 8796).
- **Browser choice.** On the first start a dialog asks:
  1. **Use my default browser**: any browser, including Chrome or Edge if you made it your default.
  2. **Use a private open-source browser**: ungoogled-chromium kept in `browser\ungoogled-chromium\` inside this folder, with its own profile in this folder. If it is not there, the launcher offers to download the pinned release (about 196 MB). The download shows a progress window with Cancel, is checked against its pinned SHA256 (a mismatch is refused and explained), and is extracted into `browser\`. If the download is declined or fails, Firefox is used if it is installed, otherwise your default browser. Nothing is downloaded unless you agree.

  The choice is saved in `config\launcher.json` (`"browser"` is `default`, `ungoogled-chromium`, `firefox`, or a path to a browser program). Change it later with `"Bible Explorer.exe" --choose-browser`, or in the app's **Settings** screen under **Browser**.
- **Other options.** `--install-browser` downloads and installs the open-source browser. `--stop` stops the server and any Ollama this launcher started. `--no-browser` starts without opening a window. `--quiet` hides the message box after `--stop`. Exit codes: 0 ok, 2 no Python 3.11+, 3 `pc\BibleExplorer.ps1` missing, 4 start failed, 5 browser install failed, 6 browser install cancelled.
- **Where it writes.** Only inside this folder: `logs\`, `run\`, `config\`, `browser\`, the browser profiles, `tmp\`, and `ollama-home\` if it starts Ollama. It needs no admin rights and changes no system settings.

The launcher source, build script and notes are in `launcher/` (see `launcher/README.md`).

| File | Size | SHA256 |
|---|---:|---|
| `Bible Explorer.exe` | 7,385,600 bytes | `917a8391934480e66a3ff42c9e4448b49e28e31469856e3bc5952fe438297f68` |

Built with Go 1.27.5 and go-winres v0.3.3. The build is reproducible: the same source and tools give the same SHA256.

    GOWINRES=/path/to/go-winres launcher/build.sh

Pinned browser download: ungoogled-chromium 158.0.8127.107-1.1, Windows x64 portable zip
`https://github.com/ungoogled-software/ungoogled-chromium-windows/releases/download/158.0.8127.107-1.1/ungoogled-chromium_158.0.8127.107-1.1_windows_x64.zip`
SHA256 `962185d5444fd0fa852b0d4ccbf1773a55c1797394621c087c85464cfc7b3cb4`.

## Requirements

- Python 3.11 or newer (standard library only for the server).
- Ollama, for local AI. Pull a chat model yourself, for example `ollama pull qwen3.5:9b`. The app never downloads models.
- Poppler `pdftotext`, only if you import your own PDFs into the Content Library.
- Optional: the Grok Build CLI on your PATH, if you choose the online backend.

## Setup

1. Set any optional values listed in `.env.example` in the environment before starting the server. The app reads environment variables only and does not load `.env` files. The optional `ESV_API_KEY` is never written to disk by the app.
2. Rebuild the open data (next section).
3. Start the server:

       python3 app/server.py

   Then open http://127.0.0.1:8796. On Windows you can also use `pc/Start-BibleExplorer.cmd`.

The default translation is KJV. ASV and WEB are also included once the data is built.

## Rebuilding the open data

The open sources are public domain or openly licensed. See `DATA-LICENSES.md`.

    cd data-src && ./fetch.sh && cd ..
    python3 pipeline/import_open.py
    python3 pipeline/sanity.py

Then build the ontology, map, reference, commentary and alternate-language stores as described in `ontology/README.md` and `LICENSES.md`:

    python3 ontology/build_open.py
    python3 ontology/geo_build.py
    python3 ontology/ref_build.py
    python3 tools/build_commentary.py
    python3 tools/build_alt.py
    python3 tools/build_ui_index.py data/ontology.sqlite
    python3 tools/audit_ui_index.py

Two sources are left out of this copy on purpose:

- Tyndale Open Bible Dictionary: many entries quote the copyrighted NLT.
- Gill's commentary module: the module file states no license of its own.

Skip them when building `data/reference.sqlite` and `data/commentary.sqlite`.

## Licensed translations

ESV support is still in the code: the ESV API client, key handling, the private-layer loader, and the Study notes, Articles, and Maps & media features. The data is not included. See `docs/adding-licensed-translations.md`.

## Your own documents and relationships

- Import your own PDFs with the document ingest agent: `docs/ingesting-your-own-pdfs.md`.
- Browse them in the Content Library, anchor them to verses, and create your own relationship types and links: `docs/content-library.md`.

Imported documents, chunks, and your links are stored only in `data-private/`; the library database and imported files are gitignored.

## Tests

    python3 app/tests/test_library.py

Run the other files in `app/tests/` the same way. Tests that need data which is not shipped skip instead of failing.

## License

The Bible Explorer code is licensed under the GNU General Public License, version 3 or (at your option) any later version (GPL-3.0-or-later). See `LICENSE`.

This license applies only to the Bible Explorer code. It does not cover the Bible texts, original-language data, cross-references, dictionaries, commentaries, maps, third-party libraries, or documents you import. Those keep their own licenses, per `DATA-LICENSES.md`.
