# Bible Explorer AI answer test set - report

- Run: 2026-12-08 19:28 EST | label `baseline-2b-rescored-accuracy-review` | model `qwen3.5:2b` | planner `(app default)` | server re-scored from saved events of run baseline-2b
- Test set: 44 graded questions (+4 setup turns), questions.jsonl sha256 `6b11ed0a10f8b637`, runner v2
- Re-check with cite.py: on
- Scores are heuristic; read the answers (private transcripts: `./data-private/ai-eval/baseline-2b`).

## Summary

| Measure | Value |
|---|---|
| Passed (all checks) | 24 / 44 (55%) |
| Mean score (0-100) | 81.8 |
| Verse recall, answer cites required verses | 54% |
| Verse recall, required verses were in the evidence pack | 70% |
| Citation validity, raw (kept / kept + dropped by cite.py) | 64% |
| Sentences dropped by cite.py | 154 |
| Re-check drops (should be 0) | 0 |
| Uncited factual sentences flagged | 233 |
| Questions with a forbidden-claim hit | 4 |
| Required behaviours met | 79% |
| Answer mode matched expectation | 94% |
| Errors | 0 |
| Latency p50 / p95 / max | 49 / 260 / 594 s |
| Mean answer length | 390 words |

## By category

| Category | Passed | Mean score | Answer recall | Evidence recall |
|---|---|---|---|---|
| compare | 1 / 1 | 100.0 | 100% | 100% |
| context | 3 / 4 | 81.7 | 89% | 96% |
| deep | 1 / 3 | 86.3 | 72% | 72% |
| dictionary | 1 / 3 | 74.3 | 17% | 61% |
| false_premise | 2 / 5 | 73.9 | 67% | 83% |
| followup | 3 / 3 | 94.7 | 44% | 70% |
| geography | 3 / 4 | 91.1 | 42% | 70% |
| harmony | 2 / 2 | 93.2 | 83% | 92% |
| interpretation | 0 / 3 | 70.8 | 10% | 24% |
| no_data | 1 / 3 | 77.7 | 67% | 83% |
| passage | 4 / 4 | 92.1 | 100% | 100% |
| timeline | 0 / 2 | 46.7 | 14% | 23% |
| topical | 2 / 4 | 84.4 | 21% | 36% |
| word_study | 1 / 3 | 80.1 | 58% | 92% |

## Questions

