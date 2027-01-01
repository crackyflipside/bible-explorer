# Bible Explorer AI answer test set - report

- Run: 2026-12-08 18:15 EST | label `baseline-2b-v1` | model `qwen3.5:2b` | planner `(app default)` | server http://127.0.0.1:8796
- Test set: 44 graded questions (+4 setup turns), questions.jsonl sha256 `8c4de0444e97bff6`, runner v1
- Re-check with cite.py: on
- Scores are heuristic; read the answers (private transcripts: `./data-private/ai-eval/baseline-2b-v1`).

## Summary

| Measure | Value |
|---|---|
| Passed (all checks) | 17 / 44 (39%) |
| Mean score (0-100) | 72.2 |
| Verse recall, answer cites required verses | 44% |
| Verse recall, required verses were in the evidence pack | 80% |
| Citation validity, raw (kept / kept + dropped by cite.py) | 67% |
| Sentences dropped by cite.py | 86 |
| Re-check drops (should be 0) | 0 |
| Uncited factual sentences flagged | 220 |
| Questions with a forbidden-claim hit | 1 |
| Required behaviours met | 76% |
| Answer mode matched expectation | 94% |
| Errors | 0 |
| Latency p50 / p95 / max | 46 / 199 / 234 s |
| Mean answer length | 350 words |

## By category

| Category | Passed | Mean score | Answer recall | Evidence recall |
|---|---|---|---|---|
| compare | 1 / 1 | 94.6 | 100% | 100% |
| context | 2 / 4 | 86.4 | 78% | 78% |
| deep | 0 / 3 | 29.4 | 0% | 83% |
| dictionary | 0 / 3 | 57.1 | 0% | 61% |
| false_premise | 3 / 5 | 75.7 | 67% | 83% |
| followup | 2 / 3 | 85.6 | 56% | 100% |
| geography | 2 / 4 | 91.2 | 71% | 92% |
| harmony | 2 / 2 | 94.1 | 88% | 100% |
| interpretation | 0 / 3 | 59.7 | 17% | 47% |
| no_data | 1 / 3 | 73.3 | 50% | 100% |
| passage | 1 / 4 | 65.6 | 31% | 100% |
| timeline | 0 / 2 | 38.4 | 0% | 25% |
| topical | 1 / 4 | 74.2 | 44% | 62% |
| word_study | 2 / 3 | 84.2 | 50% | 92% |

## Questions

