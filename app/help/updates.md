# Updates

## How updates arrive
An update is one file, Bible-Explorer-update.zip, placed in the updates folder inside the Bible Explorer folder (for example <install drive>\Bible Explorer\updates). The next time you start Bible Explorer (Bible Explorer.exe, the shortcut, or Start-BibleExplorer.cmd), the launcher checks and installs it before the app opens. A banner at the top of the app then says whether it was installed or not.

## Signed updates
Every update is signed with a key that only the Bible Explorer builder has. The launcher holds the matching public key. Before it touches anything it checks: the signature is valid for that key; every file matches the checksum (sha256) in the signed list; there is no file that is not on the list; no path leaves the install folder; nothing writes your own data; and the version is newer than the one installed (no going back to an older version, and the same update cannot be installed twice). A key change can only come with a manual reinstall, never through an update.

## If an update is refused
Nothing is installed and your current version keeps working. The zip moves to updates\rejected, the reason is written to logs\update.log, and the banner shows the reason in plain words, for example "the zip contains a file that is not in the signed manifest".

## Backups and rollback
Before installing, the launcher copies the current program, every file it will replace, and your own data (your saved conversations) to backups\<date and time>. The last 3 backups are kept. If anything goes wrong during the install, it restores the backup automatically and the banner says so. After a successful install the zip is deleted and VERSION.json records the version.

## Your own data
Your saved conversations (data-private\conversations.sqlite) and other personal files are never changed or deleted by an update, only backed up.

## Delta updates (smaller downloads)
A delta update holds only the files that changed since one specific installed version (its "base version"). Its file name ends in -delta-from-<base>.zip. It is signed and checked exactly like a full update. The launcher installs it only when the installed version is exactly the base version; otherwise it refuses it with "this is a delta update for version X but Y is installed; use the full package instead" and nothing changes. The full package (larger) always works, whatever version is installed. Backups and automatic rollback work the same for both.

## Portable launcher (Bible Explorer.exe)
Bible Explorer.exe sits in the Bible Explorer folder on the external drive. Double-click it: it works out its own folder, so the drive letter does not matter, and it finds Python 3.11 (first in the python folder inside the app folder, then <drive>\Applications\Python311, then the Python launcher, PATH and the per-user install). It uses the Ollama that is already answering on 127.0.0.1:11434; if none is, it starts <drive>\Applications\Ollama\ollama.exe (or <drive>\Ollama\ollama.exe) hidden, with its models in <drive>\Ollama Models. It never sets Windows environment variables, services, scheduled tasks or startup entries. Logs, the server's temporary files, the update backups and the browser profile all stay inside the Bible Explorer folder (logs, tmp, backups, browser-profile-chromium). "Bible Explorer.exe --stop" stops Bible Explorer and only the Ollama that the exe itself started. The exe is not code-signed, so Windows SmartScreen asks once: choose More info, then Run anyway. When an update is waiting, the exe hands over to the launcher script and closes, so the update can replace the exe itself.