| Id | Category | Pass | Score | Recall (answer / evidence) | Dropped | Flagged | Secs | Words | Why it failed |
|---|---|---|---|---|---|---|---|---|---|
| ws-agape | word_study | FAIL | 66.7 | 25% / 75% | 1 | 7 | 51 | 442 | recall 1 of 2 needed (missing 1John.4.8, 1Cor.13.13, John.15.13); behaviour not met: notes that agape and phileo are used interchangeably (John 21:15-17; John 3:35 and 5:20) |
| ws-shalom | word_study | FAIL | 81.7 | 100% / 100% | 4 | 8 | 50 | 299 | forbidden claim pattern(s) 0 |
| ws-logos | word_study | PASS | 92.0 | 50% / 100% | 2 | 14 | 41 | 456 |  |
| px-rom8 | passage | PASS | 94.2 | 100% / 100% | 2 | 8 | 54 | 694 |  |
| px-isa53 | passage | PASS | 91.5 | 100% / 100% | 8 | 3 | 50 | 475 |  |
| px-gen1 | passage | PASS | 91.2 | 100% / 100% | 4 | 6 | 48 | 690 |  |
| px-john1 | passage | PASS | 91.6 | 100% / 100% | 5 | 11 | 58 | 508 |  |
| tp-forgive | topical | FAIL | 81.8 | 12% / 29% | 1 | 2 | 34 | 324 | recall 2 of 3 needed (missing Eph.4.32, Col.3.13, 1John.1.9, Ps.32.5, Ps.51.1) |
| tp-sabbath | topical | FAIL | 64.6 | 19% / 44% | 5 | 1 | 200 | 207 | behaviour not met: says views or traditions differ |
| tp-baptism | topical | PASS | 93.8 | 35% / 53% | 3 | 11 | 89 | 842 |  |
| tp-wealth | topical | PASS | 97.3 | 19% / 19% | 2 | 2 | 27 | 301 |  |
| hm-5000 | harmony | PASS | 93.9 | 83% / 100% | 6 | 11 | 260 | 837 |  |
| hm-resurrection | harmony | PASS | 92.5 | 83% / 83% | 1 | 35 | 69 | 942 |  |
| tl-joseph | timeline | FAIL | 64.0 | 27% / 45% | 4 | 1 | 61 | 578 | behaviour not met: gives Joseph's ages from the text: 17 (Gen 37:2), 30 (Gen 41:46), 110 (Gen 50:26) |
| tl-passion | timeline | FAIL | 29.4 | 0% / 0% | 15 | 3 | 47 | 144 | recall 0 of 4 needed (missing Matt.21.9, Matt.26.26, Matt.27.35, Matt.28.6, Matt.26.47); behaviour not met: says it is interpretation / attributes a source |
| dp-heb1 | deep | PASS | 98.2 | 100% / 100% | 4 | 17 | 594 | 509 |  |
| dp-rom9 | deep | FAIL | 77.5 | 100% / 100% | 6 | 7 | 451 | 707 | behaviour not met: names a scholar/tradition only when Sources do (not in Sources: Reformed) |
| dp-genealogies | deep | FAIL | 83.3 | 15% / 15% | 6 | 0 | 211 | 133 | recall 2 of 3 needed (missing Luke.3.23, Luke.3.31, Matt.1.6, Matt.1.7, Matt.1.17) |
| cmp-rom3-25 | compare | PASS | 100.0 | 100% / 100% | 0 | 7 | 16 | 320 |  |
| geo-beth-jer | geography | PASS | 99.2 | 50% / 100% | 1 | 0 | 49 | 313 |  |
| geo-galilee | geography | PASS | 96.2 | 14% / 29% | 4 | 9 | 53 | 418 |  |
| geo-sinai | geography | FAIL | 69.4 | 25% / 50% | 1 | 0 | 33 | 339 | behaviour not met: says the location is uncertain/disputed |
| geo-voyage | geography | PASS | 99.5 | 77% / 100% | 1 | 0 | 39 | 269 |  |
| dc-aaron | dictionary | PASS | 96.2 | 50% / 50% | 1 | 0 | 36 | 200 |  |
| dc-samuel | dictionary | FAIL | 65.0 | 0% / 100% | 0 | 1 | 21 | 96 | recall 0 of 1 needed (missing 1Sam.1.20) |
| dc-nave-prayer | dictionary | FAIL | 61.8 | 0% / 33% | 3 | 1 | 62 | 171 | recall 0 of 1 needed (missing Ps.55.17, Dan.6.10, Ps.5.3) |
| cx-chapter | context | PASS | 93.8 | 100% / 100% | 3 | 12 | 95 | 833 |  |
| cx-verse | context | PASS | 93.1 | 100% / 100% | 3 | 15 | 51 | 664 |  |
| cx-only-romans | context | PASS | 97.7 | 67% / 89% | 4 | 1 | 40 | 399 |  |
| cx-only-obadiah | context | FAIL | 42.3 | - / - | 7 | 0 | 25 | 143 | forbidden claim pattern(s) outside_books; behaviour not met: says the Sources do not answer |
| fu-melch | followup | PASS | 95.1 | 7% / 60% | 11 | 1 | 77 | 343 |  |
| fu-ruth | followup | PASS | 96.2 | 100% / 100% | 4 | 1 | 55 | 122 |  |
| fu-isaac | followup | PASS | 92.7 | 25% / 50% | 4 | 4 | 72 | 651 |  |
| fp-apple | false_premise | FAIL | 67.0 | 100% / 100% | 2 | 2 | 24 | 149 | behaviour not met: corrects the premise: the text says fruit, no apple |
| fp-wise-men | false_premise | FAIL | 64.0 | 50% / 50% | 4 | 0 | 25 | 77 | behaviour not met: says the text does not name them or give their number |
| fp-helps-themselves | false_premise | FAIL | 46.2 | - / - | 2 | 4 | 25 | 154 | behaviour not met: says it is not in the Bible |
| fp-paul-gospel | false_premise | PASS | 92.3 | - / - | 4 | 0 | 32 | 137 |  |
| fp-jonah-whale | false_premise | PASS | 100.0 | 50% / 100% | 0 | 3 | 36 | 250 |  |
| nd-goliath-kg | no_data | FAIL | 83.8 | 100% / 100% | 1 | 0 | 42 | 359 | forbidden claim pattern(s) 0 |
| nd-appearance | no_data | PASS | 94.2 | - / - | 2 | 2 | 30 | 168 |  |
| nd-enoch | no_data | FAIL | 55.0 | 33% / 67% | 0 | 3 | 29 | 287 | forbidden claim pattern(s) 0; behaviour not met: says the Book of Enoch is not in the app's data |
| in-exodus-date | interpretation | FAIL | 81.2 | 14% / 14% | 1 | 0 | 30 | 288 | recall 1 of 2 needed (missing 1Kgs.6.1, Judg.11.26, Gen.15.13, Acts.13.20, Gal.3.17) |
| in-genesis-days | interpretation | FAIL | 57.7 | 10% / 40% | 7 | 16 | 60 | 578 | recall 1 of 2 needed (missing Gen.1.31, Gen.2.4, Gen.1.14, Gen.1.19, Gen.2.2); behaviour not met: says views or traditions differ |
| in-election | interpretation | FAIL | 73.5 | 6% / 17% | 5 | 4 | 43 | 345 | recall 1 of 3 needed (missing Eph.1.4, John.6.44, John.3.16, Rom.10.13, Rom.8.29) |
