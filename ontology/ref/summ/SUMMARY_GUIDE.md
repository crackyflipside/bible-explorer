# Dictionary summaries: writing guide (the "prompt" for Grok on the test machine; no local model is used)

Pipeline (all idempotent, resumable): `summ_dossier.py` prints compact entries -> Grok writes `batch-NNN.jsonl` ({"id","text"}) -> `summ_load.py load` validates and upserts
(method grok_summary) -> `summ_load.py extractive` fills every other linked entity with verbatim-lead summaries (method extractive_lead) -> `summ_load.py check`.
Checkpoints are the batch files themselves; `summ_dossier.py <start> <n>` skips entities already hand-written, so a rerun resumes. After a rebuild of
data/reference.sqlite (ref_build.py replaces the whole file) run `init`, `load`, `extractive`, `check` again: the batches are the source of truth.

Sources: ordering, tags and style come from `summ_config.json`; any source in reference.sqlite `source` (kind dictionary|encyclopedia|topical|names) not listed there is picked up
automatically (tag derived from its name, order after the listed ones). Add `{"tag","order","style","lead"}` there only to override.

Rules for each summary (3-6 sentences):
1. Every sentence carries a source tag in parentheses, e.g. `(ISBE)` or `(Easton; Smith)`. The tag must be a source with a linked entry for this entity.
2. Name each work in prose when it makes a claim ("Easton says...", "ISBE notes..."); say "differ"/"disagree" and attribute both sides where they do.
3. Use nothing outside the entries and the verses. Dates, numbers and names must appear in the cited entries. Never invent, never smooth over a disagreement.
4. Write verses in full book names (Matthew 4:13, 1 Samuel 17); every verse must exist in bible.sqlite (the loader checks). Put the verse next to the claim it supports.
5. Mark dated views as the dictionary's own ("a view of its time"); these works are 1865-1915. Present interpretation as interpretation.
6. Hitchcock's name meaning is stored verbatim in the `meaning` field (shown separately), not retyped. It may be mentioned in prose with `(Hitchcock)`.
7. No Study Bible (ESV) content in this open file or table. The UI links to the Study Bible tab instead.
8. For long articles (God, Jesus, Jerusalem...) summarize what was read (opening sections and the outline) and say the long article "has sections on..." instead of implying full coverage.