### Browser window: portable Chromium instead of Edge
The app window opens in portable ungoogled-chromium when it is on the drive. The launcher looks, in this order: <drive>\Applications\Chromium\chrome.exe (also one folder deeper, for example <drive>\Applications\Chromium\ungoogled-chromium_..._windows_x64\chrome.exe, if the zip's top folder was kept), then browser\chrome.exe inside the Bible Explorer folder, then Google Chrome (Program Files, Program Files (x86), or your user folder), then the default browser opened plainly. Microsoft Edge is used only if none of those exists and Windows has no default browser. The window uses --app=http://127.0.0.1:8796 with its profile in browser-profile-chromium inside the Bible Explorer folder, so nothing is kept in the browser's usual profile on C:. The old Edge profile folder browser-profile is left as it is and is not reused. The first start with the new profile forgets saved browser settings once (panel sizes, model choice, theme); conversations are stored by the app, not the browser.

### Light mode by default
Bible Explorer starts in light mode when no theme has been chosen in that browser profile, even if Windows or Chromium prefers dark. Before, it followed the dark preference of the browser, so the new Chromium profile (which has no saved choice) opened dark. The ◐ button still switches between light and dark, and your choice is remembered in the browser profile.

### Progress, time estimates and the last view
The Ask panel, the Help chat and the entry "Ask local AI" box now show live progress while the local model works: loading the model into memory, reading the sources (and thinking), and writing the answer, with where the model runs (GPU / CPU share), tokens so far, speed, elapsed time and an estimated time left. The estimate is learned for each model from your finished answers, including follow-ups, and gets narrower as more answers finish. After each answer, the actual time is shown next to the estimate made at the start. The Help chat has a Stop button. The timings are kept in logs\ai-model-history.json on the drive.
Bible Explorer also opens again on the view it had when it was closed (passage, verse, translations, side tab, panel sizes, scroll positions, search, open Ask conversation and chosen model). A copy is kept in data-private\view-state.json on the drive, which updates never change.

### Alternate language panel: Septuagint, Delitzsch Hebrew NT, Clementine Vulgate
The Original language panel is now the Alternate language panel, with a switch: Old Testament Hebrew, Greek (Septuagint) or Latin; New Testament Greek, Hebrew (Delitzsch) or Latin. The Septuagint is Swete's text from the Greek Source Bible (CC0), word by word with transliteration, gloss, Strong's number and grammar. Delitzsch's Hebrew NT is the public-domain eBible.org text, word by word with a consonant transliteration (the text has no vowels) and a "possible" meaning where one is clear. The Latin is the Clementine Vulgate with the Douay-Rheims English. Psalms and other numbering differences are mapped to the verse open in the reader, with a note. Textual notes ("TN") mark places where the Vulgate differs from older manuscripts, such as the Comma Johanneum at 1 John 5:7. The texts are in data/alt.sqlite.

### Alternate language: consistent button names, one source line per view
The switch buttons now name each text: Old Testament "Hebrew (Masoretic)", "Greek (LXX)", "Latin (Vulgate)"; New Testament "Greek (TAGNT)", "Hebrew (Delitzsch)", "Latin (Vulgate)". The New Testament Greek is STEPBible TAGNT (an amalgamated text of several editions), not the SBL Greek NT, so it is labeled TAGNT. The old "STEPBible TAHOT/TAGNT" credit line no longer shows under every view; the line at the bottom of the panel now names only the source of the view shown.

### December 12: AI citation fixes, textual variants, study tools
- AI: study notes come with their verses; better verse choice (topical works, theme seeds, cross references); notes and reference works count as sources; a real verse the AI was not given is looked up and kept (marked "verse added by check") when it supports the sentence; "Suggested verses to check" list.
- Textual variants box and "TV" marks for the Greek New Testament (STEPBible TAGNT edition tags).
- Reader: previous/next chapter, recent passages, bookmarks, highlights, personal verse notes and tagged verse lists (private, kept by updates).
- Words: clickable Strong's concordance, plain-English parsing, hover details. Search by Strong's number, Hebrew/Greek letters or transliteration; English search finds related word forms.

- Reader: ESV headings, footnote and cross-reference marks; Ask about selected text (Explain, Word study, Cross-references, Compare translations, What do scholars say, Ask…); text size buttons and named saved layouts; Passage guide.


## Update 2026.12.12 (evening, BE-25b / BE-23b)
- Speakers: colour verses by who is speaking (God, Jesus with red letter, angels, Angel of the LORD as debated, Satan/demons), with a legend and toggles. Non-Jesus tags are provisional.
- Topics: browse Nave's and Torrey's.
- Grammar colours in the Hebrew/Greek pane.
- Citation check keeps verses that match in meaning even with different wording.
- Search all, Timeline (with debated-date ranges and attributed views) and Family graph.
- Commentaries: Matthew Henry (complete), John Gill and Jamieson-Fausset-Brown, public-domain texts, verse by verse in the Passage guide, in Search all and for the AI.
- Tidier top bar: the reader's buttons are grouped into Verse, Tools and View menus; side panels now push the page instead of covering it; grammar and speaker colours are off by default and quieter.
- Commentary excerpts given to the AI now come from the verses most relevant to the question (those you name first), and a commentary cited as [Gill on Romans 8:28] is read as that verse.
- Speakers: demons speaking (Mark 1:24, 5:7, Luke 8:28) are now recognised.


## Update BE-28
- Opening a second extra panel (map, passage guide/right-hand panel, Reference) now shoves the first one over instead of covering it, so the map and the passage notes can be seen together. Two side by side at most; a third closes the oldest. Drag the divider to resize.

## Update BE-29 (map filters)
- When you restrict by chapter, passage range, ESV section heading, book, era, person, the timeline period or visible years, or an Ask scope set to "only", the map now shows only the places in that restriction. A chip on the map says what is shown and offers "show all". Empty results show a clear note. Journey lines, regions and the place list follow the filter.

## Update BE-30 (source flags on contested readings)
- The contested readings now come from the accuracy reviewer's source-checked list (tags v2, 2026-12-13). All 477 readings are kept.
- In the readings drawer, a source that could not be verified, or that is a wrong attribution, has a red "Source could not be verified" / "Wrong attribution" marker with the reason and the evidence. A source that supports only part of the reading has a yellow "Partly supported" marker. Nothing is hidden.
- A verse whose readings include a red-flagged source shows a small red dot on its ⚖ badge.
- 11 source references were corrected (for example the Mekhilta section); the drawer shows the old reference next to the new one.
- AI answers that use contested readings with a flagged source end with a "Source flags on the contested readings used here" note, added by the app, so a flagged source is never presented as verified.


## What's new: graphics views (BE-27, 2026-12-13)
- Tools ▾ > Graphs: cross-reference arcs, quotations and fulfilments, passage network, people and places, heatmaps (word, theme, topic). See Study panels help.
- Timeline redrawn on one screen with smooth zoom; Family is now a tree with "line to" (Classic and List views kept).
- Map: journey playback (▶ Play). Study-Bible images: scroll to zoom, drag to pan, Fit, 1:1.
- Ask: a slim moving bar while the model works; cited verses fade in. Gentle fades when panels and menus open (off when Windows "reduce motion" is on).
- The graphics card is used only while a graph is open and released when it closes, so it does not compete with the local AI. Without WebGL2 the same views draw in 2D.

## Update BE-32 (hear the alternate language)
- New "🔊 Hear" button and Speed setting in the Alternate language pane, plus "Hear in alternate language" in the reader selection menu. Reads the current verse or selected range in the selected alternate language, highlights the verse, stops on Stop or navigation. Uses Windows voices first (male preferred), then the optional bundled voice pack, and shows a clear message when no voice exists.

## Optional voice pack (Windows, 2026.12.15)
- The optional voice pack goes in `tts-voices\` next to `app\` (not inside `app\`, and not through `updates\`). It adds local Hebrew (Piper, male, modern pronunciation), Greek (Piper, female, modern pronunciation) and Latin (eSpeak NG) voices for the Hear button when Windows has no voice for that language.
- It holds Python wheels for Python 3.11 (`tts-voices\site\`) and Python 3.12 (`tts-voices\site-cp312\`); the app picks the matching one. Remove the pack by deleting `tts-voices\`.
- Licences: see `tts-voices\licenses\LICENCES.txt` (Hebrew voice non-commercial only; Piper and eSpeak NG GPL-3.0; Greek voice CC0).

## Slower read-aloud speeds (2026.12.16)
- The Speed list in the Alternate language pane now also has "slower (0.5×)" and "very slow (0.4×)", below the old slowest 0.6×. They work for Hebrew, Greek and Latin, with the bundled voices and with Windows voices.
- The chosen speed is remembered separately for each language (Hebrew, Greek, Latin). A speed saved before this change stays the starting speed for any language not yet set.
- Latin uses eSpeak NG, which cannot speak slower than about 85 words a minute, so at 0.5× and 0.4× the Latin audio is slowed further afterwards without changing the pitch.

## LatinLingo Latin voice and single-word speaker icons (2026.12.16)
- Latin read-aloud now uses the LatinLingo voice (restored classical pronunciation) once the small LatinLingo voice-pack add-on is installed. If it is missing or fails to load, Latin falls back to eSpeak NG. The speed setting, including 0.5x and 0.4x, works with LatinLingo. The voice status (/api/tts/status) names the Latin engine in use.
- In the Alternate language pane, each Hebrew or Greek word now has a small speaker icon right next to its Strong's number (or its word-number cell). Click the icon, or focus it with Tab and press Enter, to hear that one word in that language, at the speed saved for that language. Clicking the number itself does what it did before (for example, it opens the Strong's concordance).
- The Latin (Vulgate) text has no word numbers, so a small speaker icon follows each Latin word.
