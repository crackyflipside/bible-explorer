# Ask (local AI)

## How an answer is made
1. The app reads your question: passages you name (whole ranges, e.g. Acts 13-14 or Romans 9, not just the first verses), Hebrew/Greek words (hesed, agape, shalom or a Strong's number like H2617), people, places and events it knows, a book you name without a chapter (Hebrews = search inside Hebrews, never the word "Hebrew"), and the remaining keywords.
2. It picks an answer mode (below) and gathers evidence for that mode: verses where the Hebrew/Greek word occurs, quotation and fulfilment links (e.g. where the New Testament quotes Isaiah 53), parallel accounts, family and event links, cross references, keyword matches, verses similar in meaning (semantic search), and ESV Study Bible notes and articles.
3. About 7,000 tokens of the best evidence go to the model. "Verses given to the model" under each answer lists every source and why it was picked, plus the plan (mode, passages, Strong's numbers, people, keywords).
4. The answer is checked (see Citations). Only then is it shown.

## Answer modes
Mode: auto picks one from your question; you can also choose it in the Mode list next to Ask.
- Word study: lexicon entry, representative uses with the original word, range of meaning. Example: "Do a word study on hesed".
- Passage: context, flow of the passage, key words, connections, interpretations. Example: "Explain Romans 9".
- Topical: a direct answer, then what the Bible says grouped by idea. Example: "What does the Bible teach about forgiving others?"
- Compare translations: ESV, KJV, ASV and WEB side by side with the differences explained. Example: "How do the translations render Psalm 23:4?"
- Harmony / parallels: each account, shared and unique details, apparent differences. Example: "Harmonize the resurrection accounts".
- Timeline / itinerary: numbered steps with places and citations. Example: "Trace Paul's itinerary in Acts 13-14".
Answers can be up to about 1,000-1,500 words of output depending on the mode.

## Choosing the AI model (model dropdown)
Each AI chat box has a small model dropdown: the Ask panel (next to Deep), the Help chat (next to its Ask button), and "Ask local AI" on the Summary tab of a person, place or group. The dropdown lists the chat models installed in Ollama on this computer, for example "qwen3.5:9b (default, best)" and "qwen3.5:4b (faster)". To use the smaller, faster qwen3.5:4b model for Ask, choose qwen3.5:4b in the Ask model dropdown. Embedding models such as nomic-embed-text are not listed, because they cannot answer.
Defaults stay the same: qwen3.5:9b answers Ask and the Summary tab's Ask local AI; qwen3.5:4b answers Help. Each box remembers its own choice. The chosen model writes the answer; planning questions and rewriting follow-ups still use the small model (qwen3.5:4b). Deep thinking and the citation check work the same with any model; a model that cannot think answers Deep questions without thinking.
If a chosen model is no longer installed, the app uses the default and says so under the answer. If Ollama is not running, the dropdown shows only the default. The line under each answer, and each answer in a saved chat, shows which model answered.

## Deep mode
Tick Deep to let the model think before it answers. It is slower (often one to three minutes on this PC) but more careful on hard questions. The waiting line says "Deep: the model is thinking". If the model uses its whole output budget while thinking and returns no answer, the app asks it once more without thinking, so you still get an answer; if even that is empty, it says so instead of showing a blank answer.

## Citations and the citation check
Every factual sentence should cite a verse like [John 3:16]. Ranges are fine: [Acts 13:4-12], [Acts 13:52-14:3], [Rom 9:6; 9:11]. Click a citation to open it.
The app checks every answer: a sentence is removed if it cites a verse the model was not given, if words it puts in quotation marks are not in the cited verse, or if it says "the ESV Study Bible note says..." but no note given to the model says that. It also removes a sentence that gives a distance the app did not compute, or says two places or people are the same (for example "Malta is also called Fair Havens") when no source given links the names, and it removes an extra citation that has nothing to do with its sentence. A reference written in parentheses, like (Romans 9:7), is checked and made clickable like [Romans 9:7]. If the model writes a short citation like (v. 28) or (vv. 4-6), the app rewrites it to the full citation, e.g. [Isaiah 53:4-6], but only when your question or the open chapter is about one single chapter, so the chapter is certain; otherwise it is left as it is.
Removed sentences are listed under "Removed by the citation check" with the reason. If every sentence is removed, the answer says that the Sources do not give an answer that could be supported, instead of showing empty headings. Factual sentences with no citation stay but are listed under "Not cited, check these".

## Resizing the Ask panel
Drag the thin handle on the top edge of the Ask panel to make it taller or shorter. Double-click the handle to go back to the default height. The size is remembered and is kept within the window when the window gets smaller. The input box and the answer area both grow with the panel.

## Conversations and the open chapter
The Ask panel keeps a running conversation, so you can ask follow-ups ("what about verse 6?"). A follow-up is rewritten into a full question first ("Follow-up read as..."). New chat starts fresh; Past conversations reopens one; Delete removes it. Conversations are saved only on this PC (data-private\conversations.sqlite).
The chip above the input shows what the AI will look at, e.g. "Context: Genesis 12:1 (ESV)": the chapter you have open and the selected verse. Click ✕ on the chip to leave it out for the next question only. The input box clears when you send.

## + Context: extra chapters or books as context
Next to the **Context** chip (the chapter you have open) there is a **+ Context** button. Use it to give the AI more passages to work from.
- **Pick** a book and a chapter range (leave the first chapter as "whole book" for a whole book), or **type** references separated by `;`, e.g. `Romans 9-11; Hebrews; Gen 12-22; Isaiah 53`.
- **Quick picks:** whole book of the open chapter, same author's books (from the ontology's authorship links; the attribution is shown and traditional or disputed views exist), parallel passages of the open chapter (ontology parallels and the strongest OpenBible cross references), All Gospels, Pentateuch, Old Testament, New Testament, Whole Bible.
- Each choice becomes a **chip**; click its ✕ to remove it.
- **Add to context** (default): the chosen passages are added as extra evidence, and search still covers the whole Bible.
- **Only search within**: the verses of the chosen passages are themselves searched and ranked by relevance, so a question that shares no keyword with them still gets verses from them. Every search is limited to the chosen passages: planner passages, keyword, Strong's, semantic search, study notes, articles, ontology edge facts and map (place) verses. The open chapter is kept only if it lies inside the chosen passages.
- Large scopes (whole books, the New Testament) cannot fit word for word. Verses inside them are ranked by relevance to your question (meaning and keywords), the open chapter's top verses are kept, and the Sources header says how many verses were considered and how many were included.
- The choices are **saved per conversation** and come back when you reopen that chat. **New chat** starts with none.
- The one-shot ✕ on the open-chapter chip still leaves the open chapter out of the next question only.
- API: send `"scope": {"mode": "add" | "only", "items": ["Romans 9-11", "Hebrews"]}` with `POST /api/ai/ask`. Leave `scope` out to reuse the conversation's saved scope; send `{"items": []}` to clear it. `GET /api/ai/scope/options?open=Rom.9` lists quick picks and books; `GET /api/ai/scope/resolve?refs=Romans 9-11;Hebrews` turns typed text into chips; `POST /api/conversations/scope` saves a scope for a conversation.

## Ask about one person, place or group (Summary tab)
Under the Summary in the reference reader (and the map drawer) is an "Ask local AI" box. A question asked there is about that one entry. The AI reads every dictionary entry linked to it (the passages that best match your question, up to a size limit), its key verses (from the summary and from the references inside the entries), the app's data about it, and the ESV Study Bible notes about it when your private Study Bible is on the computer. It uses the same answer modes, citations and citation check as the Ask panel, and says which dictionary each claim comes from and where they differ. The answer appears under the summary, the dictionary entries it read are listed as links, and your question and answer are kept while you switch tabs. The open chapter is not added to these questions. It is the same as adding "entity:<id>" in the + Context box, which adds an entry's key verses as context.
Answers can take a while on a busy computer; press Stop to cancel. If the entry has no dictionary entry linked, the box still works from the verses and the app's data.

## Map questions
Questions about where a place was, how far apart places are, or a journey route ("How far is Bethlehem from Jerusalem?", "Where was Paul shipwrecked?") also get place data from the map: best-known site, confidence, other proposed sites for disputed places, straight-line distances and journey reconstructions, all computed by the app (never by the model). The answer cites the verses that name each place; place facts are marked "(app place data)". The map card under the answer opens the places on the map.

## Interpretation
Answers are labelled "AI draft (local model)". They keep what the text says separate from interpretation, should say when Christian traditions differ instead of choosing a side, and attribute study-note content to the ESV Study Bible (Crossway). Check important conclusions against the verses and trusted teachers.

## Disputed points in answers
When the evidence for your question includes a person, theme, place or verse that the app marks with the ⚖ badge, the app adds its attributed readings to the evidence and its key verses to the Sources. The answer should then say that the point is disputed, give at least two readings each attributed to a tradition or scholars, and, for a textual variant, say that the manuscripts differ. After the answer is written the app checks this; if the model left it out, the app appends a block headed "Interpretations differ on this point" built from the stored readings (it says it was added by the app, not written by the model). A line under the answer shows the badges involved; click one to see the readings and their sources. If one of those readings cites a source that the source check red-flagged (could not be verified, or wrong attribution) or marked partly supported (yellow), the app adds a note "Source flags on the contested readings used here" at the end of the answer, naming the reading and the source (BE-30). A flagged source is never shown as verified.

## When the AI is offline or slow
The AI chip in the title bar is the health check. "offline" means Ollama is not running: start Ollama. "model missing" means run the ollama pull command shown in its tooltip. Semantic search needs the embedding model nomic-embed-text:v1.5; without it, answers still work with keyword search only and the plan line says "semantic search off". The app never downloads models itself.
Models on this PC: qwen3.5:9b answers; qwen3.5:4b plans questions, rewrites follow-ups and answers Help. The model dropdown in each AI chat box can switch to another installed model (see "Choosing the AI model"). Only one AI request runs at a time.

## Progress while the AI works, and the time estimate
While an answer is being made, the wait line in the Ask panel, the Help chat and the "Ask local AI" box on an entry shows what is happening, on two short lines:
- **Loading <model> into memory**: the model is not loaded yet (this can take a while for a large model such as qwen4:35b-a3b).
- **Reading N sources**: the model is reading the verses and notes it was given. If the model thinks before answering, the line also counts its thinking.
- **Writing answer**: with the tokens written so far and the speed in tokens per second.
Once the model is loaded, the line shows where it runs, for example "qwen4:35b-a3b: 37 GB, 27% GPU / 73% CPU". This is read from Ollama only; no Ollama setting is changed. The elapsed time is shown too. **Stop** ends the answer.

The time left is an estimate for that model, learned from your finished answers with it, including follow-up questions in a conversation. Each part is estimated separately: loading (a cold start, when the model was not in memory, or a warm one), reading the sources, and writing the answer. The expected answer length depends on the kind of answer (topical, passage, Deep, follow-up, Help). The last 20 answers with the model are used, and newer answers count more. As answers add up, the range gets narrower. The note in brackets says what the estimate is based on, for example "based on 12 earlier answers with this model". Before any answer with that model has finished, it says "rough estimate from the model size".
When the answer is done, a small line under it shows the actual time next to the estimate made at the start, for example "Answered in 44 s · estimate at the start about 30-40 s (based on 20 earlier answers with this model)", so you can see the estimates getting closer. The history is kept in logs\ai-model-history.json inside the Bible Explorer folder on the drive. Only timings are kept, no question or answer text. Stopped answers are not counted.

## Remembering the last view
When Bible Explorer opens, it goes back to the view it had when it was closed: the book, chapter and selected verse, the translations and divine names, the side tab, the panel sizes, the scroll positions in the reader and the Ask panel, the search text and search results if they were shown, the Ask mode, the open Ask conversation, and the chosen AI model. The view is saved in the app's browser profile and also in a small file in the app folder on the drive (data-private\view-state.json), so it comes back even if the browser profile is reset. If the saved view is damaged, or names a passage that does not exist, Bible Explorer opens the default view (John 3). If the saved conversation no longer exists, the chat simply starts empty. A link that names a different passage opens that passage.

## How citations are checked (updated)
- Every study note given to the AI comes with the verse it explains, so the AI can cite that verse.
- Verse choice: besides keywords, meaning (semantic) search and cross references, the AI now also gets verses that Nave's Topical Bible, Torrey's Topical Textbook and the Bible dictionaries list under the topic you ask about, plus a short hand-made list of commonly cited verses for a few major themes (salvation, assurance, grace, faith, love, prayer, the Holy Spirit, repentance). These are only candidates; the AI still cites only what it is given.
- Sentences that name the ESV Study Bible note or a reference work (Easton, ISBE, Nave, Torrey and so on) that was in the Sources count as sourced; they are no longer marked "factual statement without a citation".
- If the AI cites a real verse it was not given, the checker looks that verse up. If the verse's wording supports the sentence, the sentence stays and is marked "verse added by check"; it is removed only when the verse does not support it.
- The AI lists other verses it knows but was not given under "Suggested verses to check" at the end. Those are plain references to look up yourself, not citations.


## How the citation check treats different wording (BE-23b)
A verse cited next to others is no longer cut just because it shares no words with the sentence. The check first counts words in the same idea group as shared (for example "snatched" and "separate", "election" and "predestinate"), then asks the embedding model how close the verse is in meaning; a verse scoring 0.80 or higher is kept and flagged "kept by the meaning check". Below that it is still removed, and the removal is listed.


## Commentaries in answers (BE-26b)
For passage questions the AI may receive up to two short excerpts from Matthew Henry, Gill or Jamieson-Fausset-Brown for the main verses, labelled as the commentator's interpretation. It should say who holds the view; they are not Scripture.
