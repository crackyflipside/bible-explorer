# BE-10 summary spot-check — bulk pass (fresh 40)

Date: 2026-12-08 (ET). Sample: seed 1210, file `summ/spot40.json`. 26 hand-written (Grok) summaries and 14 automatic (extractive) rows drawn at random from the final `data/summaries.sqlite` (4,031 entities: 216 hand-written, 3,815 automatic).

## Result in one line
0 errors in the stored data (`summ_load.py check`: 0 unattributed sentences, 0 bad verses, 0 bad tags, every entity has a linked entry). The 26 hand-written samples passed three extra mechanical checks and a reading by me; the 14 automatic rows showed one real defect (fixed) and a known thin-data pattern.

## 26 hand-written summaries (grok_summary)
Sampled: Hebron, Naomi, Babylonia, Silas, Paul, Abraham, Megiddo, Arpad, Samuel, Ar, Damascus, Nineveh, Pharez, Zerubbabel, Thomas, Brook of Egypt, Baasha, Sennacherib, Hormah, Kareah, Adullam, Samson, Kohath, Heshbon, Caesarea, Rehoboam. Many cite the new sources (Tyndale, Catholic Encyclopedia, Schaff, American Tract Society).
Mechanical checks, all clean:
1. Every cited verse (123 in the sample) is present, at chapter:verse level, in the text of the linked entries the summary is built from (0 unmatched).
2. Every number in the prose (miles, years, counts) appears in those entries (0 missing).
3. Every capitalised name appears in those entries (0 missing, except the subject's own name for Kareah).
By hand: source disagreements are attributed, not merged (e.g. Memphis 9/12/15 miles; Ner as grandfather vs brother of Kish; Sennacherib reign dates; Ham youngest vs second son). Interpretive lines are labelled as the source's own (ISBE's inference on Martha, Tyndale on Naboth, Schaff's characterization of Thomas).
Defects found and fixed while writing (before this sample): 7 first sentences rejected by the loader for a missing (Tag); 1 sentence split by a "?" in a date range. None remain.
Caveat the user should know: these rest on 19th- and early-20th-century dictionaries (ISBE 1915, Easton 1897, Smith 1863, Schaff 1880s, American Tract Society 1859, Catholic Encyclopedia 1907-14) and on Tyndale's 2011 dictionary (CC BY-SA 4.0, credited in the tab footer and the source list). Where they disagree on identifications and dates, the summary says so.

## 14 automatic rows (extractive_lead)
All sentences are verbatim from the linked entries and tagged. Patterns found:
1. DEFECT, fixed: ISBE entries that open with manuscript-variant apparatus ("Codex Vaticanus Rhapheis ...", seen on Rezeph) leaked into the lead. about 45 stored rows mentioned "Codex Vaticanus/Alexandrinus"; `lead_sentences` now skips such sentences, regenerated; 9 rows still contain the phrase inside a longer sentence (harmless, noted).
2. 4 of 14 samples are Hitchcock-only ("gives the meaning of the name but no further description"). Honest but thin; these are the long tail the next Grok pass should not spend effort on.
3. ISBE "See X" entries are reported as cross-references (Haniel, Methusael) — correct.
4. Duplicate-name suffixes (person:gera-1301, hilkiah-1527) are separate people with only the name meaning on file; shown as such.

## Source-link problems found (for BE-9, in `entry_link`)
place:ammon (Catholic Encyclopedia Ammon is the Egyptian deity), place:judah (ISBE Judah is the patriarch), place:gad (idol, tribe and person mixed), person:timotheus (Maccabean leader mixed with Timothy), person:lot (casting-lots entries linked; the summary says so), place:caesarea (CE entry is the Cappadocian city; the summary says so), person:noah (Smith/Schaff Noah daughter of Zelophehad; the summary says so), place:issachar (American Tract Society entry is the person), place:asher (several different uses). Also an `entry_ref` bare-number issue (Easton Capernaum "15" mapped to Gen.1.15).

## Coverage honesty
216 of the planned 300 top entities are written; the other 84 top-list entries (67 still to write, 17 thin) plus the long tail are in `summ/skipped.txt` for after the usage reset. They show the automatic opening lines plus the dictionary tabs.

---
# Earlier pilot-size check (kept for history)


Date: 2026-12-08. This is a pilot-sized check (9 hand-written + 31 extractive = 40 rows). Redo a fresh 40 after the full run.

## 9 hand-written summaries (Grok, method grok_summary)
Automated: every sentence has a (Tag); every tag has a linked entry; every verse exists in bible.sqlite; 0 errors, 0 warnings.
By hand: each quoted phrase was found verbatim in the cited entry, and each claim was read against the entry text.
Entities: Capernaum, Aaron, God, Jesus Christ, Jerusalem, Egypt, Moses, Abraham, David.
Findings fixed during the pilot: a verse (Genesis 17:1) placed on the wrong claim in the God summary (removed); the Aaron "spokesman" sentence reworded to what Easton and Smith both say. No remaining errors found.
Source disagreements are attributed (Capernaum site: Tell Hum vs Khan Minyeh; Aaron name meaning).

## 31 extractive samples (seed 10, ontology/ref/summ/spotcheck_sample.json)
Automated: all sentences verbatim from the entries, tagged.
By hand, patterns found:
1. ISBE pronunciation preambles leaked into the lead ("ka-per'-na-um (...):"). Fixed with strip_pron (paren-depth scan, and a rule for a first line that ends in a colon). Re-run: 0 errors. Still imperfect on tiny ISBE entries that are only a pronunciation line (e.g. Hakupha shows "ha-ku'-fa (chaqupha' "incitement")").
2. 12 of 31 samples are Hitchcock-only. Those are thin by nature: they state the name meaning, which is also shown in the meaning field.
3. Nave leads read as "verse groups ... under topics such as ..." rather than a description. Accurate but not informative.
4. Azekah: lead sentence from Easton is a bare gloss ("Dug over, a town ...") - accurate, fine.
No wrong claims found. Extractive rows are labelled in the UI as automatically assembled opening lines.

## Data issue found (not mine)
entry_ref in reference.sqlite sometimes holds a bare number as a verse (e.g. Easton Capernaum "15" -> Gen.1.15). Summaries avoid it, because verses come from the written text and are checked.
