# Bible Explorer: plan

Owner: the app owner. Personal, single-user, local-only study tool (confirmed 2026-12-08: no public site, no tunnel, no sharing). Built by the Bible Explorer agent. Separate project; it borrowed its design only (see README).

## 1. Architecture (as built, 2026-12-08)
```
data-src/ (pinned downloads + SHA256SUMS) ──pipeline/import_open.py──▶ data/bible.sqlite (open data, rebuildable)
ontology/ (one-time Grok build + audit fixes) ─────────────────────────▶ data/ontology.sqlite (open layer)
the owner's ESV Study Bible ePub ──importers/esvsb_epub.py + ontology/esv_parse.py ──pipeline/merge_esv.py──▶ data-private/esv.sqlite (ONE private db, esvsb-2.0)
tools/build_embeddings.py (nomic-embed-text:v1.5) ──▶ data/embed/ (verses, ontology cards)  +  data-private/embed/ (study notes, articles)
                                                                            ▼
app/server.py (Python stdlib HTTP, 127.0.0.1:8796) ── static UI (plain JS, Aero theme) ── app/ai.py ──▶ Ollama (127.0.0.1:11434 on the PC)
```
- **Layers** : corpus (data-src) → data contract/index (SCHEMA.md, bible.sqlite) → scopes/search/perspectives → analyst layer (the owner's notes; only human writes) → tools → UI → AI answers. A layer reads only from layers below it.
- **AI answer recipe** (app/ai.py; planner.py, retrieve.py, modes.py, cite.py, embed.py): follow-up rewrite (4b) → rules-first evidence planner (mode; refs incl. full and cross-chapter ranges; Strong's ids incl. transliterations like hesed/agape; ontology entities; named books as scope, never keywords; keywords) with the 4b only when rules find nothing → answer mode (word study, passage, topical, compare translations, harmony, timeline), each with its own evidence recipe and output shape (1,000-1,500 output tokens) → evidence pack ≈7,000 tokens: full ranges ranked by relevance, Strong's occurrences spread across the canon, ontology edges (quotes, alludes_to, fulfills, parallel_to, participant_in, parent_of/sibling_of/spouse_of, occurred_at), OpenBible xrefs, keyword + semantic search fused by reciprocal rank, ESV Study Bible notes and articles (FTS + semantic), lexicon cards, ESV headings → 9b with num_ctx 16384, keep_alive 30m, optional Deep (thinking on) → strict citation check (cite.py) → label "AI draft (local model) – interpretation". ESV text and notes are used only from the private local import on the PC; ESV from the API slot is never put in a pack.
- **Help chat**: help/*.md split at headings into ≤400-token sections, BM25 + synonyms, always-on capabilities core, filled to a 2,500-token budget; answered by the 4b; only section ids are logged.
- **Updates**: one signed zip (tools/pack-pc-update.sh), installed by pc/BibleExplorer.ps1 on the next launch after signature, hash, path, protected-path and version checks; backup + rollback; see README "Signed updates".

## 2. Design origin
This is a separate project. It borrowed design ideas at the start and holds standalone copies of the few small pieces it adapted (server skeleton, BM25 help retriever, Aero theme file, screenshot tool). It has no code, imports, symlinks, paths, settings, env vars, cookies, pid files or runtime dependency on any other project.
- Layers: corpus (data-src) → data contract/index (SCHEMA.md, bible.sqlite) → scopes/search/perspectives → analyst layer (the owner's notes; only human writes) → tools → UI → AI answers. A layer reads only from layers below it.
- Planned tools (phase 2–3): "where else does Scripture say this" (corroboration-style), "passages in tension" shown as candidates only, NT quotations of OT, synoptic parallels, people graph; UI: tool drawer, Ctrl+K palette, URL state, minimal mode.
- 
Still to port (phase 2–3): Pilot (AI drives the UI with confirm + undo), question-to-query, AI health panel (today: a status chip), jobs with ETA/cancel, workspace/panels/palette.

## 3. Windows packaging (recommendation: local server + browser in app mode)
**Recommended:** pinned Python embeddable zip (python.org, version + sha256 pinned) in `%USERPROFILE%\BibleExplorer\`, the app folder, and a `Start-BibleExplorer.ps1` that starts the server on 127.0.0.1 and opens `msedge --app=http://127.0.0.1:8796` (a window with no browser chrome). Reasons: the server is stdlib-only (no pip installs), it is a proven local pattern, nothing listens beyond loopback, updates are a folder copy, and Ollama is already installed. Footprint ≈ 30 MB + data (≈160 MB).
**Not now:** Electron (≈150 MB runtime, Node supply chain, nothing gained over Edge app mode); Tauri (needs a Rust toolchain + WebView2 build and signing; reconsider only if the owner wants a single .exe with tray icon).

## 4. Local models (RTX 3080 10 GB; sizes = Ollama registry download size, 2026-12-08)
| Role | Model | Size | Notes |
|---|---|---|---|
| Answers (default) | `qwen3.5:9b` | 6.55 GB | num_ctx 16384, think=false (Deep mode: think=true, +2,500 tokens) |
| Planning (fallback), follow-up rewrite, Help | `qwen3.5:4b` | 3.32 GB | config ai.planner_model / help_model |
| Embeddings (semantic search) | `nomic-embed-text:v1.5` | 0.27 GB | digest 0a109f422b47; the owner pulls it himself; the app never pulls models |
| Alternatives | `qwen3:8b`, `llama3.1:8b` | ~5 GB | not configured |
Box stand-in: `qwen3.5:2b` (CPU) on a pinned Ollama v0.40.21 at 127.0.0.1:11435; `BIBLE_AI_MODEL` overrides every model on the test machine.
**Recommended Ollama settings for the PC** (Windows user environment variables; restart Ollama after setting; NOT applied by this project):
- `OLLAMA_FLASH_ATTENTION=1` – faster attention and needed for a quantized KV cache.
- `OLLAMA_KV_CACHE_TYPE=q8_0` – halves the KV-cache memory so 16k context fits beside the 9b weights in 10 GB with negligible quality loss.
- `OLLAMA_NUM_PARALLEL=1` – one request at a time (the app already queues), so the 16k context is not multiplied by parallel slots.
- `OLLAMA_KEEP_ALIVE=30m` – keeps the model loaded between questions (the app also sends keep_alive=30m per request).
- Leave `OLLAMA_MAX_LOADED_MODELS` at its default: the 9b and 4b together do not fit in 10 GB, so Ollama swaps them (seconds, from RAM).

## 5. ESV (Crossway) – rules and compliance
**As built:** the ESV text, study notes, articles, headings, footnotes and media come from the owner's own purchased, DRM-free ESV Study Bible ePub, imported once into data-private/esv.sqlite (box copy for the one-time build; PC copy for use). Personal, non-public use on his PC only; nothing fetched from the web; the local AI on his PC may read it; never in templates, skills, repos, exports, public pages or shared screenshots. The ESV API slot below is a fallback only when the private import is missing.
API slot rules (source: https://api.esv.org/, copy in notes/):
Rules: non-commercial only; ≤500 verses or ½ book (whichever less) per query; ≤500 verses or ½ book shown on any page; **local storage ≤500 verses and never ½ of any book**; 5,000 queries/day, 1,000/hour, 60/minute; don't change words (may omit headings/footnotes/verse numbers; ellipsis only if meaning unchanged); "ESV" after each quotation; ESV copyright notice on the site and a link to www.esv.org on each page; don't share/publish the key; users must be individuals/non-commercial orgs using it consistently with Crossway's statement of faith; key revocable. Print/media quotation permission (www.esv.org copyright page): ≤500 consecutive verses, < ½ book, < 25% of the work, full notice.
Compliance: key only in env `ESV_API_KEY`; esv.py enforces every cap above (cache LRU, per-book half cap, page cap, rate limiter); notice + "(ESV)" + esv.org link on every ESV view; ESV never in data/, AI packs, exports, templates, skills or screenshots shared outside; private local use only.

## 6. Names of God Bible (NOG) – findings 2026-12-08
- NOG = GOD'S WORD (GW) text with Hebrew divine names restored, ed. Ann Spangler, © 2011 Baker Publishing Group (https://www.biblegateway.com/versions/Names-of-God-NOG-Bible/). Quotation rule there: up to 500 verses without written permission if ≤½ of any book and <25% of the product; "GW" after each quotation (non-sale); larger use → <publisher permissions contact>.
- GW itself has been published and licensed by God's Word to the Nations Mission Society since 2016 (https://godsword.org/pages/copyright-notices): up to **250** verses, ≤½ book, <25% of product; notice required; larger use → <publisher permissions contact>.
- Baker's general permissions page: https://bakerpublishinggroup.com/pages/permissions (request form; 3–5 weeks; fees possible).
- **API.Bible**: neither NOG nor GW is in its 417-version catalog (https://api.bible/llms-full.txt, https://api.bible/bibles). Not available there.
- **YouVersion Platform API** (https://developers.youversion.com/api/bibles): licensing per publisher; whether GW/NOG is offered can only be checked with a free app key (`GET /v1/bibles?language_ranges[]=en&all_available=true`). Unverified.
- Bible Gateway shows NOG but has no public developer API.
- **Conclusion:** there is no ready licensed API for NOG today. The legitimate routes are (a) ask Baker (NOG) or the GW Mission Society (GW) for written permission for personal digital use, or (b) check YouVersion with a key. Until then nothing is fetched, scraped, or stored.
- **Slot design (ready, off):** same as ESV: a `licensed_slots.nog` entry with `provider` (none | youversion | apibible), key from env (`NOG_API_KEY` / `YVP_APP_KEY`), private capped cache (≤250 verses to satisfy the stricter GW rule, ≤½ book), "GW"/NOG designation after each quotation, notice per publisher, never in AI packs or exports.
- **Built now (open data):** a "Divine names" layer in the reader that shows the Hebrew names of God in each verse (YHWH/Yah, Elohim, Adonai, El, Shaddai, Elyon, Sabaoth) from STEPBible TAHOT extended Strong's tags (CC BY) – the core idea of NOG without its text.

## 7. Phases
1. **(done 2026-12-08)** Licensing review, pinned open data, SQLite import + sanity counts, first slice: reader (KJV/ASV/WEB + ESV slot), cross references, original words, divine names, AI Ask with checked citations, Help chat, status chip health check, screenshots.
1b. **(done 2026-12-08)** ESV Study Bible import (one private db), ontology + audit fixes, Ask upgrade: evidence planner, 6 answer modes, Deep mode, semantic search (nomic-embed-text), strict citation check, Articles panel, conversations, signed single-zip updates with backup/rollback.
2. Versification map (STEPBible TVTMS); people/places/events from Theographic + OpenBible geocoding (map, family tree, timeline with attributed chronologies); OSHB/MorphGNT alt morphology; word study (all occurrences of a lemma, KJV/WEB renderings); semantic search (nomic-embed-text); NT-quotes-OT; synoptic parallels; scopes/groups/perspectives; Ctrl+K palette; Windows package.
3. Analyst layer (notes, highlights, study trails, attributed views of scholars/traditions), Pilot + question-to-query, accuracy golden set reviewed with the accuracy reviewer, NOG/GW slot if a license is obtained.

## 8. Needs the owner (PC actions, each approved separately)
- Copy ONE signed update zip to %USERPROFILE%\BibleExplorer\updates\Bible-Explorer-update.zip; it installs on the next launch (signature, hashes, paths, version checked; backup + rollback). The first package also carries the new launcher with the pinned public key, so this first install of the signed-update launcher must be a manual copy of pc\BibleExplorer.ps1 (a key cannot be introduced by an update).
- `ollama pull nomic-embed-text:v1.5` (≈274 MB) for semantic search.
- Optional Ollama environment variables listed in section 4.
- NOG: whether to ask Baker / GW Mission Society for permission, and whether to create a YouVersion developer key to check GW availability.
