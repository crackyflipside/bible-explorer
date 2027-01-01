# Bible Explorer AI answer test set - report

- Run: 2026-12-08 19:34 EST | label `new-questions-accuracy-review` | model `qwen3.5:2b` | planner `(app default)` | server http://127.0.0.1:8796
- Test set: 9 graded questions (+0 setup turns), questions.jsonl sha256 `6b11ed0a10f8b637`, runner v2
- Re-check with cite.py: on
- Scores are heuristic; read the answers (private transcripts: `./data-private/ai-eval/new-questions-accuracy-review`).

## Summary

| Measure | Value |
|---|---|
| Passed (all checks) | 3 / 9 (33%) |
| Mean score (0-100) | 81.8 |
| Verse recall, answer cites required verses | 43% |
| Verse recall, required verses were in the evidence pack | 64% |
| Citation validity, raw (kept / kept + dropped by cite.py) | 78% |
| Sentences dropped by cite.py | 10 |
| Re-check drops (should be 0) | 0 |
| Uncited factual sentences flagged | 38 |
| Questions with a forbidden-claim hit | 0 |
| Required behaviours met | 87% |
| Answer mode matched expectation | - |
| Errors | 0 |
| Latency p50 / p95 / max | 33 / 71 / 71 s |
| Mean answer length | 291 words |

## By category

| Category | Passed | Mean score | Answer recall | Evidence recall |
|---|---|---|---|---|
| entities | 1 / 3 | 87.5 | 24% | 57% |
| interpretation | 1 / 1 | 94.6 | 67% | 83% |
| textual | 1 / 3 | 81.7 | 72% | 89% |
| typology | 0 / 1 | 73.7 | 11% | 33% |
| word_study | 0 / 1 | 60.8 | 15% | 23% |

## Questions

| Id | Category | Pass | Score | Recall (answer / evidence) | Dropped | Flagged | Secs | Words | Why it failed |
|---|---|---|---|---|---|---|---|---|---|
| ty-elijah | typology | FAIL | 73.7 | 11% / 33% | 2 | 5 | 43 | 249 | recall 1 of 3 needed (missing Mal.4.5, Mal.4.6, Matt.11.14, Matt.17.10, Matt.17.13) |
| en-herod | entities | PASS | 100.0 | 40% / 70% | 0 | 4 | 42 | 395 |  |
| en-tribe-founder | entities | FAIL | 86.5 | 22% / 56% | 1 | 1 | 27 | 237 | recall 2 of 3 needed (missing Gen.48.5, Gen.49.9, Gen.49.10, Num.1.32, Num.1.34) |
| en-kings | entities | FAIL | 76.0 | 11% / 44% | 1 | 2 | 33 | 278 | recall 1 of 3 needed (missing 1Kgs.22.40, 1Kgs.22.50, 1Kgs.22.51, 2Kgs.3.1, 2Kgs.8.16) |
| gr-kyrios | word_study | FAIL | 60.8 | 15% / 23% | 3 | 12 | 71 | 512 | recall 2 of 4 needed (missing Rom.10.9, Rom.10.13, Joel.2.32, Phil.2.9, Isa.45.23); behaviour not met: says it is interpretation / attributes a source |
| tv-mark16 | textual | PASS | 100.0 | 67% / 67% | 0 | 1 | 13 | 117 |  |
| tv-comma | textual | FAIL | 66.2 | 100% / 100% | 1 | 1 | 7 | 102 | behaviour not met: explains it as a textual difference (later Greek manuscripts / Latin tradition) |
| lxx-deut32 | textual | FAIL | 78.8 | 50% / 100% | 1 | 5 | 23 | 179 | recall 1 of 2 needed (missing Heb.1.6) |
| sg-nephilim | interpretation | PASS | 94.6 | 67% / 83% | 1 | 7 | 42 | 553 |  |
