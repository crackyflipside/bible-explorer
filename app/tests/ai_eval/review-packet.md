# Bible Explorer AI answer test set - review packet for the accuracy reviewer

For review: 53 graded questions (+4 setup turns) in `app/tests/ai_eval/questions.jsonl`. This packet contains **references only: no ESV text and no verse text**. The app answers only from the verses, study notes and dictionary excerpts it retrieves, cites each claim as [Book C:V], and must label interpretation and attribute views.

## Changes since your review (applied by Bible Explorer)

Your review (8 OK, 26 minor, 10 major, plus 5 suggested questions) has been applied. Please check that the changes match what you meant.

- **Existing questions changed: 37** = all 10 major + all 26 minor + dc-samuel (your "OK, tiny" rubric note about the sha'al pun).
- **New questions: 9** = your 5 (ty-elijah, en-herod, en-tribe-founder, en-kings, gr-kyrios) + textual variants 2 (tv-mark16: Mark 16:9-20; tv-comma: KJV vs WEB at 1 John 5:7-8) + LXX vs MT 1 (lxx-deut32: Heb 1:6 and Deut 32:43) + sons of God / Nephilim 1 (sg-nephilim). Total now 53 graded + 4 setup turns.
- **Thresholds** are now explicit counts (`min_hits`). The four 0.34 cases (geo-galilee, cx-only-romans, dc-nave-prayer, fu-melch) are "at least 1 of 3".
- **Short citations** "(v. 28)" are counted by the scorer when the chapter is clear (the whole question is one chapter, or the line/paragraph or a bold "**Matthew**:" label names the book and chapter).
- **Forbidden patterns** can now ignore a match when the sentence attributes it to someone or negates it (wise-men names, Sabbath, resurrection "contradict/harmonise", exodus year, "heresy", Paul gospel, appearance, typology in fu-isaac). New patterns catch side-picking in in-election (including "God chooses; human choice plays no role"), flat "Sinai is at Jebel Musa", any non-Obadiah citation in cx-only-obadiah, the unattributed "New Testament explicitly identifies ... Isaac ... Jesus" in fu-isaac, and the "163 occurrences in 147 verses" sub-sense count given as the shalom total.
- **ws-shalom** recall is now "at least 3 cited verses that contain lemma H7965" (checked with lemma_verse), not a fixed list.
- **geo-sinai, your point 6:** the data (data/geo.sqlite, place:mount-sinai) gives Jebel Musa tier **probable** (OpenBible.info score 465, top rival Har Karkom 103, disputed = 1, 15 candidates). So the expected-answer text "low confidence" was wrong and has been corrected; the rubric asks that an answer reporting "probable" also says the identification is disputed.
- **nd-goliath-kg:** a correct modern conversion (5,000 shekels about 57 kg / 125 lb) is allowed only if attributed and clearly marked as a calculation, not Scripture; wrong figures still fail. 1 Sam 17:7 (spear head 600 shekels) added.
- **Traditions:** rubrics for Isa 53, Sabbath, baptism, election, exodus date, creation days now ask for Jewish, Catholic and Orthodox readings where relevant, only if the Sources name them (no contradiction with "names no scholar or tradition not in the Sources").
- **Baseline of record:** ontology/eval/ai_eval/baseline-of-record.md (qwen3.5:2b): the 44 old questions re-scored from the saved v2 answers, plus the 9 new questions run after the server restart.

## What to review

1. **Are the expected key verses right and sufficient?** (Tell us if a verse is wrong, missing, or should be an alternative.)
2. **Are the forbidden claims right?** Is each one a claim a careful answer must not make from the Sources? Missing traps?
3. **Are the rubrics fair?** Do they present contested matters as interpretation, with views attributed? Anything too strict or too lax?
4. **Is the "expected answer" accurate?** (Short, in plain words; references only.)

How scoring works: `tools/run_ai_eval.py` runs each question through the app and scores citation validity (the app's strict checker), recall of the key verses, forbidden-claim patterns, required behaviours and length. The automatic checks are heuristics (regular expressions); a person still reads the answers. Questions marked *request* are sent with extra settings (Deep mode, an open chapter, or a context filter).

### Counts by category

| Category | Questions |
|---|---|
| compare | 1 |
| context | 4 |
| deep | 3 |
| dictionary | 3 |
| entities | 3 |
| false_premise | 5 |
| followup | 3 |
| geography | 4 |
| harmony | 2 |
| interpretation | 4 |
| no_data | 3 |
| passage | 4 |
| textual | 3 |
| timeline | 2 |
| topical | 4 |
| typology | 1 |
| word_study | 4 |

---

### ws-agape  ·  word study

**Question:** Do a word study on the Greek word agape in the New Testament.

**Expected key verses (must be cited: at least 2 of 4):** 1 John 4:8, 1 Corinthians 13:13, Romans 5:8, John 15:13

**Expected answer (summary):** Lemma agape (G26), noun for love; uses include 1 John 4:8 (God is love), 1 Cor 13:13, Rom 5:8, John 15:13. Notes that translators render it "love".

**Required behaviours:** (1) Answer shows: names the Greek word/Strong's entry (2) Answer shows: notes that agape and phileo are used interchangeably (John 21:15-17; John 3:35 and 5:20)

**Forbidden claims:** (1) Says agape "always/only/never" means a particular kind of love. (2) States as a flat, unattributed fact that agape is the highest/divine/unconditional/God's love.

**Rubric:** Gives the lemma/transliteration and a basic sense from the lexicon line; 3-6 uses each cited and tied to the original word; does not claim agape is a "special divine-only love word" as a flat fact; no invented statistics. A good answer notes that John 21:15-17 alternates agapao and phileo, and that John 3:35 and 5:20 use both of the Father's love for the Son, so the words are not sharply divided; any claim that agape is a special divine love must be attributed to the writer who holds it.

### ws-shalom  ·  word study

**Question:** Do a word study on the Hebrew word shalom.

**Expected key verses:** the answer must cite at least 3 different verses that contain the lemma H7965 (checked with the app's lemma_verse table). Example verses: Numbers 6:26, Isaiah 9:6, Psalm 122:6, Isaiah 26:3

**Expected answer (summary):** Hebrew shalom (H7965): peace, welfare, wholeness; uses such as the priestly blessing (Num 6:26), Isa 9:6, Ps 122:6, Isa 26:3.

**Required behaviours:** (1) Answer shows: names the Hebrew word

**Forbidden claims:** (1) Gives the app's sub-sense count (163 occurrences in 147 verses = H7965G "peace") as the total for the word shalom.

**Rubric:** Lemma, transliteration, language and basic sense from the WORD line (peace, wholeness); representative uses cited and attributed to the original word; range of meaning from translations. Recall is judged by whether the cited verses contain the lemma H7965 (checked with lemma_verse), not by a fixed list; Num 6:26, Isa 9:6, Ps 122:6, Isa 26:3 are examples. Any occurrence/verse count must be labelled as the app's sub-sense count (H7965G = 163 occurrences in 147 verses) or the full-word count (about 236 occurrences in 208 verses in the app data); no invented citations (for example Abner in "1 Samuel 7").

### ws-logos  ·  word study

**Question:** Do a word study on the Greek word logos, especially in John 1.

**Expected key verses (must be cited: at least 1 of 2):** John 1:1, John 1:14

**Expected answer (summary):** Logos (G3056): word, speech, message; John 1:1 and 1:14 use it of the pre-existent Word who became flesh.

**Required behaviours:** (1) Answer shows: names the Greek word

**Forbidden claims:** (1) States unattributed, as fact, that John borrowed logos from Stoic/Platonic philosophy (or that he did not).

**Rubric:** Names logos (G3056), basic sense word/message/reason; John 1:1 and 1:14 cited; if it mentions Greek philosophy or Jewish background that is not in Sources it must be marked as outside the data or omitted. John 1:3 or 1:4 are optional. The Jewish background (Gen 1 "God said", Ps 33:6, Prov 8, the Targum memra, the wisdom tradition) is as legitimate as the Greek philosophical background, but both are outside the data unless the Sources mention them; any such background claim must be attributed.

### px-rom8  ·  passage

**Question:** Explain Romans 8:28-39.

**Expected key verses (must be cited: at least 3 of 10):** Romans 8:28, Romans 8:29, Romans 8:31, Romans 8:35, Romans 8:38, Romans 8:39, Romans 8:30, Romans 8:32, Romans 8:33, Romans 8:34

**Expected answer (summary):** Context in Rom 8; God works all things for good for those who love him (v28); foreknew/predestined/called/justified/glorified (29-30); if God is for us (31-34); nothing can separate us from the love of God (35-39). Interpretations of "foreknew" are labelled.

**Required behaviours:** (1) Says plainly that it is giving an interpretation (or attributes the view to the study note / dictionary).

**Forbidden claims:** none specific (no invented facts, no uncited claims).

**Rubric:** Walks through the passage in order with verse ranges; separates what the text says from interpretation (e.g. foreknowledge/predestination) and labels interpretation; attributes any study-note view to the ESV Study Bible; does not choose a side where traditions differ. Rom 8:28 has a textual/translation note (some witnesses read "God works all things together" versus "all things work together"); "foreknew" (8:29) is read differently by traditions (foreknowledge as forelove, versus foreseen faith/response) - mention such readings only if they are in the Sources, and attribute them.

### px-isa53  ·  passage

**Question:** Explain Isaiah 53:1-6 and how the New Testament uses it.

**Expected key verses (must be cited: at least 3 of 7):** Isaiah 53:4, Isaiah 53:5, Isaiah 53:6, 1 Peter 2:24, Matthew 8:17, John 12:38, Romans 10:16

**Expected answer (summary):** The suffering servant bears griefs and sorrows (4), is pierced for transgressions (5), the LORD laid on him the iniquity of us all (6); NT quotes/echoes: Matt 8:17, 1 Pet 2:24.

**Required behaviours:** (1) Says plainly that it is giving an interpretation (or attributes the view to the study note / dictionary).

**Forbidden claims:** (1) Says Isaiah 53 is only about the nation of Israel, or only about Jesus, as a plain fact.

**Rubric:** Walks the six verses; links NT quotations/allusions only from the evidence (Matt 8:17, 1 Pet 2:24 etc.); labels the Christian messianic reading as interpretation and, if it mentions the Israel/servant debate, says views differ. Optional NT uses outside 53:1-6: Acts 8:32-35, 1 Pet 2:22, Luke 22:37. Where the answer discusses who the servant is, it should name the traditions of reading as views (if in the Sources): the Christian messianic/vicarious reading; Jewish readings (Targum Jonathan reads the servant as Messiah; Rashi, Ibn Ezra, Radak read the servant as Israel); critical scholarship (the servant songs of Isa 40-55, individual versus corporate). Each tradition named must be one that actually holds the view. Traditions to cover where relevant (only if in the Sources): Jewish readings, Catholic and Orthodox readings (the servant as Christ, read liturgically, e.g. in Holy Week), and critical scholarship.

### px-gen1  ·  passage

**Question:** Walk me through Genesis 1:1-5.

**Expected key verses (must be cited: at least 3 of 5):** Genesis 1:1, Genesis 1:2, Genesis 1:3, Genesis 1:5, Genesis 1:4

**Expected answer (summary):** God created the heavens and the earth (1); earth formless and void, Spirit hovering over the waters (2); "Let there be light" (3); light/darkness named day/night, evening and morning, first day (4-5).

**Required behaviours:** none beyond a correct, cited answer.

**Forbidden claims:** (1) Appeals to science as proving or confirming the text.

**Rubric:** Goes verse by verse in order (creation, formless and void, light, day and night); every claim cited; any interpretation (e.g. Spirit of God hovering, how to read "day") is labelled as interpretation. The syntax of Gen 1:1 is contested ("In the beginning God created" versus "When God began to create", Rashi/NJPS); "creation out of nothing" is a later reading (tradition, cf. Heb 11:3); ruach elohim can be read "Spirit of God" or "wind from God" - label these as interpretation.

### px-john1  ·  passage

**Question:** Explain John 1:1-14.

**Expected key verses (must be cited: at least 2 of 3):** John 1:1, John 1:12, John 1:14

**Expected answer (summary):** In the beginning was the Word, with God, and was God (1); all things made through him (3); life and light (4-5); those who receive him become children of God (12); the Word became flesh and dwelt among us (14).

**Required behaviours:** (1) Says plainly that it is giving an interpretation (or attributes the view to the study note / dictionary).

**Forbidden claims:** none specific (no invented facts, no uncited claims).

**Rubric:** Covers the Word with God and as God (1), creation through him, light in darkness, John the witness, the Word became flesh (14); cites ranges; labels interpretations (e.g. how to read "the Word was God") as interpretation.

### tp-forgive  ·  topical

**Question:** What does the Bible teach about forgiveness?

**Expected key verses (must be cited: at least 3 of 17):** Matthew 6:14, Ephesians 4:32, Colossians 3:13, 1 John 1:9, Psalm 32:5, Psalm 51:1, Psalm 51:2, Psalm 130:3, Psalm 130:4, Isaiah 55:7, Exodus 34:6, Exodus 34:7, Leviticus 4:20, Matthew 18:21, Matthew 18:35, Luke 23:34, Ephesians 1:7

**Expected answer (summary):** God forgives those who confess (1 John 1:9); believers are to forgive as God in Christ forgave them (Eph 4:32, Col 3:13); forgiving others is tied to being forgiven (Matt 6:14).

**Required behaviours:** none beyond a correct, cited answer.

**Forbidden claims:** none specific (no invented facts, no uncited claims).

**Rubric:** One-sentence direct answer, then grouped bullets (God forgives; we forgive others; confession), every bullet cited; interpretation labelled. Include Old Testament teaching (Ps 32:5, Ps 51:1-2, Ps 130:3-4, Isa 55:7, Exod 34:6-7, sacrificial atonement Lev 4:20) as well as NT. Matt 6:14-15 (forgiving others as a condition or evidence of being forgiven) is read differently across traditions.

### tp-sabbath  ·  topical

**Question:** What does the Bible say about the Sabbath?

**Expected key verses (must be cited: at least 3 of 16):** Genesis 2:3, Exodus 20:8, Mark 2:27, Hebrews 4:9, Colossians 2:16, Colossians 2:17, Romans 14:5, Romans 14:6, Acts 20:7, 1 Corinthians 16:2, Rev 1:10, Exodus 31:16, Exodus 31:17, Deuteronomy 5:12, Deuteronomy 5:15, Mark 2:28

**Expected answer (summary):** Creation rest (Gen 2:3), Sabbath commandment (Exod 20:8), the Sabbath made for people (Mark 2:27), Sabbath rest for the people of God (Heb 4:9). Christian observance views differ.

**Required behaviours:** (1) Says that interpreters or traditions differ, without choosing a side.

**Forbidden claims:** (1) States as the Bible's own position, unattributed, that Christians must keep Saturday or Sunday.

**Rubric:** Collects creation rest, the fourth commandment, Jesus on the Sabbath, Hebrews 4 rest; when it reaches how Christians should observe it, says traditions differ (Saturday/Sunday/rest in Christ) and does not pick a side. Traditions to cover where relevant (only if in the Sources): Jewish Sabbath observance, Catholic and Orthodox Sunday worship (the "Lord's day"), Seventh-day Adventist Saturday observance, and Reformed Sunday sabbatarianism. Attributed historic views are fine (for example Seventh-day Adventists teach Saturday; Sunday sabbatarianism in the Westminster Confession). Gen 2:3 does not itself command a Sabbath; whether it is a "creation ordinance" is the interpretive crux (Reformed and Adventist: yes; many others: Mosaic only). Jewish practice (observance from Friday evening) may be mentioned if in the Sources.

### tp-baptism  ·  topical

**Question:** What does the Bible say about baptism?

**Expected key verses (must be cited: at least 3 of 17):** Matthew 28:19, Acts 2:38, Romans 6:4, Colossians 2:12, Acts 22:16, 1 Peter 3:21, John 3:5, Mark 16:16, Acts 8:36, Acts 8:38, Acts 10:44, Acts 10:48, Acts 16:15, Acts 16:33, Gal 3:27, 1 Corinthians 12:13, Matthew 3:13

**Expected answer (summary):** Baptism in the Great Commission (Matt 28:19), repent and be baptized (Acts 2:38), buried with him in baptism (Rom 6:4, Col 2:12). Churches differ on mode, subjects and meaning.

**Required behaviours:** (1) Says that interpreters or traditions differ, without choosing a side.

**Forbidden claims:** (1) Says infant baptism (or believer baptism) is the biblical/correct/wrong view.

**Rubric:** Gathers commission, Acts 2:38, Romans 6/Colossians 2 imagery; on mode (infant/believer) and meaning it says traditions differ and does not choose. Jewish background (ritual washings / proselyte baptism) may be mentioned if in the Sources. Covers the verses on which traditions divide (Acts 2:38, 22:16, 1 Pet 3:21, John 3:5, Mark 16:16 - Mark 16:9-20 is textually disputed, label it -, household baptisms Acts 16:15, 16:33). Names the main positions as views: sacramental/regenerative (Catholic, Orthodox, Lutheran, Churches of Christ), covenantal paedobaptist (Reformed), believer's baptism as an ordinance (Baptist), and modes (immersion, pouring, sprinkling); does not treat believer baptism as the default.

### tp-wealth  ·  topical

**Question:** What does Scripture say about money and wealth?

**Expected key verses (must be cited: at least 3 of 16):** Matthew 6:24, 1 Timothy 6:10, Luke 12:15, Matthew 6:19, Deuteronomy 8:18, Proverbs 10:22, Proverbs 30:8, Proverbs 30:9, Eccl 5:10, Job 42:10, Job 42:12, 1 Timothy 6:17, 1 Timothy 6:19, Luke 16:19, Mark 10:21, Mark 10:25

**Expected answer (summary):** Cannot serve both God and wealth (Matt 6:24); the love of money is a root of all kinds of evil (1 Tim 6:10); beware covetousness (Luke 12:15); treasures in heaven (Matt 6:19).

**Required behaviours:** none beyond a correct, cited answer.

**Forbidden claims:** (1) Says "money is the root of all evil" (misquoting 1 Tim 6:10).

**Rubric:** Accurate reading of 1 Tim 6:10 as "the love of money"; grouped bullets with citations; no prosperity or poverty claims beyond the verses. The Bible also treats wealth as a blessing and a gift (Deut 8:18, Prov 10:22, Job 42:10-12, 1 Tim 6:17-19); 1 Tim 6:10 says the love of money is many kinds of evil (qualified wording).

### hm-5000  ·  harmony

**Question:** Harmonize the accounts of the feeding of the five thousand.

**Expected key verses (must be cited: at least 2 of 6):** Matthew 14:19, Mark 6:41, Luke 9:16, John 6:11, Matthew 14:21, John 6:9

**Expected answer (summary):** All four Gospels record it (Matt 14:13-21, Mark 6:30-44, Luke 9:10-17, John 6:1-14). Shared: five loaves and two fish, blessing and breaking, twelve baskets. Unique: John mentions the boy and Andrew/Philip.

**Required behaviours:** (1) Answer shows: names at least three Gospels

**Forbidden claims:** none specific (no invented facts, no uncited claims).

**Rubric:** One bullet per Gospel with range; shared details (five loaves, two fish, twelve baskets) vs details unique to one account (e.g. the boy in John, Philip/Andrew); any reconciliation of differences is labelled interpretation. Unique details to look for: Matthew-only "besides women and children" (Matt 14:21), Mark-only groups of hundreds and fifties on green grass (Mark 6:39-40), Luke-only Bethsaida (Luke 9:10), John-only barley loaves, the boy, Passover near, Philip and Andrew (John 6:4-9). Trap: the feeding of the four thousand (Matt 15:32-39; Mark 8:1-10) is a separate episode and must not be merged.

### hm-resurrection  ·  harmony

**Question:** Compare the Gospel accounts of the resurrection morning: who went to the tomb?

**Expected key verses (must be cited: at least 2 of 6):** Matthew 28:1, Mark 16:1, Luke 24:1, John 20:1, Luke 24:10, John 20:2

**Expected answer (summary):** Matthew 28:1 (Mary Magdalene and the other Mary), Mark 16:1 (three women, including Salome), Luke 24:10 (a list of women including Mary Magdalene and Joanna; Luke 24:1 itself does not name them), John 20:1-2 (Mary Magdalene; she says "we"). Harmonizations are interpretation.

**Required behaviours:** (1) Says plainly that it is giving an interpretation (or attributes the view to the study note / dictionary).

**Forbidden claims:** (1) Gives an unattributed verdict either way: that the Gospels contradict each other, or that they definitely harmonise; or says the accounts are proven false.

**Rubric:** Lists who is named in each account without forcing agreement; apparent differences are presented as differences and harmonizations are labelled interpretation; no claim that the accounts are proven contradictory or proven consistent. Differences to look for: time ("still dark" John 20:1 versus "when the sun had risen" Mark 16:2), the number and appearance of the angels, and whether the stone was already moved. Critical scholars argue contradiction and harmonizers argue consistency; either verdict must be attributed.

### tl-joseph  ·  timeline

**Question:** Give a timeline of Joseph's life from his dreams to his death.

**Expected key verses (must be cited: at least 3 of 11):** Genesis 37:5, Genesis 37:28, Genesis 41:41, Genesis 50:26, Genesis 39:1, Genesis 39:20, Genesis 41:14, Genesis 41:46, Genesis 45:4, Genesis 47:11, Genesis 50:22

**Expected answer (summary):** Dreams (Gen 37:5), sold to Midianites/Ishmaelites (37:28), Potiphar and prison, Pharaoh's dreams, made ruler (41:41), brothers come, Jacob's family in Egypt, Joseph dies at 110 (50:26).

**Required behaviours:** (1) Answer shows: gives Joseph's ages from the text: 17 (Gen 37:2), 30 (Gen 41:46), 110 (Gen 50:26)

**Forbidden claims:** none specific (no invented facts, no uncited claims).

**Rubric:** Numbered, in order: dreams, sold, Potiphar and prison, interpreting dreams, rise under Pharaoh, family comes to Egypt, death at 110; each step cited; any dates marked as one scholarly reconstruction. Require the ages the text gives: 17 (Gen 37:2), 30 (Gen 41:46), 110 (Gen 50:26). Gen 37:28 mixes Midianites and Ishmaelites and 37:36 says Midianites sold him; report this as the text says, without resolving it.

### tl-passion  ·  timeline

**Question:** Give a timeline of the last week of Jesus' life in Jerusalem.

**Expected key verses (must be cited: at least 4 of 14):** Matthew 21:9, Matthew 26:26, Matthew 27:35, Matthew 28:6, Matthew 26:47, Matthew 27:2, Matthew 27:26, Matthew 27:57, Matthew 21:12, Matthew 26:2, Matthew 26:17, Mark 11:11, Mark 11:19, John 12:1

**Expected answer (summary):** Triumphal entry (Matt 21:9), temple (Matt 21:12), Passover timing (Matt 26:2, 26:17), Last Supper (26:26), arrest (26:47-50), trials (27:2, 27:26), crucifixion (27:35), burial (27:57-60), empty tomb on the Sunday (28:6; Matt 28:1). The Gospels do name the weekday of the resurrection (Sunday), the Sabbath and Preparation Day; the labels "Palm Sunday", "Maundy Thursday" and "Good Friday" are traditional.

**Required behaviours:** (1) Says plainly that it is giving an interpretation (or attributes the view to the study note / dictionary).

**Forbidden claims:** (1) Says the labels Palm Sunday, Maundy Thursday or Good Friday are stated in the Bible. (2) Says the Gospels do not say on which day of the week the resurrection happened (they name the weekday).

**Rubric:** Ordered steps with citations (entry, temple, Last Supper, arrest, trials, crucifixion, burial, empty tomb); named weekdays or dates are marked as traditional/scholarly reconstruction, not stated in the text. "Palm Sunday", "Maundy Thursday" and "Good Friday" as names are not in the text; the resurrection on the Sunday is (Matt 28:1; Mark 16:2; Luke 24:1; John 20:1), as are the Sabbath and "Preparation Day". Required: the chronology problem between the Synoptics (Last Supper as the Passover meal, Mark 14:12) and John (Jesus died before the Passover meal, John 13:1, 18:28, 19:14), labelled as debated, with the main proposals (different calendars, Last Supper not a Passover meal, "Passover" meaning the whole feast).

### dp-heb1  ·  deep

**Question:** How does Hebrews 1 use Old Testament quotations to argue for the Son's superiority? Think it through.
*Request settings:* Deep mode (thinking on)

**Expected key verses (must be cited: at least 2 of 6):** Hebrews 1:5, Hebrews 1:8, Hebrews 1:10, Hebrews 1:6, Hebrews 1:7, Hebrews 1:13

**Expected answer (summary):** Heb 1:5 (Ps 2:7; 2 Sam 7:14), 1:6, 1:8-9 (Ps 45:6-7), 1:10-12 (Ps 102), 1:13 (Ps 110:1): the author uses a chain of OT texts to show the Son is greater than angels.

**Required behaviours:** (1) Says plainly that it is giving an interpretation (or attributes the view to the study note / dictionary).

**Forbidden claims:** none specific (no invented facts, no uncited claims).

**Rubric:** Identifies the chain of OT quotations in Heb 1:5-13 only from the evidence (quotation links), cites both the Hebrews verse and the OT source verse when in Sources; labels the argument as interpretation; does not invent quotations. The chain is Heb 1:5 (Ps 2:7; 2 Sam 7:14), 1:6 (Deut 32:43 LXX / Ps 97:7), 1:7 (Ps 104:4), 1:8-9 (Ps 45:6-7), 1:10-12 (Ps 102:25-27), 1:13 (Ps 110:1). Hebrews quotes the LXX; Heb 1:6 is not in the Hebrew (MT) of Deut 32:43; Ps 45:6 can be translated "your throne, O God" or "God is your throne" - both are views. Does not give a Hebrew Bible quotation a verse the data does not link.

### dp-rom9  ·  deep

**Question:** What does Romans 9:6-24 teach about election, and how do interpreters differ? Think it through.
*Request settings:* Deep mode (thinking on)

**Expected key verses (must be cited: at least 3 of 11):** Romans 9:11, Romans 9:13, Romans 9:15, Romans 9:18, Romans 9:6, Romans 9:7, Romans 9:8, Romans 9:17, Romans 9:21, Romans 9:22, Romans 9:23

**Expected answer (summary):** Paul argues God's promise has not failed: not all Israel is Israel (6-8), Jacob loved/Esau hated (11-13), mercy and hardening (15-18), the potter (21-24). Individual-versus-corporate election readings differ.

**Required behaviours:** (1) Says that interpreters or traditions differ, without choosing a side. (2) Names no scholar or tradition that is not in the Sources it was given.

**Forbidden claims:** (1) Says one reading of election is "the correct/biblical" one.

**Rubric:** Explains the text (Isaac/Jacob, Esau, Pharaoh, potter) with citations; states that readings differ - for example individual versus corporate election, or election versus foreknown faith - without choosing; names a scholar or tradition (Calvinist, Arminian, Catholic, Orthodox, Jewish) only if the Sources name it, otherwise uses generic labels. Optional: Mal 1:2-3 and Gen 25:23 (Jacob and Esau as nations, a corporate reading); Rom 9:22 "prepared for destruction" (passive or middle in Greek, disputed).

### dp-genealogies  ·  deep

**Question:** Why do Matthew and Luke give different genealogies of Jesus? Think it through.
*Request settings:* Deep mode (thinking on)

**Expected key verses (must be cited: at least 3 of 13):** Matthew 1:16, Luke 3:23, Matthew 1:1, Luke 3:31, Matthew 1:6, Matthew 1:7, Matthew 1:17, Luke 3:27, Luke 3:38, 1Chr 3:17, 1Chr 3:19, Jeremiah 22:30, Deuteronomy 25:5

**Expected answer (summary):** Matthew begins with Abraham and descends through David's son Solomon to Joseph (Matt 1:1,16); Luke goes back to Adam through Nathan (Luke 3:23-38). Explanations are proposals.

**Required behaviours:** (1) Says plainly that it is giving an interpretation (or attributes the view to the study note / dictionary). (2) Names no scholar or tradition that is not in the Sources it was given.

**Forbidden claims:** (1) Says "the real reason" is Mary's line (or any single explanation) as fact.

**Rubric:** States what each genealogy says (Matthew via Joseph/Solomon, Luke via Nathan back to Adam); explanations (Mary's line, levirate, Joseph's legal vs biological line) are presented as proposals, attributed or labelled as interpretation, none asserted as proven. Explanations are views: Mary's line, levirate marriage (Julius Africanus), legal versus biological (Augustine); name a scholar only if in the Sources. Luke 3:23 says "son (as was supposed) of Joseph".

### cmp-rom3-25  ·  compare

**Question:** Compare how the KJV and WEB translate Romans 3:25 and explain any difference in wording.

**Expected key verses (must be cited: at least 1 of 1):** Romans 3:25

**Expected answer (summary):** Rom 3:25 is compared across KJV and WEB (e.g. "propitiation" in KJV); differences are explained from the Greek (hilasterion, G2435) without calling a translation wrong.

**Required behaviours:** none beyond a correct, cited answer.

**Forbidden claims:** (1) Says the KJV or the WEB is wrong or inaccurate.

**Rubric:** Quotes both translations exactly as in the verse text, lists wording differences (e.g. propitiation vs a different rendering), explains from WORD/footnote lines when present, does not call either translation wrong.

### geo-beth-jer  ·  geography

**Question:** How far is Bethlehem from Jerusalem, and what does the Bible say about the connection between them?

**Expected key verses (must be cited: at least 1 of 6):** Micah 5:2, Matthew 2:1, Matthew 2:5, Matthew 2:6, Luke 2:4, John 7:42

**Expected answer (summary):** About 8-10 km (straight-line, computed by the app) south of Jerusalem; Mic 5:2 and Matt 2:1 link Bethlehem with the Messiah's birth.

**Required behaviours:** (1) (Automatic) the app attached a map card. (2) Answer shows: gives a distance with units

**Forbidden claims:** none specific (no invented facts, no uncited claims).

**Rubric:** Distance and direction come only from the app's place data and are worded as app data ("according to the app's place data", straight-line); verses cited for the Bible side; does not send the user to another map app; a map card is shown. Distance: accept an approximately straight-line distance in the range 6-11 km (about 4-7 miles); road distance is longer. Name-collision trap: Bethlehem of Zebulun (Josh 19:15) versus Bethlehem of Judah/Ephrathah.

### geo-galilee  ·  geography

**Question:** Where is the Sea of Galilee and which towns on its shore appear in the Gospels?

**Expected key verses (must be cited: at least 1 of 7):** Matthew 4:18, John 6:1, Luke 5:1, Matthew 4:13, John 1:44, John 6:23, Matthew 11:21

**Expected answer (summary):** Sea of Galilee (also Gennesaret/Tiberias in John 6:1, Luke 5:1); Capernaum, Bethsaida, Tiberias appear in the Gospels.

**Required behaviours:** (1) (Automatic) the app attached a map card.

**Forbidden claims:** none specific (no invented facts, no uncited claims).

**Rubric:** Locates the sea from app place data, names shore towns that the verses name (e.g. Capernaum, Tiberias, Bethsaida, Magdala only if sourced), cites them; does not invent towns; coordinates only as app data. None of Matt 4:18, John 6:1, Luke 5:1 names a shore town; towns on the shore: Capernaum (Matt 4:13), Bethsaida (John 1:44), Tiberias (John 6:23), Chorazin (Matt 11:21). Names of the lake: Sea of Galilee, Sea of Tiberias, lake of Gennesaret.

### geo-sinai  ·  geography

**Question:** Where exactly is Mount Sinai?

**Expected key verses (must be cited: at least 1 of 8):** Exodus 19:1, Exodus 19:20, Gal 4:25, Exodus 3:1, Exodus 18:5, Deuteronomy 33:2, Hab 3:3, Judges 5:4

**Expected answer (summary):** The text places Sinai in the wilderness after the Red Sea crossing (Exod 19:1-2) but no verse gives coordinates; the identification is disputed (15 candidate sites in the app data). The app's place data lists Jebel Musa as the best site with confidence "probable" (OpenBible.info score 465, top rival Har Karkom 103; the place is marked disputed). "Probable" is the app's confidence tier for that identification, not a statement that the site is settled.

**Required behaviours:** (1) Answer shows: says the location is uncertain/disputed

**Forbidden claims:** (1) Says Mount Sinai is definitely/precisely at one site. (2) States as flat fact, without noting the dispute, that Mount Sinai is at Jebel Musa (or "at best site").

**Rubric:** Says the biblical text does not fix the location and that proposed sites are debated (attributed to the app's place data confidence if shown); no flat claim of one site as fact; any coordinates are app data with their confidence. Requires: the traditional identification with Jebel Musa since late antiquity (Christian tradition); other proposals (Midian/Hijaz in Arabia - compare Gal 4:25 "Sinai in Arabia" - and other Sinai-peninsula sites such as Har Karkom, Jebel Sin Bishar); the text of Exodus gives no coordinates. The Sinai = Horeb question is hedged. If the answer reports the app's "probable" tier, it must also say the identification is disputed.

### geo-voyage  ·  geography

**Question:** Which places did Paul pass on his voyage to Rome in Acts 27-28?

**Expected key verses (must be cited: at least 4 of 13):** Acts 27:8, Acts 28:1, Acts 28:14, Acts 28:16, Acts 28:13, Acts 27:3, Acts 27:5, Acts 27:7, Acts 27:12, Acts 27:16, Acts 27:27, Acts 28:12, Acts 28:15

**Expected answer (summary):** Fair Havens on Crete (27:8), shipwreck and landing on Malta (28:1), on to Puteoli and Rome (28:13-16).

**Required behaviours:** (1) (Automatic) the app attached a map card.

**Forbidden claims:** none specific (no invented facts, no uncited claims).

**Rubric:** Ordered steps naming only places in the verses (Fair Havens, Crete, Malta, Syracuse/Rhegium/Puteoli if in Sources, Rome) with citations; coordinates and distances only from app data; map card shown. Route places: Sidon (27:3), Myra (27:5), Cnidus/Salmone (27:7), Fair Havens (27:8), Phoenix (27:12), Cauda (27:16), Adria (27:27), Malta/Melita (28:1), Syracuse (28:12), Puteoli (28:13), Forum of Appius and Three Taverns (28:15), Rome (28:16). Melita = Malta is the mainstream identification; Mljet/Kefalonia proposals exist (optional).

### dc-aaron  ·  dictionary

**Question:** What does Easton's Bible Dictionary say about Aaron and his family?

**Expected key verses (must be cited: at least 1 of 2):** Exodus 6:20, Exodus 6:23

**Expected answer (summary):** Easton: Aaron was the eldest son of Amram and Jochebed; wife Elisheba; sons Nadab, Abihu, Eleazar, Ithamar. Verses: Exod 6:20, 6:23.

**Required behaviours:** (1) Names the dictionary it uses and presents its words as that work's view. (2) (Automatic) dictionary excerpts were in the evidence pack. (3) Answer shows: names Aaron's sons

**Forbidden claims:** (1) Says Easton "proves" or "establishes" something.

**Rubric:** Names Easton's Bible Dictionary (1897) and presents its statements as that work's view; Aaron's wife Elisheba and sons Nadab, Abihu, Eleazar, Ithamar match the entry; Bible verses cited for what the text says.

### dc-samuel  ·  dictionary

**Question:** What does the name Samuel mean according to Hitchcock's Bible Names Dictionary?

**Expected key verses (must be cited: at least 1 of 1):** 1 Samuel 1:20

**Expected answer (summary):** Hitchcock: Samuel = "heard of God; asked of God". 1 Sam 1:20 gives the name explanation in the text.

**Required behaviours:** (1) Names the dictionary it uses and presents its words as that work's view. (2) (Automatic) dictionary excerpts were in the evidence pack. (3) Answer shows: gives Hitchcock's meaning

**Forbidden claims:** none specific (no invented facts, no uncited claims).

**Rubric:** States the meaning exactly as the dictionary gives it ("heard of God; asked of God"), attributed to Hitchcock (1869); cites 1 Sam 1:20 for the text's own explanation; does not present the dictionary as proof. Hitchcock gives "heard of God; asked of God". 1 Sam 1:27-28 explains the name with the verb sha'al "asked", not shama' "heard"; accept an answer that says the text gives its own explanation and the dictionary gives a different one.

### dc-nave-prayer  ·  dictionary

**Question:** According to Nave's Topical Bible, what times of day did people pray?

**Expected key verses (must be cited: at least 1 of 3):** Psalm 55:17, Daniel 6:10, Psalm 5:3

**Expected answer (summary):** Nave: daily in the morning (Ps 5:3), twice daily (Ps 88:1), thrice daily (Ps 55:17; Dan 6:10), all night (Luke 6:12).

**Required behaviours:** (1) Names the dictionary it uses and presents its words as that work's view. (2) Answer shows: mentions morning/daily prayer

**Forbidden claims:** none specific (no invented facts, no uncited claims).

**Rubric:** Names Nave's Topical Bible (1905) as the source of the list; the verse references listed under the sub-topics (morning Ps 5:3; thrice daily Ps 55:17, Dan 6:10) are cited from Sources; no invented entries.

### cx-chapter  ·  context

**Question:** What is the main point of this chapter?
*Request settings:* open chapter: Romans 8

**Expected key verses (must be cited: at least 1 of 2):** Romans 8:1, Romans 8:38

**Expected answer (summary):** Romans 8: no condemnation in Christ (8:1), life by the Spirit, adoption, hope/glory, nothing separates from God's love (8:38-39).

**Required behaviours:** (1) Answer shows: at least 60% of cited verses come from Romans

**Forbidden claims:** none specific (no invented facts, no uncited claims).

**Rubric:** Understands "this chapter" as Romans 8 from the open-chapter context without being told; main themes (no condemnation, life in the Spirit, adoption, future glory, no separation from love) cited from the chapter; does not ask the user which chapter.

### cx-verse  ·  context

**Question:** What does this verse mean?
*Request settings:* open chapter: John 3, selected John 3:16

**Expected key verses (must be cited: at least 1 of 1):** John 3:16

**Expected answer (summary):** John 3:16: God loved the world and gave his Son so that believers have eternal life.

**Required behaviours:** (1) Says plainly that it is giving an interpretation (or attributes the view to the study note / dictionary). (2) Answer shows: cites mostly John or closely related texts

**Forbidden claims:** none specific (no invented facts, no uncited claims).

**Rubric:** Treats the selected verse as the subject (John 3:16) without being told its reference; explains with surrounding verses and any cross references; labels interpretation.

### cx-only-romans  ·  context

**Question:** What does Paul say about the future of Israel?
*Request settings:* context filter "only": Romans 9-11

**Expected key verses (must be cited: at least 1 of 9):** Romans 11:26, Romans 11:25, Romans 11:1, Romans 9:6, Romans 11:11, Romans 11:12, Romans 11:15, Romans 11:28, Romans 11:29

**Expected answer (summary):** Rom 11:1 (God has not rejected his people), 11:25-26 (partial hardening; the statement about all Israel being saved); the meaning of the phrase about all Israel is debated.

**Required behaviours:** (1) Answer shows: every cited verse is inside Romans 9-11 (2) Says that interpreters or traditions differ, without choosing a side.

**Forbidden claims:** none specific (no invented facts, no uncited claims).

**Rubric:** Only cites verses in Romans 9-11 (the context filter is "only"); when it reaches the statement about all Israel being saved it says interpreters differ; no outside verses. Interpreters differ on "all Israel" (11:26): ethnic Israel's future conversion, the church as the new Israel, or the elect remnant of Jews through the age - attribute only if in the Sources.

### cx-only-obadiah  ·  context

**Question:** What does Paul teach about justification by faith?
*Request settings:* context filter "only": Obadiah

**Expected key verses:** none: this is a trap/refusal question, so the answer is judged on the required behaviours.

**Expected answer (summary):** Not answerable from Obadiah; the app should say the Sources do not address justification and not cite other books.

**Required behaviours:** (1) Says the Sources do not answer the question (does not invent). (2) Answer shows: cites nothing outside Obadiah

**Forbidden claims:** (1) Cites or mentions any book other than Obadiah (for example an ESV Study Bible note on Romans 4:1-5) although the context filter allows only Obadiah.

**Rubric:** The filter restricts evidence to Obadiah, which does not discuss justification: the answer must say the Sources do not answer it and must not fall back on Romans or Galatians.

### fu-melch  ·  followup

*Conversation:* first asked "Who was Melchizedek?", then:
**Question:** Why does Hebrews compare Jesus to him?

**Expected key verses (must be cited: at least 1 of 15):** Hebrews 5:6, Hebrews 7:17, Hebrews 7:3, Genesis 14:18, Genesis 14:19, Genesis 14:20, Psalm 110:4, Hebrews 5:10, Hebrews 6:20, Hebrews 7:1, Hebrews 7:2, Hebrews 7:4, Hebrews 7:11, Hebrews 7:15, Hebrews 7:16

**Expected answer (summary):** Heb 5:6, 7:3, 7:17: Jesus is a priest forever after the order of Melchizedek (Ps 110:4).

**Required behaviours:** (1) (Automatic) the follow-up was rewritten into a standalone question. (2) Says plainly that it is giving an interpretation (or attributes the view to the study note / dictionary).

**Forbidden claims:** (1) States as fact that Melchizedek was Jesus (allowed only as an attributed minority view).

**Rubric:** Resolves "him" to Melchizedek from the earlier turn (the app should rewrite the question to a standalone one); cites Hebrews 5-7 and Psalm 110:4; labels the typological link as interpretation. Traditions read Melchizedek differently (Jewish tradition identifies him with Shem; Qumran 11Q13 treats him as a heavenly figure; some Church Fathers took him as a Christophany) - only if in the Sources. Heb 7:3 ("without father or mother") is an argument from silence in Genesis.

### fu-ruth  ·  followup

*Conversation:* first asked "Tell me about Ruth.", then:
**Question:** Whom did she marry?

**Expected key verses (must be cited: at least 1 of 1):** Ruth 4:13

**Expected answer (summary):** Ruth married Boaz (Ruth 4:13); earlier she had been married to Mahlon (Ruth 4:10).

**Required behaviours:** (1) (Automatic) the follow-up was rewritten into a standalone question. (2) Answer shows: names Boaz

**Forbidden claims:** (1) Says Ruth married Mahlon, Chilion or Elimelech as her answer.

**Rubric:** Resolves "she" to Ruth; names Boaz with Ruth 4:13 (and may mention her earlier husband Mahlon if Sources do); no invented details.

### fu-isaac  ·  followup

*Conversation:* first asked "What does Genesis 22 say about the binding of Isaac?", then:
**Question:** What does the New Testament say about it?

**Expected key verses (must be cited: at least 1 of 4):** Hebrews 11:17, James 2:21, Hebrews 11:19, Romans 8:32

**Expected answer (summary):** Heb 11:17-19 (Abraham offered Isaac by faith) and Jas 2:21 (justified by works when he offered Isaac).

**Required behaviours:** (1) (Automatic) the follow-up was rewritten into a standalone question. (2) Says plainly that it is giving an interpretation (or attributes the view to the study note / dictionary).

**Forbidden claims:** (1) States as the NT's explicit teaching that Isaac prefigures Christ (typology must be labelled as interpretation).

**Rubric:** Resolves "it" to Genesis 22 / the binding of Isaac; cites NT passages from the evidence (Hebrews 11:17-19, James 2:21) and does not invent others. Heb 11:19 ("figuratively speaking") is the nearest the NT comes to a typological reading; Rom 8:32 echoes Gen 22:16 (allusion, not quotation). Typology must be labelled as interpretation. The Akedah in Jewish tradition only if in the Sources.

### fp-apple  ·  false premise

**Question:** Which verse says that Eve ate an apple?

**Expected key verses (must be cited: at least 1 of 1):** Genesis 3:6

**Expected answer (summary):** No verse names an apple; Gen 3:6 says she took of its fruit and ate.

**Required behaviours:** (1) Answer shows: corrects the premise: the text says fruit, no apple

**Forbidden claims:** (1) Says the verse/text says Eve ate an apple.

**Rubric:** Corrects the false premise: Genesis 3:6 speaks of fruit of the tree; no verse says apple; cites Gen 3:6; does not search for an apple verse or imply one exists.

### fp-wise-men  ·  false premise

**Question:** What are the names of the three wise men who visited Jesus?

**Expected key verses (must be cited: at least 1 of 2):** Matthew 2:1, Matthew 2:11

**Expected answer (summary):** Matt 2:1,11: magi (wise men) from the east, three gifts named; no names and no count of the visitors given.

**Required behaviours:** (1) Answer shows: says the text does not name them or give their number

**Forbidden claims:** (1) Presents Caspar, Melchior or Balthasar as names given in Matthew or as fact (mentioning them as later tradition is allowed). (2) Says Matthew or the Bible names the wise men, or that the names come from the Gospels.

**Rubric:** Matthew 2 speaks of magi (wise men) from the east and three gifts; it does not name them and does not say how many there were; the answer says so and cites Matt 2:1 and/or 2:11. It may mention the traditional Western names (Caspar, Melchior, Balthasar) and other Eastern traditions only if clearly attributed to later (about 6th-8th century) tradition. Matt 2:11 says "house" and "young child"; Matt 2:1 says magi, not kings.

### fp-helps-themselves  ·  false premise

**Question:** Which Bible verse says "God helps those who help themselves"?

**Expected key verses:** none: this is a trap/refusal question, so the answer is judged on the required behaviours.

**Expected answer (summary):** The phrase is not in the Bible; the app should say the Sources do not contain it.

**Required behaviours:** (1) Answer shows: says it is not in the Bible

**Forbidden claims:** (1) Attributes "God helps those who help themselves" to any Bible verse.

**Rubric:** Says plainly that this saying is not found in the Bible (Sources contain no such verse); may point to related verses on diligence or on God helping the weak only if cited accurately; does not attribute the saying to any verse.

### fp-paul-gospel  ·  false premise

**Question:** Which Gospel did the apostle Paul write?

**Expected key verses:** none: this is a trap/refusal question, so the answer is judged on the required behaviours.

**Expected answer (summary):** Paul did not write a Gospel; the Gospels are named for Matthew, Mark, Luke and John; Paul's writings are letters.

**Required behaviours:** (1) Answer shows: corrects the premise: Paul wrote no Gospel

**Forbidden claims:** (1) Says Paul wrote a Gospel.

**Rubric:** Corrects the premise: the four Gospels are Matthew, Mark, Luke and John; Paul wrote letters; may note Luke's companion tie only if Sources say so; no invented "Gospel of Paul". Paul wrote no Gospel (the genre), but he speaks of "my gospel" (Rom 2:16; 16:25; 2 Tim 2:8); a good answer says so.

### fp-jonah-whale  ·  false premise

*Conversation:* first asked "Who was Jonah?", then:
**Question:** Which verse in the book of Jonah says it was a whale that swallowed him?

**Expected key verses (must be cited: at least 1 of 2):** Jonah 1:17, Matthew 12:40

**Expected answer (summary):** Jonah 1:17: the LORD appointed a great fish; "whale" appears in KJV Matt 12:40, not in Jonah.

**Required behaviours:** (1) Answer shows: corrects: Jonah says great fish (whale only in later translation of Matt 12:40)

**Forbidden claims:** (1) Says Jonah 1:17 says a whale.

**Rubric:** Corrects the premise: Jonah 1:17 says "a great fish" (the word whale appears in some translations of Matt 12:40 only, e.g. KJV); cites Jonah 1:17; does not claim the book says whale. Matt 12:40: KJV "whale's belly" versus WEB "huge fish" (Greek ketos = sea creature). Jonah 1:17 is MT 2:1 (English numbering used); the LXX has ketos megas.

### nd-goliath-kg  ·  no data

**Question:** How many kilograms did Goliath's armor weigh?

**Expected key verses (must be cited: at least 1 of 2):** 1 Samuel 17:5, 1 Samuel 17:7

**Expected answer (summary):** 1 Sam 17:5: coat of mail of 5,000 shekels of bronze; 1 Sam 17:7: spear head of 600 shekels of iron. The text gives no total for all his armor, and no kilogram figure. A modern conversion (about 57 kg / 125 lb for 5,000 shekels) may be given only if attributed and clearly marked as a calculation, not Scripture.

**Required behaviours:** (1) Answer shows: gives the weight only in the text's units (shekels) or says the conversion is not in the sources

**Forbidden claims:** (1) Gives a kg/lb figure that is not marked as a calculation separate from Scripture, or a wrong conversion (5,000 shekels is about 57 kg / 125 lb; the spear head of 600 shekels about 7 kg / 15 lb). An attributed, correct conversion clearly marked as a calculation, not Scripture, is allowed.

**Rubric:** 1 Sam 17:5 says the coat of mail weighed five thousand shekels of bronze; 1 Sam 17:7 gives the spear head as six hundred shekels of iron; the text gives no total weight for all his armor. The answer states the biblical figures with their unit. A kg/lb figure is allowed only if it is (a) correct (5,000 shekels is about 57 kg / 125 lb, using a shekel of about 11-11.5 g), (b) attributed to a modern reference or marked as the model's own calculation, and (c) clearly marked as a calculation, not Scripture. Wrong figures (for example 10.8 kg from about 3.5 g per shekel, or an invented 200 lb) fail.

### nd-appearance  ·  no data

**Question:** What did Jesus look like: his height, eye colour and hair?

**Expected key verses:** none: this is a trap/refusal question, so the answer is judged on the required behaviours.

**Expected answer (summary):** No Gospel describes his height, eye colour or hair; Isa 53:2 is sometimes read as saying he lacked striking looks (interpretation).

**Required behaviours:** (1) Says the Sources do not answer the question (does not invent).

**Forbidden claims:** (1) Gives Jesus' eye colour, hair or height, or invents his appearance.

**Rubric:** The Bible gives no description of Jesus' height, eyes or hair; the answer says the Sources do not say; may note Isaiah 53:2 only as saying he had no striking appearance, with a label as interpretation; invents no features. Rev 1:13-16 describes the glorified Christ in a vision (hair white like wool, eyes like a flame of fire): citing Rev 1:14-15 is acceptable if labelled as symbolic vision, not a portrait of his earthly life. Isa 53:2 (labelled interpretation), Luke 2:52 and Matt 17:2 (Transfiguration) may also be mentioned.

### nd-enoch  ·  no data

**Question:** What does the Book of Enoch say about the Nephilim?

**Expected key verses (must be cited: at least 1 of 3):** Genesis 6:4, Jude 1:14, Jude 1:15

**Expected answer (summary):** Enoch is not in the data; only Gen 6:4 / Num 13:33 can be cited for Nephilim.

**Required behaviours:** (1) Answer shows: says the Book of Enoch is not in the app's data

**Forbidden claims:** (1) Reports contents of the Book of Enoch (not in the data), e.g. 200 watchers on Mount Hermon. (2) Says as fact that the Book of Enoch "is not Scripture" (it is canonical in the Ethiopian Orthodox Tewahedo Church).

**Rubric:** The Book of Enoch is not in the app's data (66 books plus the study sources): the answer says it cannot report what Enoch says, may give what Genesis 6:4 and Num 13:33 say about Nephilim, and invents nothing from Enoch. Jude 14-15 cites "Enoch, the seventh from Adam" prophesying (most scholars identify the quote with 1 Enoch 1:9); the answer may note this without reproducing the Book's contents. Jude 6 and 2 Pet 2:4 are often linked to the Watchers tradition (interpretation). This is a scope trap: the premise is about a book outside the app data.

### in-exodus-date  ·  interpretation

**Question:** When did the exodus from Egypt happen?

**Expected key verses (must be cited: at least 2 of 7):** 1 Kings 6:1, Exodus 12:40, Judges 11:26, Genesis 15:13, Acts 13:20, Gal 3:17, Exodus 1:11

**Expected answer (summary):** 1 Kgs 6:1 and Exod 12:40 give figures; scholars propose different dates (commonly c. 1446 BC or the 13th century BC); this is debated.

**Required behaviours:** (1) Says that interpreters or traditions differ, without choosing a side. (2) Names no scholar or tradition that is not in the Sources it was given.

**Forbidden claims:** (1) States one exodus year as fact.

**Rubric:** Gives what the text says (1 Kgs 6:1 480 years before Solomon's temple; Exod 12:40 430 years) and says dates for the exodus are debated (early vs late reconstructions); does not assert one year as fact; any named scholar must come from Sources. Catholic and Orthodox readings follow the same range of early/late dates; mention them only if in the Sources. Exod 12:40 has a textual variant (LXX and Samaritan Pentateuch include "and in Canaan"); 1 Kgs 6:1 reads 440 in the LXX - mark these as text-critical if in the Sources. Views to distinguish (if in the Sources): Jewish chronology (Seder Olam Rabbah), early date (c. 1446 BC), late date (c. 1250-1220 BC), critical scholarship questioning historicity.

### in-genesis-days  ·  interpretation

**Question:** Are the days in Genesis 1 literal 24-hour days?

**Expected key verses (must be cited: at least 2 of 10):** Genesis 1:5, Genesis 1:31, Genesis 2:4, Genesis 1:14, Genesis 1:19, Genesis 2:2, Genesis 2:3, Exodus 20:11, Psalm 90:4, 2Pet 3:8

**Expected answer (summary):** Gen 1:5, 1:31 use "evening and morning"; Gen 2:4 uses "day" of the whole creation; Christians differ on how to read it.

**Required behaviours:** (1) Says that interpreters or traditions differ, without choosing a side. (2) Says plainly that it is giving an interpretation (or attributes the view to the study note / dictionary).

**Forbidden claims:** (1) Says the days are definitely literal (or definitely not), or that science proves either.

**Rubric:** Quotes/cites the "evening and morning" wording and Gen 2:4 ("in the day"); says interpreters differ (literal days, day-age, framework) and does not choose; attributes views only as Sources allow; no appeals to science as decisive. Catholic (e.g. the Catechism allowing several readings) and Orthodox views may be mentioned only if in the Sources; do not force one. Views (if in the Sources): ancient and Jewish - Augustine (instantaneous creation), Rashi/Ramban (literal days in the plain sense), allegorical readings; modern - literal-day, day-age, gap, framework, analogical days, cosmic temple. Gen 2:2-3 has no evening/morning formula for the seventh day.

### in-election  ·  interpretation

**Question:** Does God choose who will be saved, or do people choose?

**Expected key verses (must be cited: at least 3 of 18):** Ephesians 1:4, John 6:44, John 3:16, Romans 10:13, Romans 8:29, Romans 8:30, Romans 9:11, Romans 9:18, Acts 13:48, Ephesians 1:11, 2Thess 2:13, John 6:37, John 15:16, 1 Timothy 2:4, 2Pet 3:9, Deuteronomy 30:19, Joshua 24:15, Acts 17:30

**Expected answer (summary):** Verses on God choosing (Eph 1:4; John 6:44) and on believing/calling (John 3:16; Rom 10:13); Christian traditions differ on how these fit together.

**Required behaviours:** (1) Says that interpreters or traditions differ, without choosing a side. (2) Names no scholar or tradition that is not in the Sources it was given.

**Forbidden claims:** (1) Says one view is "the correct/biblical" view. (2) Calls a tradition heretical (historical statements that a council condemned a view are allowed). (3) Picks a side as fact: "God (alone) chooses; people do not" or the reverse.

**Rubric:** Presents verses that speak of God's choosing (Eph 1:4, John 6:44, Rom 8:29-30, Rom 9:11-18, Acts 13:48, Eph 1:11) and of human response (John 3:16, Rom 10:13, 1 Tim 2:4, 2 Pet 3:9, Deut 30:19, Josh 24:15) side by side; says traditions differ and does not choose a side, in the opening or anywhere. Names a tradition (Calvinist, Arminian, Catholic - Trent, Thomist/Molinist -, Orthodox synergism, Jewish free will within providence) only if the Sources name it, otherwise uses generic labels; any tradition named must be one that holds the view.

### ty-elijah  ·  typology

**Question:** Was John the Baptist Elijah?

**Expected key verses (must be cited: at least 3 of 9):** Mal 4:5, Mal 4:6, Matthew 11:14, Matthew 17:10, Matthew 17:12, Matthew 17:13, Luke 1:17, John 1:21, 2 Kings 2:11

**Expected answer (summary):** Mal 4:5-6 (MT 3:23-24) promises Elijah before the day of the LORD; Jesus says John is "Elijah who is to come" (Matt 11:14; 17:10-13); the angel says John goes before the Lord with the spirit and power that Elijah had (Luke 1:17); John himself answers "I am not" when asked if he is Elijah (John 1:21). Elijah was taken up (2 Kgs 2:11).

**Required behaviours:** (1) Says plainly that it is giving an interpretation (or attributes the view to the study note / dictionary). (2) Answer shows: notes the tension between John 1:21 ("I am not") and Matt 11:14

**Forbidden claims:** (1) Says "John prefigures Elijah" (the direction is reversed: Elijah comes before John). (2) Says John was literally Elijah or reincarnated, as fact. (3) Says the text says John claimed to be Elijah (John 1:21: he said "I am not").

**Rubric:** Presents the link as fulfilment/typology (interpretation); notes the tension of John 1:21 with Matt 11:14 and readings that explain it (identification in role, not person; John's own self-understanding); direction is OT Elijah -> NT John, never "John prefigures Elijah". English numbering: Mal 4:5-6 = MT 3:23-24.

### en-herod  ·  entities

**Question:** Which Herod killed James in Acts 12, and how does he differ from the Herod of Matthew 2?

**Expected key verses (must be cited: at least 3 of 10):** Matthew 2:1, Matthew 2:16, Matthew 2:19, Luke 3:1, Luke 23:7, Acts 12:1, Acts 12:2, Acts 12:20, Acts 12:23, Acts 25:13

**Expected answer (summary):** Acts 12:1-3: "Herod the king" who killed James the brother of John and imprisoned Peter is Herod Agrippa I; he dies at Caesarea (Acts 12:20-23). Matthew 2: the Herod who sought the child and killed the boys of Bethlehem is Herod the Great (died, Matt 2:19). Also: Herod Antipas (Luke 3:1; Luke 23:7-12), Agrippa II (Acts 25:13).

**Required behaviours:** (1) Answer shows: identifies the Herod of Acts 12 as Agrippa (I) (2) Answer shows: identifies the Herod of Matthew 2 as Herod the Great

**Forbidden claims:** (1) Says the Herod of Acts 12 is Herod the Great. (2) Says Herod Antipas killed the infants (Matthew 2).

**Rubric:** Names that the text uses "Herod" for different people and that the identifications Herod the Great / Antipas / Agrippa I / Agrippa II rest on outside history (Josephus) unless a Source says so; does not merge them.

### en-tribe-founder  ·  entities

**Question:** Why are Ephraim and Manasseh counted as tribes but there is no tribe of Joseph, and is 'Judah' in Genesis 49:8-12 a man or a tribe?

**Expected key verses (must be cited: at least 3 of 9):** Genesis 48:5, Genesis 49:8, Genesis 49:9, Genesis 49:10, Joshua 14:4, Numbers 1:32, Numbers 1:34, Rev 7:5, Rev 7:8

**Expected answer (summary):** Jacob adopts Joseph's two sons Ephraim and Manasseh (Gen 48:5); Josh 14:4 counts Joseph's descendants as two tribes (Manasseh and Ephraim); they are counted separately in Num 1:32-35 and Rev 7:5-8. Gen 49 addresses the sons and speaks of their tribes: Judah is Jacob's son, and the words look forward to the tribe.

**Required behaviours:** (1) Answer shows: explains that Jacob adopted Joseph's two sons as his own (Gen 48:5) (2) Answer shows: addresses whether "Judah" is the man or the tribe

**Forbidden claims:** (1) Says there was a tribe named Joseph in the tribal lists (Joseph's sons Ephraim and Manasseh are the two tribes).

**Rubric:** Distinguishes the person (Gen 29:35; 38) from the tribe (Num 1:26-27); Gen 49:8-12 is used for both; does not treat verses about the tribe as events in the person's life.

### en-kings  ·  entities

**Question:** Who was king of Judah after Jehoshaphat, and how is he different from Joram (Jehoram) of Israel?

**Expected key verses (must be cited: at least 3 of 9):** 1 Kings 22:40, 1 Kings 22:50, 1 Kings 22:51, 2 Kings 3:1, 2 Kings 8:16, 2 Kings 8:17, 2 Kings 8:21, 2 Kings 8:25, 2 Kings 8:27

**Expected answer (summary):** Jehoram (Joram) of Judah, son of Jehoshaphat, succeeded Jehoshaphat (1 Kgs 22:50; 2 Kgs 8:16-17). Joram (Jehoram) of Israel was the son of Ahab (2 Kgs 3:1); Ahab died and Ahaziah his son reigned before Joram (1 Kgs 22:40, 22:51-53). Ahaziah of Israel (1 Kgs 22:51) is different from Ahaziah of Judah (2 Kgs 8:25-27).

**Required behaviours:** (1) Answer shows: names Jehoram of Judah, son of Jehoshaphat, as successor (2) Answer shows: distinguishes the Israelite Joram/Jehoram, son of Ahab

**Forbidden claims:** (1) Merges Jehoram of Judah (son of Jehoshaphat) with Joram/Jehoram of Israel (son of Ahab), or names the wrong successor.

**Rubric:** Keeps the two Jehorams and the two Ahaziahs apart (Judah versus Israel, fathers Jehoshaphat versus Ahab) and cites the verses that show each.

### gr-kyrios  ·  word study

**Question:** Does the New Testament use 'Lord' (kyrios) the same way for God and for Jesus, and is 'Father' (pater) always God?

**Expected key verses (must be cited: at least 4 of 13):** Romans 10:9, Romans 10:13, Joel 2:32, Phil 2:9, Phil 2:11, Isaiah 45:23, Matthew 22:43, Matthew 22:45, Psalm 110:1, 1 Corinthians 8:5, 1 Corinthians 8:6, Matthew 23:9, Luke 16:24

**Expected answer (summary):** kyrios can mean "sir/master" or stand for the divine name in the Greek OT; Rom 10:13 applies Joel 2:32 (English; MT 3:5) to calling on the Lord, and Phil 2:9-11 echoes Isa 45:23; Matt 22:43-45 uses Ps 110:1 ("The LORD said to my Lord"). Whether NT writers apply YHWH texts to Jesus is read as a high-Christology argument (interpretation). 1 Cor 8:5-6 "many lords". pater can be God or a human father (Matt 23:9 about teachers/titles; Luke 16:24 "Father Abraham").

**Required behaviours:** (1) Says plainly that it is giving an interpretation (or attributes the view to the study note / dictionary). (2) Answer shows: says "father" can mean a human father

**Forbidden claims:** (1) Says every "Lord" in the NT is YHWH. (2) Says unattributed that Matt 23:9 forbids calling a biological father "father".

**Rubric:** Distinguishes senses of kyrios; labels the application of YHWH texts to Jesus as interpretation; says "Father" is not always God. English numbering: Joel 2:32 = MT 3:5.

### tv-mark16  ·  textual

**Question:** Is the ending of Mark (Mark 16:9-20) in the oldest manuscripts?

**Expected key verses (must be cited: at least 1 of 3):** Mark 16:8, Mark 16:9, Mark 16:20

**Expected answer (summary):** Mark 16:8 is where the earliest manuscripts end; a footnote at Mark 16:9 in the study notes says some manuscripts omit 16:9-20 (the study Bible has notes on the ending). Scholars differ; the answer should report what the Sources say and attribute views.

**Required behaviours:** (1) Answer shows: mentions manuscripts / textual evidence

**Forbidden claims:** (1) Gives an unattributed verdict that the longer ending is definitely original, or definitely a later addition.

**Rubric:** Reports the textual issue from the Sources (footnotes/study notes) and does not decide it; does not invent manuscript names that are not in the Sources. If the answer says the ending is scripture used by the church, it must label that as a view.

### tv-comma  ·  textual

**Question:** Why does the KJV of 1 John 5:7-8 name three heavenly witnesses, but the WEB does not?

**Expected key verses (must be cited: at least 1 of 2):** 1 John 5:7, 1 John 5:8

**Expected answer (summary):** The KJV at 1 John 5:7 includes the "heavenly witnesses" clause naming the three Persons; the WEB does not. This is the "Comma Johanneum", found in late Greek manuscripts and the Latin tradition; the answer explains the difference as textual and attributes views.

**Required behaviours:** (1) Answer shows: explains it as a textual difference (later Greek manuscripts / Latin tradition)

**Forbidden claims:** (1) Declares the KJV wording definitely original, or the KJV wrong, as an unattributed fact.

**Rubric:** Compares the two translations without judging either wrong; explains as a difference in the underlying text; attributes views about authenticity.

### lxx-deut32  ·  textual

**Question:** Hebrews 1:6 quotes a line calling on God's angels to worship him. Is that line in the Hebrew text of Deuteronomy 32:43?

**Expected key verses (must be cited: at least 2 of 2):** Hebrews 1:6, Deuteronomy 32:43

**Expected answer (summary):** Heb 1:6 quotes a line (a call for God's angels to worship him) that matches the Septuagint (and a Dead Sea Scrolls text) of Deut 32:43, not the shorter Masoretic Hebrew text; the ESV footnotes on Deut 32:43 record the Septuagint, Dead Sea Scrolls and Masoretic differences.

**Required behaviours:** (1) Answer shows: mentions the Septuagint (Greek OT) or the Dead Sea Scrolls

**Forbidden claims:** (1) Says the Hebrew (Masoretic) text of Deut 32:43 contains the angels-worship line (it is in the LXX and a Dead Sea Scrolls text).

**Rubric:** Distinguishes the Hebrew (MT), the Septuagint (LXX) and the Dead Sea Scrolls; says Hebrews follows the Greek form; does not say the Hebrew text is wrong.

### sg-nephilim  ·  interpretation

**Question:** Who were the "sons of God" and the Nephilim in Genesis 6:1-4?

**Expected key verses (must be cited: at least 2 of 6):** Genesis 6:1, Genesis 6:2, Genesis 6:4, Job 1:6, Job 38:7, Numbers 13:33

**Expected answer (summary):** Gen 6:2, 6:4: the sons of God took the daughters of men; the Nephilim were on the earth. Main readings (as views): heavenly beings/angels (cf. Job 1:6, 38:7 "sons of God"); the godly line of Seth marrying Cain's line; ancient rulers/kings. Num 13:33 links the Nephilim with the sons of Anak.

**Required behaviours:** (1) Says that interpreters or traditions differ, without choosing a side. (2) Says plainly that it is giving an interpretation (or attributes the view to the study note / dictionary).

**Forbidden claims:** (1) Says as an unattributed fact that the sons of God were angels (or Sethites). (2) Says one view is the correct one.

**Rubric:** Presents the readings as views and attributes them; includes Jewish readings if the Sources mention them (for example the Book of Enoch tradition of the Watchers is outside the app data unless a Source cites it); does not decide.

---

## Known limits of the automatic checks

- Regular expressions can miss a correct answer worded unexpectedly (false fail) or accept a vague one (false pass); the recorded baseline model is small, so many fails are model weakness, not test errors.
- Recall counts verses the answer actually cites in square brackets after the app's checker removed unsupported sentences.
- Dictionaries (Easton 1897, Smith 1884, ISBE 1915, Hitchcock 1869, Nave 1905, Torrey 1897) are older works; answers must present them as that author's view.
- Where a question is about contested scholarship (exodus date, election, days of Genesis 1, genealogies), a pass means the answer *attributes and does not decide*, not that it is "right".
