# Blind manual precision sample (rule layer, private note mentions) – 2026-12-08
Seeded random sample (seed 20261208) of `mentions` edges (study note -> person/place) judged by Grok against the note's verse range. Refs and ids only.

conf 0.85 (unique candidate in range), 20 items: 18 correct, 2 wrong
- wrong: Judg.1.2 "Jesus" -> person:joshua-1727 (Theographic lists "Jesus" as a KJV alias of Joshua) - FIXED after the sample: "Jesus" now always resolves to person:jesus-christ
- doubtful: Mark.6.13 "James" -> person:james-brother-of-jesus (chapter window includes Mark 6:3; the note may mean James son of Zebedee)
conf 0.6 (best of several candidates), 20 items: 16 correct, 4 wrong
- wrong: 2Sam.24.9 "Judah" -> person:judah-patriarch (means the tribe/territory); Num.32.16 "Gad" -> person:gad-1262 (means the tribe);
  doubtful: Jer.35.3 "Jeremiah" -> the prophet (verse names another Jeremiah); 2Kgs.8.16 "Jehoram" -> person:joram-804 (two kings of that name in the verse)
Estimated precision: 0.85-tier ~90%, 0.6-tier ~80%. Tribe-vs-patriarch confusion is the main error; tribes are not yet separate Group objects for every tribe.
