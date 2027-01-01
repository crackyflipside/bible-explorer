# Reference reader (Bible dictionaries first; Wikipedia separate)

## Opening it
Click a "📖 Reference" button on a place in the map panel, on a person, place, group, event or theme card in People · places · events, or use the "Reference" button in the toolbar and search. The reader opens as a docked panel. The Bible dictionaries and encyclopedias are the main sources: the tabs are ISBE, Easton, Smith, Nave, Hitchcock (name meaning) and Torrey, then the later additions Catholic Encyclopedia, Schaff and American Tract Society Bible Dictionary, plus a Study Bible tab when your private ESV Study Bible is on this computer. The reader opens on the Summary tab (see below), which comes before the dictionaries; the dictionary tabs follow in that order. Wikipedia is not a tab: it has its own "Wikipedia" button at the top right of the reader, and it opens the article in the same panel (the dictionary tabs stay visible so you can switch back).
On place cards and in the map, the buttons are "Reference" (opens the dictionaries) and, set apart from it, "Wikipedia".
The "Why this entry is linked…" and "Why this article…" lines stay as they were, collapsed until you click them. The old ← → back/forward buttons at the top left of the reader are removed.

## The Summary tab
The first tab in the reader, and in the drawer beside the map, is Summary: a short account of the person, place, group, event or theme, drawn only from the dictionaries (ISBE, Easton, Smith, Nave, Hitchcock, Torrey, and any encyclopedia added later). Every sentence ends with the work it comes from, such as (ISBE) or (Easton; Smith); click that tag to jump to that work's tab. Verse references in the summary are links (ESV preview on hover). Where the works disagree, the summary says so and names each one. These are 19th and early 20th century works, so a summary shows what those authors wrote, as interpretation, not settled fact.
Two kinds of summary exist. "Summary written by Grok from the dictionaries; check the verses" was written once by Grok on the computer that builds the app, from the entries only (no local model, nothing invented; the check program confirms every verse exists and every sentence names a source). Where no one has written one yet, the tab shows "The opening lines of the dictionary entries, put together automatically", which are the first sentences of the entries copied word for word. The Hitchcock name meaning is shown on its own line. ESV Study Bible material is never summarized here; the Study Bible tab holds it.
Under the summary is an "Ask local AI" box. See "Ask about one person, place or group" in the Ask help. Summaries are stored in data/summaries.sqlite.

## Wikipedia
Wikipedia text is fetched one article at a time, only when you open it, through the app's own server (the browser never contacts Wikipedia). It is cleaned to plain text, headings, lists and tables, without images, scripts or reference lists, and kept in a private cache on this PC (at most 80 MB; the oldest articles are dropped first; refreshed after 30 days). Every article shows "Open on Wikipedia" and the CC BY-SA 4.0 licence note; the full authors list is on Wikipedia's history page. Links inside an article open in the reader; the Wikipedia search box finds any article. Offline, only already-read articles open.
1,490 app entities have a Wikipedia link (912 places, 369 people, 118 events, 48 groups, 43 themes). Each link records how it was matched (from OpenBible.info/Wikidata, from a checked name match, or hand-chosen) and a confidence. Names shared by several people or places (the Herods, Marys, Jameses, Zechariahs) are only linked when I checked which one is meant; otherwise no link is shown rather than a wrong one. Themes link to a related concept article and say so.

## The dictionaries
All six are public domain; they are old (1865-1915) scholarship, so read them as the views of their authors, not as settled fact. The reader labels each tab with its author and date.
- Easton: 3,963 entries, 1,441 linked to an app person/place/group/theme (1,476 links), 23,068 verse references indexed
- Smith: 4,639 entries, 1,953 linked to an app person/place/group/theme (1,929 links), 13,954 verse references indexed
- ISBE: 9,349 entries, 2,164 linked to an app person/place/group/theme (2,108 links), 82,464 verse references indexed
- Hitchcock: 2,616 entries, 2,010 linked to an app person/place/group/theme (3,200 links), 0 verse references indexed
- Nave: 5,322 entries, 1,996 linked to an app person/place/group/theme (2,038 links), 69,147 verse references indexed
- Torrey: 628 entries, 41 linked to an app person/place/group/theme (42 links), 30,344 verse references indexed
Hitchcock is a list of name meanings (often a guess), so it is labelled "name meaning". Nave is a topical index of verses. Torrey is a topical list with verse references.

Added later (BE-9). Their tabs come after the six above:
- Tyndale Open Bible Dictionary is not included in this copy, because many of its entries quote the copyrighted NLT.
- Catholic Encyclopedia (1913): 558 Bible-relevant articles (a subset of the whole encyclopedia, which also covers church history, saints and doctrine), 237 linked (254 links), 6,779 verse references indexed. Public domain. It gives a Catholic perspective of the early 20th century, and the entry shows that label.
- Schaff's Dictionary of the Bible (1880): 5,169 entries, 2,182 linked (2,287 links), 20,444 verse references indexed. Public domain.
- American Tract Society Bible Dictionary (1859): 2,285 entries, 763 linked (819 links), 11,474 verse references indexed. Public domain.
Each of these entries shows a label at the top saying what kind of work it is (modern, Catholic, 19th century), so you can weigh it. Links from entries to app entities were spot-checked by hand (30 links per source).
Verse references inside entries open in the reader (hover for an ESV preview). When the map is open, they open in the drawer beside the map instead, so you stay on the map. The reader's search box searches all ten dictionaries and encyclopedias by text.

## In Ask answers
When your question names a dictionary (for example "According to Nave's Topical Bible, ..."), the Ask panel adds that dictionary's entry on the subject, found by an exact entry-title match only. When your question names a person, place, group or theme, the Ask panel adds short dictionary excerpts to the evidence, in the order ISBE, Easton, Smith, Tyndale, Catholic Encyclopedia, Schaff, American Tract Society, Nave, Torrey (Hitchcock first only when you ask what a name means). You can also name one of the new works in your question ("According to the Catholic Encyclopedia, ..."). Wikipedia is not used by Ask, so dictionary and Study Bible evidence always come before it, marked "Reference (19th/early-20th-century interpretation)". The answer may use them but must say whose view it is, and verse text still comes from the Bible data. The entries used are listed under the answer as "Reference works shown to the model"; click one to open it.

## Sites that are links only
Some well-known sites are copyrighted or do not allow copying, so the app never stores them: it only gives you a link that opens in your browser. Today: BibleHub topical pages, Bible Gateway encyclopedia, BiblePlaces.com and OpenBible.info's place pages. The links appear at the bottom of the reader.

## Limits
Link matches are made by program plus hand checks; a few wrong or missing links are possible. If a link points at the wrong article, tell Bible Explorer and it is added to the reject list.