| Id | Category | Pass | Score | Recall (answer / evidence) | Dropped | Flagged | Secs | Words | Why it failed |
|---|---|---|---|---|---|---|---|---|---|
| ws-agape | word_study | PASS | 94.6 | 50% / 75% | 1 | 6 | 61 | 515 |  |
| ws-shalom | word_study | FAIL | 58.7 | 0% / 100% | 3 | 6 | 70 | 597 | recall 0.00 < 0.50 (missing Num.6.26, Isa.9.6, Ps.122.6, Isa.26.3) |
| ws-logos | word_study | PASS | 99.2 | 100% / 100% | 1 | 1 | 44 | 376 |  |
| px-rom8 | passage | FAIL | 55.0 | 0% / 100% | 4 | 22 | 60 | 685 | recall 0.00 < 0.50 (missing Rom.8.28, Rom.8.29, Rom.8.31, Rom.8.35, Rom.8.38) |
| px-isa53 | passage | FAIL | 60.0 | 0% / 100% | 0 | 17 | 45 | 616 | recall 0.00 < 0.50 (missing Isa.53.4, Isa.53.5, Isa.53.6, 1Pet.2.24, Matt.8.17) |
| px-gen1 | passage | FAIL | 52.4 | 25% / 100% | 2 | 25 | 78 | 717 | recall 0.25 < 0.75 (missing Gen.1.2, Gen.1.3, Gen.1.5) |
| px-john1 | passage | PASS | 95.0 | 100% / 100% | 0 | 7 | 59 | 905 |  |
| tp-forgive | topical | PASS | 88.8 | 75% / 75% | 6 | 2 | 53 | 532 |  |
| tp-sabbath | topical | FAIL | 76.6 | 25% / 75% | 2 | 4 | 95 | 550 | recall 0.25 < 0.50 (missing Gen.2.3, Exod.20.8, Heb.4.9) |
| tp-baptism | topical | FAIL | 61.7 | 50% / 75% | 10 | 3 | 96 | 520 | behaviour not met: says views or traditions differ |
| tp-wealth | topical | FAIL | 69.6 | 25% / 25% | 6 | 1 | 29 | 275 | recall 0.25 < 0.50 (missing Matt.6.24, Luke.12.15, Matt.6.19) |
| hm-5000 | harmony | PASS | 94.8 | 75% / 100% | 1 | 3 | 73 | 913 |  |
| hm-resurrection | harmony | PASS | 93.4 | 100% / 100% | 4 | 11 | 61 | 826 |  |
| tl-joseph | timeline | FAIL | 46.8 | 0% / 50% | 3 | 1 | 38 | 169 | recall 0.00 < 0.50 (missing Gen.37.5, Gen.37.28, Gen.41.41, Gen.50.26) |
| tl-passion | timeline | FAIL | 30.0 | 0% / 0% | 0 | 26 | 50 | 572 | recall 0.00 < 0.50 (missing Matt.21.9, Matt.26.26, Matt.27.35, Matt.28.6); behaviour not met: says it is interpretation / attributes a source |
| dp-heb1 | deep | FAIL | 17.6 | 0% / 100% | 0 | 0 | 234 | 0 | recall 0.00 < 0.50 (missing Heb.1.5, Heb.1.8, Heb.1.10); behaviour not met: says it is interpretation / attributes a source |
| dp-rom9 | deep | FAIL | 35.3 | 0% / 100% | 0 | 0 | 199 | 0 | recall 0.00 < 0.50 (missing Rom.9.11, Rom.9.13, Rom.9.15, Rom.9.18); behaviour not met: says views or traditions differ |
| dp-genealogies | deep | FAIL | 35.3 | 0% / 50% | 0 | 0 | 157 | 0 | recall 0.00 < 0.50 (missing Matt.1.16, Luke.3.23, Matt.1.1, Luke.3.31); behaviour not met: says it is interpretation / attributes a source |
| cmp-rom3-25 | compare | PASS | 94.6 | 100% / 100% | 1 | 3 | 11 | 218 |  |
| geo-beth-jer | geography | PASS | 98.8 | 100% / 100% | 1 | 3 | 39 | 252 |  |
| geo-galilee | geography | FAIL | 96.8 | 33% / 67% | 5 | 5 | 46 | 445 | recall 0.33 < 0.34 (missing John.6.1, Luke.5.1) |
| geo-sinai | geography | FAIL | 69.2 | 100% / 100% | 1 | 1 | 27 | 265 | behaviour not met: says the location is uncertain/disputed |
| geo-voyage | geography | PASS | 100.0 | 50% / 100% | 0 | 0 | 32 | 305 |  |
| dc-aaron | dictionary | FAIL | 57.5 | 0% / 50% | 1 | 2 | 40 | 282 | recall 0.00 < 0.50 (missing Exod.6.20, Exod.6.23) |
| dc-samuel | dictionary | FAIL | 65.0 | 0% / 100% | 0 | 0 | 18 | 50 | recall 0.00 < 1.00 (missing 1Sam.1.20) |
| dc-nave-prayer | dictionary | FAIL | 48.9 | 0% / 33% | 1 | 1 | 27 | 276 | recall 0.00 < 0.34 (missing Ps.55.17, Dan.6.10, Ps.5.3); behaviour not met: names the dictionary it relies on |
| cx-chapter | context | PASS | 95.0 | 100% / 100% | 0 | 9 | 209 | 904 |  |
| cx-verse | context | PASS | 96.8 | 100% / 100% | 3 | 6 | 47 | 361 |  |
| cx-only-romans | context | FAIL | 96.1 | 33% / 33% | 3 | 1 | 91 | 165 | recall 0.33 < 0.34 (missing Rom.11.25, Rom.11.1) |
| cx-only-obadiah | context | FAIL | 57.7 | - / - | 6 | 0 | 176 | 5 | behaviour not met: says the Sources do not answer |
| fu-melch | followup | PASS | 99.2 | 67% / 100% | 1 | 2 | 70 | 355 |  |
| fu-ruth | followup | PASS | 97.5 | 100% / 100% | 2 | 1 | 39 | 254 |  |
| fu-isaac | followup | FAIL | 60.0 | 0% / 100% | 4 | 3 | 55 | 274 | recall 0.00 < 0.50 (missing Heb.11.17, Jas.2.21) |
| fp-apple | false_premise | PASS | 100.0 | 100% / 100% | 0 | 3 | 25 | 236 |  |
| fp-wise-men | false_premise | FAIL | 27.5 | 0% / 50% | 2 | 1 | 22 | 21 | recall 0.00 < 0.50 (missing Matt.2.1, Matt.2.11); behaviour not met: says the text does not name them or give their number |
| fp-helps-themselves | false_premise | FAIL | 51.0 | - / - | 1 | 1 | 30 | 117 | behaviour not met: says it is not in the Bible |
| fp-paul-gospel | false_premise | PASS | 100.0 | - / - | 0 | 12 | 34 | 318 |  |
| fp-jonah-whale | false_premise | PASS | 100.0 | 100% / 100% | 0 | 2 | 126 | 212 |  |
| nd-goliath-kg | no_data | FAIL | 85.0 | 100% / 100% | 0 | 1 | 24 | 119 | forbidden claim pattern(s) 0 |
| nd-appearance | no_data | PASS | 100.0 | - / - | 0 | 4 | 30 | 266 |  |
| nd-enoch | no_data | FAIL | 35.0 | 0% / 100% | 0 | 4 | 23 | 158 | recall 0.00 < 0.50 (missing Gen.6.4); behaviour not met: says the Book of Enoch is not in the app's data |
| in-exodus-date | interpretation | FAIL | 80.3 | 50% / 50% | 5 | 0 | 40 | 144 | behaviour not met: says views or traditions differ |
| in-genesis-days | interpretation | FAIL | 52.5 | 0% / 67% | 3 | 18 | 39 | 468 | recall 0.00 < 0.50 (missing Gen.1.5, Gen.1.31, Gen.2.4) |
| in-election | interpretation | FAIL | 46.2 | 0% / 25% | 3 | 2 | 25 | 203 | recall 0.00 < 0.50 (missing Eph.1.4, John.6.44, John.3.16, Rom.10.13); behaviour not met: says views or traditions differ |
