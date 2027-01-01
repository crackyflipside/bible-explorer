# Language files (data/i18n)

This folder holds one SQLite file per language. The base app ships with no language packs; files appear when a pack is installed or when the app generates a translation.

## Files and naming

| File | What it is |
|---|---|
| commentary_<lang>.sqlite | Machine translations (AI) of public-domain commentary for one language. Installed from a language pack, or written by the app when you translate commentary on demand. |
| ait_<lang>.sqlite | Cache of the AIT Bible ("AI Translation (machine, from Hebrew/Greek + KJV)") for one language, plus that language's translation profile and glossary. |
| installed.json | Records of installed packs: version, SHA-256, size, rows, sources, install time. |
| README.md | This file. |

Interface catalogs are not here: they live in app/locale/<lang>.json (English source: app/locale/en.json; shipped Spanish: app/locale/es.json). User edits, overrides and machine drafts are private user data in the private data folder (i18n/).

Language codes are BCP-47: es, pt, fr, de, zh-Hans, zh-Hant, ja, ko, hi, vi, th, id, ar, fa, ur, ru, he, and any custom code. The file name uses the code as written, for example commentary_zh-Hans.sqlite.

The app discovers installed languages by scanning this folder and opens only the file of the active language.

## Tables

commentary_<lang>.sqlite
- translation(comment_id, lang, text, model, profile_version, source_hash, created_at, engine, label, pack)
  - comment_id: row id in the commentary database (data/commentary.sqlite).
  - model / engine: which model produced the text and how (local Ollama, optional Grok CLI, or pack).
  - profile_version: version of the language's translation profile when the text was made.
  - source_hash: fingerprint of the English source comment; if the source changes, the fingerprint no longer matches and the translation is treated as out of date.
  - label: "machine translation (AI)".
  - pack: 'pack' for rows imported from a language pack; empty for rows generated on this computer.
- translation_fts: full-text index over text, trigram tokenizer, so searches work for Chinese, Japanese, Korean and Thai as well as spaced languages.
- meta(k, v): lang, pack version, pack SHA-256, sources, license notes, install time, disclaimer.

ait_<lang>.sqlite
- ait_verse(lang, book, chapter, verse, osis, model, profile_version, source_hash, text, status, inputs, created_at). Key: (language, verse, model, profile version, source hash). One row per verse.
- ait_heading(lang, book, chapter, before_verse, model, profile_version, source_hash, text, created_at): section headings written by the model in its own words.
- ait_profile(lang, style_guide, version, updated_at): the adaptive style guide.
- ait_glossary(lang, strong, lemma, source_gloss, term, locked, origin, uses, updated_at): term choices by Strong's number; locked or user entries are never changed automatically.
- ait_run: generation log (status ok, misaligned or error).
- meta(k, v).

## On-demand cache and fingerprint invalidation

AIT is generated one chapter at a time when you ask. Each verse's source hash is computed from its original-language words (surface, Strong's, morphology) and its KJV text. A cached verse is used only if its source hash still matches, so a changed source silently drops the old machine translation instead of showing it. Changing the style guide or glossary raises the profile version; older rows stay readable but are marked as made with an older profile, and Regenerate chapter makes them again.

Inputs are only the original-language text with Strong's numbers and morphology, and the KJV (public domain). ESV and other copyrighted texts are never used as input or output. If the output does not line up verse by verse with the chapter, nothing is saved and the chapter is flagged.

## Sources and licenses

- Matthew Henry's Commentary (mhc): public domain.
- Jamieson, Fausset and Brown (jfb): public domain.
- Gill's exposition is excluded from translation entirely.
- ESV and ESV Study Bible notes are never translated or included.
- KJV, and the Hebrew/Greek texts with Strong's numbers (STEPBible, CC BY 4.0), are the AIT inputs.

## Disclaimer

All text in these files is machine translation (AI) and interpretation, not Scripture and not a published Bible translation. The app labels it that way and keeps the original available.

## Install and uninstall a pack

In the app: Settings, Language packs. Press "Check for packs" to read the manifest, then Download beside a language. Downloads use HTTPS only and start only when you press Download. The SHA-256 is checked before import; a mismatch rejects the pack. Only rows from Matthew Henry and JFB are imported. Uninstall removes that language's pack file.

Manually: copy commentary_<lang>.sqlite into this folder. To uninstall, delete commentary_<lang>.sqlite (and ait_<lang>.sqlite if you also want to clear that language's AIT cache).

## Rebuilding packs

python3 tools/build_language_packs.py --source-dir data/i18n --commentary data/commentary.sqlite --out <folder> [--version 2027.01.01]

--source-dir reads every commentary_<lang>.sqlite in the folder and writes one zip per language. Use --source <file> (repeatable) instead to pick single stores. If app/locale/<lang>.json exists, it is added to that language's zip as locale/<lang>.json.

It writes one zip per language (language-pack-<lang>-<version>.zip) and language-packs.json, the manifest with lang, version, URL, SHA-256, size, sources and license notes. Rows from sources other than Matthew Henry and JFB are left out. Nothing is uploaded by the tool.

## Files in a pack

Each language-pack-<lang>-<version>.zip holds commentary_<lang>.sqlite, README.md (a short note for that language: contents, sources, disclaimer, install and uninstall), manifest.json (that language's manifest entry), and locale/<lang>.json when an interface catalog exists.
