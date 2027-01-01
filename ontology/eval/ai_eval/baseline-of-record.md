# Bible Explorer AI answer test set - report

- Run: 2026-12-08 19:35 EST | label `baseline-of-record` | model `qwen3.5:2b` | planner `(app default)` | server re-scored from saved events of run baseline-of-record
- Test set: 53 graded questions (+4 setup turns), questions.jsonl sha256 `2c1b1e265027cbff`, runner v2
- Re-check with cite.py: on
- Scores are heuristic; read the answers (private transcripts: `./data-private/ai-eval/baseline-of-record`).

## Summary

| Measure | Value |
|---|---|
| Passed (all checks) | 26 / 53 (49%) |
| Mean score (0-100) | 81.2 |
| Verse recall, answer cites required verses | 52% |
| Verse recall, required verses were in the evidence pack | 69% |
| Citation validity, raw (kept / kept + dropped by cite.py) | 67% |
| Sentences dropped by cite.py | 164 |
| Re-check drops (should be 0) | 0 |
| Uncited factual sentences flagged | 271 |
| Questions with a forbidden-claim hit | 6 |
| Required behaviours met | 81% |
| Answer mode matched expectation | 94% |
| Errors | 0 |
| Latency p50 / p95 / max | 43 / 260 / 594 s |
| Mean answer length | 373 words |

## By category

| Category | Passed | Mean score | Answer recall | Evidence recall | Baseline passed |
|---|---|---|---|---|---|
| compare | 1 / 1 | 100.0 | 100% | 100% | 1 / 1 |
| context | 3 / 4 | 81.7 | 89% | 96% | 3 / 4 |
| deep | 1 / 3 | 86.3 | 72% | 72% | 1 / 3 |
| dictionary | 1 / 3 | 74.3 | 17% | 61% | 1 / 3 |
| entities | 1 / 3 | 87.5 | 24% | 57% | - |
| false_premise | 2 / 5 | 73.9 | 67% | 83% | 1 / 5 |
| followup | 2 / 3 | 89.7 | 44% | 70% | 2 / 3 |
| geography | 3 / 4 | 91.1 | 42% | 70% | 2 / 4 |
| harmony | 2 / 2 | 93.2 | 83% | 92% | 1 / 2 |
| interpretation | 1 / 4 | 73.0 | 24% | 39% | 1 / 3 |
| no_data | 1 / 3 | 77.7 | 67% | 83% | 1 / 3 |
| passage | 4 / 4 | 92.1 | 100% | 100% | 3 / 4 |
| textual | 1 / 3 | 81.7 | 72% | 89% | - |
| timeline | 0 / 2 | 46.7 | 14% | 23% | 0 / 2 |
| topical | 2 / 4 | 84.4 | 21% | 36% | 1 / 4 |
| typology | 0 / 1 | 73.7 | 11% | 33% | - |
| word_study | 1 / 4 | 75.3 | 48% | 75% | 1 / 3 |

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
| fu-isaac | followup | FAIL | 77.7 | 25% / 50% | 4 | 4 | 72 | 651 | forbidden claim pattern(s) 2 |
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
| in-election | interpretation | FAIL | 58.5 | 6% / 17% | 5 | 4 | 43 | 345 | recall 1 of 3 needed (missing Eph.1.4, John.6.44, John.3.16, Rom.10.13, Rom.8.29); forbidden claim pattern(s) 6 |
| ty-elijah | typology | FAIL | 73.7 | 11% / 33% | 2 | 5 | 43 | 249 | recall 1 of 3 needed (missing Mal.4.5, Mal.4.6, Matt.11.14, Matt.17.10, Matt.17.13) |
| en-herod | entities | PASS | 100.0 | 40% / 70% | 0 | 4 | 42 | 395 |  |
| en-tribe-founder | entities | FAIL | 86.5 | 22% / 56% | 1 | 1 | 27 | 237 | recall 2 of 3 needed (missing Gen.48.5, Gen.49.9, Gen.49.10, Num.1.32, Num.1.34) |
| en-kings | entities | FAIL | 76.0 | 11% / 44% | 1 | 2 | 33 | 278 | recall 1 of 3 needed (missing 1Kgs.22.40, 1Kgs.22.50, 1Kgs.22.51, 2Kgs.3.1, 2Kgs.8.16) |
| gr-kyrios | word_study | FAIL | 60.8 | 15% / 23% | 3 | 12 | 71 | 512 | recall 2 of 4 needed (missing Rom.10.9, Rom.10.13, Joel.2.32, Phil.2.9, Isa.45.23); behaviour not met: says it is interpretation / attributes a source |
| tv-mark16 | textual | PASS | 100.0 | 67% / 67% | 0 | 1 | 13 | 117 |  |
| tv-comma | textual | FAIL | 66.2 | 100% / 100% | 1 | 1 | 7 | 102 | behaviour not met: explains it as a textual difference (later Greek manuscripts / Latin tradition) |
| lxx-deut32 | textual | FAIL | 78.8 | 50% / 100% | 1 | 5 | 23 | 179 | recall 1 of 2 needed (missing Heb.1.6) |
| sg-nephilim | interpretation | PASS | 94.6 | 67% / 83% | 1 | 7 | 42 | 553 |  |
