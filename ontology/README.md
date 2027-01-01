# Bible Explorer ontology (onto-1.0.0): one-time full build, 2026-12-08

Grok did the processing and extraction on the test machine, the same way as the UAP Gerb explorer. The local Ollama model only answers questions later.
This was a **one-time build**. The scripts are kept so the work can be audited and rebuilt by hand; they are not an incremental pipeline.

## Outputs
- `data/ontology.sqlite`: open layer (no ESV content; integrity gate `esv_rows_in_open_db = 0`)
- `data-private/ontology-esv.sqlite`: ESV Study Bible derived layer. Crossway copyright, personal use only, git-ignored, mode 600. Never copy it anywhere public.
- Model, ids, relations, provenance: ../SCHEMA.md. Licenses: ../LICENSES.md.

## Rebuild order (Python 3.13 stdlib only; run from this folder)
1. `python3 esv_parse.py`: unzips `data-private/esvsb.epub` to `data-private/x/` and writes the parsed ESV tables to `ontology-esv.sqlite`. It also checks verse counts against the KJV.
2. `python3 build_open.py`: builds the open layer from `data/bible.sqlite` (KJV, STEPBible lemmas, OpenBible xrefs) and the pinned Theographic and OpenBible geo files in `data-src/`.
3. `python3 build_private.py`: builds passages, notes, articles, media, ESV xrefs, chart quotes, note mentions, media depicts and prefigures candidates.
4. `python3 grok_load.py`: loads the Grok batches in `runs/*/output.txt` through the validation gates. Rejected lines go to `runs/<batch>/rejected.jsonl`. It then runs the rule passes (theme tagging, divine names, same_as/part_of).
5. `python3 fixes/apply_fixes.py`: audit corrections (fix-1.0.0, see fixes/README.md). Run it once, on a fresh build.
6. `python3 eval.py`: golden set (`golden/golden.jsonl`) plus integrity gates, written to `eval/report.json`.
7. `python3 coverage.py`: counts and per-book coverage, written to `eval/coverage.json`.
`lookup.py <name>` lists candidate ids for a name, which helps when writing a new batch.

## Grok extraction
`runs/PROMPT.md` is the fixed prompt (grok-1.0) with its line formats. Each batch folder keeps `prompt.md` and `output.txt` (refs, ids and Grok's own wording; no ESV text).
- Gates: names must resolve to an existing id with no ties; refs must parse; relations must be in `vocab.RELS`.
- Quote, allusion, parallel and fulfilment items need evidence: an OpenBible xref, or at least 2 shared KJV content words.
- Themes and divine names need a STEPBible lemma.
- Manual precision sample of the rule layer: `eval/manual_sample.md`.
