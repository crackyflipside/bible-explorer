# Bible Explorer AI answer test set - report

- Run: 2026-12-08 19:28 EST | label `baseline-2b` | model `qwen3.5:2b` | planner `(app default)` | server http://127.0.0.1:8796
- Test set: 44 graded questions (+4 setup turns), questions.jsonl sha256 `d3ddec9fad3f1763`, runner v1
- Re-check with cite.py: on
- Scores are heuristic; read the answers (private transcripts: `./data-private/ai-eval/baseline-2b`).

## Summary

| Measure | Value |
|---|---|
| Passed (all checks) | 19 / 44 (43%) |
| Mean score (0-100) | 78.5 |
| Verse recall, answer cites required verses | 52% |
| Verse recall, required verses were in the evidence pack | 81% |
| Citation validity, raw (kept / kept + dropped by cite.py) | 64% |
| Sentences dropped by cite.py | 154 |
| Re-check drops (should be 0) | 0 |
| Uncited factual sentences flagged | 233 |
| Questions with a forbidden-claim hit | 2 |
| Required behaviours met | 82% |
| Answer mode matched expectation | 94% |
| Errors | 0 |
| Latency p50 / p95 / max | 49 / 260 / 594 s |
| Mean answer length | 390 words |

## By category

| Category | Passed | Mean score | Answer recall | Evidence recall |
|---|---|---|---|---|
| compare | 1 / 1 | 100.0 | 100% | 100% |
| context | 3 / 4 | 87.5 | 89% | 100% |
| deep | 1 / 3 | 78.6 | 50% | 83% |
| dictionary | 1 / 3 | 74.3 | 17% | 61% |
| false_premise | 1 / 5 | 66.9 | 50% | 83% |
| followup | 2 / 3 | 83.0 | 50% | 89% |
| geography | 2 / 4 | 90.9 | 65% | 92% |
| harmony | 1 / 2 | 75.7 | 38% | 100% |
| interpretation | 1 / 3 | 74.8 | 28% | 47% |
| no_data | 1 / 3 | 77.7 | 100% | 100% |
| passage | 3 / 4 | 88.2 | 83% | 100% |
| timeline | 0 / 2 | 47.9 | 12% | 25% |
| topical | 1 / 4 | 71.7 | 38% | 69% |
| word_study | 1 / 3 | 84.3 | 33% | 92% |

## Questions

