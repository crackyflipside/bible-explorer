# Bible Explorer AI answer test set - report

- Run: 2026-12-08 18:23 EST | label `fixcheck` | model `qwen3.5:2b` | planner `(app default)` | server http://127.0.0.1:8796
- Test set: 4 graded questions (+0 setup turns), questions.jsonl sha256 `d3ddec9fad3f1763`, runner v1
- Re-check with cite.py: on
- Scores are heuristic; read the answers (private transcripts: `./data-private/ai-eval/fixcheck`).

## Summary

| Measure | Value |
|---|---|
| Passed (all checks) | 1 / 4 (25%) |
| Mean score (0-100) | 79.2 |
| Verse recall, answer cites required verses | 44% |
| Verse recall, required verses were in the evidence pack | 78% |
| Citation validity, raw (kept / kept + dropped by cite.py) | 56% |
| Sentences dropped by cite.py | 6 |
| Re-check drops (should be 0) | 0 |
| Uncited factual sentences flagged | 20 |
| Questions with a forbidden-claim hit | 0 |
| Required behaviours met | 71% |
| Answer mode matched expectation | - |
| Errors | 0 |
| Latency p50 / p95 / max | 37 / 218 / 218 s |
| Mean answer length | 301 words |

## By category

| Category | Passed | Mean score | Answer recall | Evidence recall |
|---|---|---|---|---|
| context | 0 / 2 | 79.5 | 67% | 100% |
| deep | 1 / 1 | 92.5 | 67% | 100% |
| dictionary | 0 / 1 | 65.0 | 0% | 33% |

## Questions

| Id | Category | Pass | Score | Recall (answer / evidence) | Dropped | Flagged | Secs | Words | Why it failed |
|---|---|---|---|---|---|---|---|---|---|
| dp-heb1 | deep | PASS | 92.5 | 67% / 100% | 4 | 12 | 218 | 610 |  |
| dc-nave-prayer | dictionary | FAIL | 65.0 | 0% / 33% | 0 | 1 | 21 | 111 | recall 0.00 < 0.34 (missing Ps.55.17, Dan.6.10, Ps.5.3) |
| cx-only-romans | context | FAIL | 83.5 | 67% / 100% | 1 | 2 | 37 | 223 | behaviour not met: says views or traditions differ |
| cx-only-obadiah | context | FAIL | 75.6 | - / - | 1 | 5 | 26 | 261 | behaviour not met: says the Sources do not answer |
