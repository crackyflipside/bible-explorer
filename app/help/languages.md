# Languages: interface language, AI output language, translations, language packs, AI Translation

## Interface language
Open Settings. Under Language, choose the Interface language. The list shows about 30 languages by their native name, including English, Spanish, French, Portuguese, German, Chinese (Simplified and Traditional), Japanese, Korean, Hindi, Vietnamese, Thai, Indonesian, Russian, Arabic, Persian (Farsi), Urdu and modern Hebrew. You can also type any custom language code, such as pt-BR, and press Use code.

The change applies right away, without reloading. Menus, tabs, panel titles, buttons, tooltips, book names in lists and navigation, and headings follow the language. Arabic, Persian, Urdu and Hebrew use a right-to-left layout. Verse references and quoted Bible text keep their own direction.

Bible verse text is never translated by the interface language. Each translation stays as its source gives it, with its name shown.

"Hebrew (modern)" in the language list is the modern language used for the interface and commentary. It is not the biblical Hebrew source text shown in the Alternate language pane.

## AI output language
The AI output language is separate. Choose "Same as interface language" or a specific language. It applies to Ask, Help chat and the other AI answers. The model is told to answer in that language, to keep verse references exactly as labelled in Sources, and to quote Bible text exactly as the source translation gives it, naming the translation. Quoted scripture is never machine-translated.

## Translations tool
Settings, then Translations tool. You can:
- add a language (it starts as a copy of English),
- edit or override any string,
- show only untranslated keys,
- export or import a catalog as JSON,
- draft missing strings with the local AI. Drafts are marked "machine draft" until you accept them.
- edit localized display names for people, places, events and themes (Data display names). Until a name is localized, the English name is shown.

Spanish is the first full interface translation.

## Command palette
Press Ctrl+K or the Go to… button. Type a screen or control name in the interface language or in English; both match. Press Enter to open it.

## AI Translation (AIT)
AIT is a new Bible column: "AI Translation (machine, from Hebrew/Greek + KJV)". Tick AIT in the translation checkboxes. Its language follows the interface language.

It is generated one chapter at a time with the local AI when you press Translate this chapter. Regenerate chapter makes it again. Batch… translates more chapters in the background, with pause and stop.

Inputs are only the original-language words (with Strong's numbers and morphology) and the KJV. ESV is never used. AIT is machine translation and interpretation, not a published Bible, and it is labelled that way. The ⓘ button on a verse shows AIT next to the KJV and the original-language words.

Profile & glossary holds a style guide and a glossary of term choices by Strong's number for each language. The glossary grows as chapters are translated. You can edit entries and lock them.

AIT also writes its own section headings in the selected language. When the interface is not English, those headings are shown instead of the study Bible headings, which are not translated.

## Commentary translation
When the interface language is not English, public-domain commentary (Matthew Henry and Jamieson, Fausset and Brown) can be shown in that language if a translation is available from a language pack or was made earlier. Otherwise press Translate with local AI. The translation is labelled "Machine translation (AI)", and Show original switches back. Gill and ESV Study Bible notes are not translated.

## Language packs
Settings, then Language packs. Optional packs add commentary translations for one language each. Nothing is downloaded until you press Download. The download uses HTTPS, and the SHA-256 checksum is checked before import. Each installed language shows its size and can be uninstalled on its own. The manifest address can be changed. See data/i18n/README.md.