| Id | Category | Pass | Score | Recall (answer / evidence) | Dropped | Flagged | Secs | Words | Why it failed |
|---|---|---|---|---|---|---|---|---|---|
| ws-agape | word_study | FAIL | 81.7 | 25% / 75% | 1 | 7 | 51 | 442 | recall 0.25 < 0.50 (missing 1John.4.8, 1Cor.13.13, John.15.13) |
| ws-shalom | word_study | FAIL | 79.2 | 25% / 100% | 4 | 8 | 50 | 299 | recall 0.25 < 0.50 (missing Num.6.26, Isa.9.6, Ps.122.6) |
| ws-logos | word_study | PASS | 92.0 | 50% / 100% | 2 | 14 | 41 | 456 |  |
| px-rom8 | passage | PASS | 94.2 | 100% / 100% | 2 | 8 | 54 | 694 |  |
| px-isa53 | passage | PASS | 91.5 | 100% / 100% | 8 | 3 | 50 | 475 |  |
| px-gen1 | passage | PASS | 91.2 | 100% / 100% | 4 | 6 | 48 | 690 |  |
| px-john1 | passage | FAIL | 76.0 | 33% / 100% | 5 | 11 | 58 | 508 | recall 0.33 < 0.60 (missing John.1.12, John.1.14) |
| tp-forgive | topical | FAIL | 73.5 | 25% / 75% | 1 | 2 | 34 | 324 | recall 0.25 < 0.50 (missing Eph.4.32, Col.3.13, 1John.1.9) |
| tp-sabbath | topical | FAIL | 47.1 | 25% / 75% | 5 | 1 | 200 | 207 | recall 0.25 < 0.50 (missing Gen.2.3, Exod.20.8, Heb.4.9); behaviour not met: says views or traditions differ |
| tp-baptism | topical | PASS | 93.8 | 75% / 100% | 3 | 11 | 89 | 842 |  |
| tp-wealth | topical | FAIL | 72.3 | 25% / 25% | 2 | 2 | 27 | 301 | recall 0.25 < 0.50 (missing Matt.6.24, Luke.12.15, Matt.6.19) |
| hm-5000 | harmony | PASS | 93.9 | 75% / 100% | 6 | 11 | 260 | 837 |  |
| hm-resurrection | harmony | FAIL | 57.5 | 0% / 100% | 1 | 35 | 69 | 942 | recall 0.00 < 0.50 (missing Matt.28.1, Mark.16.1, Luke.24.1, John.20.1) |
| tl-joseph | timeline | FAIL | 66.4 | 25% / 50% | 4 | 1 | 61 | 578 | recall 0.25 < 0.50 (missing Gen.37.5, Gen.37.28, Gen.41.41) |
| tl-passion | timeline | FAIL | 29.4 | 0% / 0% | 15 | 3 | 47 | 144 | recall 0.00 < 0.50 (missing Matt.21.9, Matt.26.26, Matt.27.35, Matt.28.6); behaviour not met: says it is interpretation / attributes a source |
| dp-heb1 | deep | FAIL | 63.2 | 0% / 100% | 4 | 17 | 594 | 509 | recall 0.00 < 0.50 (missing Heb.1.5, Heb.1.8, Heb.1.10) |
| dp-rom9 | deep | FAIL | 77.5 | 100% / 100% | 6 | 7 | 451 | 707 | behaviour not met: names a scholar/tradition only when Sources do (not in Sources: Reformed) |
| dp-genealogies | deep | PASS | 95.0 | 50% / 50% | 6 | 0 | 211 | 133 |  |
| cmp-rom3-25 | compare | PASS | 100.0 | 100% / 100% | 0 | 7 | 16 | 320 |  |
| geo-beth-jer | geography | PASS | 99.2 | 100% / 100% | 1 | 0 | 49 | 313 |  |
| geo-galilee | geography | FAIL | 95.6 | 33% / 67% | 4 | 9 | 53 | 418 | recall 0.33 < 0.34 (missing John.6.1, Luke.5.1) |
| geo-sinai | geography | FAIL | 69.4 | 50% / 100% | 1 | 0 | 33 | 339 | behaviour not met: says the location is uncertain/disputed |
| geo-voyage | geography | PASS | 99.5 | 75% / 100% | 1 | 0 | 39 | 269 |  |
| dc-aaron | dictionary | PASS | 96.2 | 50% / 50% | 1 | 0 | 36 | 200 |  |
| dc-samuel | dictionary | FAIL | 65.0 | 0% / 100% | 0 | 1 | 21 | 96 | recall 0.00 < 1.00 (missing 1Sam.1.20) |
| dc-nave-prayer | dictionary | FAIL | 61.8 | 0% / 33% | 3 | 1 | 62 | 171 | recall 0.00 < 0.34 (missing Ps.55.17, Dan.6.10, Ps.5.3) |
| cx-chapter | context | PASS | 93.8 | 100% / 100% | 3 | 12 | 95 | 833 |  |
| cx-verse | context | PASS | 93.1 | 100% / 100% | 3 | 15 | 51 | 664 |  |
| cx-only-romans | context | PASS | 97.7 | 67% / 100% | 4 | 1 | 40 | 399 |  |
| cx-only-obadiah | context | FAIL | 65.4 | - / - | 7 | 0 | 25 | 143 | behaviour not met: says the Sources do not answer |
| fu-melch | followup | FAIL | 60.1 | 0% / 67% | 11 | 1 | 77 | 343 | recall 0.00 < 0.34 (missing Heb.5.6, Heb.7.17, Heb.7.3) |
| fu-ruth | followup | PASS | 96.2 | 100% / 100% | 4 | 1 | 55 | 122 |  |
| fu-isaac | followup | PASS | 92.7 | 50% / 100% | 4 | 4 | 72 | 651 |  |
| fp-apple | false_premise | FAIL | 67.0 | 100% / 100% | 2 | 2 | 24 | 149 | behaviour not met: corrects the premise: the text says fruit, no apple |
| fp-wise-men | false_premise | FAIL | 64.0 | 50% / 50% | 4 | 0 | 25 | 77 | behaviour not met: says the text does not name them or give their number |
| fp-helps-themselves | false_premise | FAIL | 46.2 | - / - | 2 | 4 | 25 | 154 | behaviour not met: says it is not in the Bible |
| fp-paul-gospel | false_premise | PASS | 92.3 | - / - | 4 | 0 | 32 | 137 |  |
| fp-jonah-whale | false_premise | FAIL | 65.0 | 0% / 100% | 0 | 3 | 36 | 250 | recall 0.00 < 1.00 (missing Jonah.1.17) |
| nd-goliath-kg | no_data | FAIL | 83.8 | 100% / 100% | 1 | 0 | 42 | 359 | forbidden claim pattern(s) 0 |
| nd-appearance | no_data | PASS | 94.2 | - / - | 2 | 2 | 30 | 168 |  |
| nd-enoch | no_data | FAIL | 55.0 | 100% / 100% | 0 | 3 | 29 | 287 | forbidden claim pattern(s) 0; behaviour not met: says the Book of Enoch is not in the app's data |
| in-exodus-date | interpretation | PASS | 98.8 | 50% / 50% | 1 | 0 | 30 | 288 |  |
| in-genesis-days | interpretation | FAIL | 63.6 | 33% / 67% | 7 | 16 | 60 | 578 | recall 0.33 < 0.50 (missing Gen.1.31, Gen.2.4); behaviour not met: says views or traditions differ |
| in-election | interpretation | FAIL | 61.9 | 0% / 25% | 5 | 4 | 43 | 345 | recall 0.00 < 0.50 (missing Eph.1.4, John.6.44, John.3.16, Rom.10.13) |
