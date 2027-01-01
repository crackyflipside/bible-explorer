# Link spot-checks (the build assistant, 2026-12-08)

Method: seeded random samples (scripts `ontology/wiki/spotcheck.py`, `ontology/ref/spotcheck.py`), each link compared with the live article summary or the dictionary entry text, judged by hand. After each round the rule that caused an error was fixed and the build re-run.

## Wikipedia links
- Round 1 (seed 20261208, 40 links): 37 correct; 3 pointed at "List of minor biblical places" or a disambiguation page (Arah, Ziz, Baalah). Fix: every target is now checked against the live API and dropped when it is a list, disambiguation or missing page (183 dropped).
- Round 2 (seed 77, 40 links): 39 correct; 1 doubtful (place:pai linked to the kingdom of Edom). Rejected by hand.
- Review of all automatic person/place/group/event matches by hand before the rounds: about 40 wrong or risky matches were rejected or replaced, e.g. Judah (place) -> a person, Uriah the Hittite -> "Uriah (prophet)", Midian/Timnah/Ziph people -> places, "Romans" -> the chapter, "Magi" -> Zoroastrian priests, Simon the Tanner -> a Coptic saint, Ariel -> an Israeli settlement. Guessed occupation suffixes ("(prophet)", "(apostle)") are no longer used by the matcher.
- Namesake rule: a name shared by several ontology entries, or carrying a qualifier, is never matched by its bare name; only the hand-checked list (`ontology/wiki/curated_src.py`) may link the most-mentioned namesake, after checking dates and relations (Herods, Marys, Jameses, Antioch of Syria vs Pisidia, Caesarea Maritima vs Philippi, Zechariahs left unlinked).

## Dictionary entry links
- Rounds with seeds 11, 23, 31, 41 (40 links each, all dictionaries). Errors found and the rule added for each:
  Easton "Queen" and ISBE "Wife" -> reject list; Hitchcock "Noah (Zelophehad's daughter)" -> skip homograph entries; Nave "Zidon" (a "See SIDON" redirect) -> skip redirect entries;
  Torrey "Ephod" (the garment) -> no Person links from Torrey topics; Torrey "Sin"/"Pillars" -> Place links from Torrey only for places with 30+ mentions;
  Smith "Harim" (a priest) -> exact label match now respects the entry's person/place cue; Nave "Reuben" -> person/place cue now also used for Nave;
  Hitchcock "Carmi"/"Eliab" -> a name meaning is never linked through an alternate name; many alias matches (Jupiter, Mercurius, Sargon, Sun, Son, Word...) -> rejected.
- The "several namesakes" rule (link the most-mentioned one) now needs 20+ verses and 5x the runner-up; such links carry confidence 0.55 and say so.
- Final round (seed 41): 40 links, 1 wrong (Nave Reuben, fixed afterwards), 39 correct.
- Alias-based links (confidence 0.6) are shown in the reader with the note "matched an alternate name".

## Themes and groups (final pass)
- 43 of 50 themes and 48 of 55 groups now link to a Wikipedia concept/people article, hand-chosen and verified against the live API (themes are marked confidence 0.6, "related concept article"; broad groups such as Egyptians -> Ancient Egypt are 0.7).
- Two catches: "Ammonites" resolved to the extinct cephalopod subclass (fixed to the kingdom "Ammon"); "Wrath of God" and "Glory (religion)" were disambiguation pages (replaced / dropped).
- Final counts: {'Event': 118, 'Group': 48, 'Person': 369, 'Place': 912, 'Theme': 43} = 1490 links, all verified as real, non-list, non-disambiguation pages (tests/test_ref.py checks this).
- Final theme/group round (seed 5, 14 themes + 14 groups, judged by hand against the titles, all checked as real non-disambiguation pages): 28/28 acceptable; themes are "related concept" links (confidence 0.6), e.g. Atonement -> Korban, Wrath -> Divine retribution.
