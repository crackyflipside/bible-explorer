# Data licenses

This copy ships the application and empty private-layer schemas. Generated databases are rebuilt locally from the sources below. Each source keeps its own license. See `LICENSES.md` for the detailed source notes.

## Included sources (public domain or openly licensed)

| Source | Used for | License | Attribution |
|---|---|---|---|
| King James Version (eBible.org) | English text | Public domain | none required |
| American Standard Version (eBible.org) | English text | Public domain | none required |
| World English Bible (eBible.org) | English text | Public domain | none required |
| STEPBible TAHOT / TAGNT and lexicons | Hebrew and Greek words, Strong's numbers, morphology | CC BY 4.0 | STEPBible.org |
| Open Scriptures Hebrew Bible (morphhb) | Hebrew morphology | Public domain text; CC BY 4.0 morphology | Open Scriptures |
| SBL Greek New Testament | Greek text | CC BY 4.0 | SBLGNT, Society of Biblical Literature and Logos Bible Software |
| MorphGNT | Greek morphology | CC BY-SA 3.0 | MorphGNT |
| Strong's dictionaries | Lexicon | Public domain | none required |
| OpenBible.info cross references | Cross references | CC BY | OpenBible.info |
| OpenBible.info Bible Geocoding | Place locations | CC BY 4.0 | OpenBible.info |
| Theographic Bible Metadata | People, places, events | CC BY-SA 4.0 | Theographic |
| Pleiades | Ancient place identifiers | CC BY 3.0 | Pleiades |
| Natural Earth | Map base | Public domain | none required |
| Leaflet | Map library | BSD 2-Clause | Leaflet notice kept with the files |
| LatinLingo | Latin read-aloud | MIT | notice in `app/latinlingo/LICENSE` |
| Easton, Smith, ISBE, Hitchcock, Nave, Torrey, Catholic Encyclopedia, Schaff, American Tract Society | Reference dictionaries | Public domain | none required |
| Matthew Henry Commentary, Jamieson-Fausset-Brown | Commentary | Public domain | none required |

Share-alike sources (MorphGNT CC BY-SA 3.0, Theographic CC BY-SA 4.0) must keep the same license if their data is redistributed.

## Not included

| Source | Reason |
|---|---|
| ESV text and ESV Study Bible notes, articles, media (Crossway) | Copyrighted. Only empty schemas ship. |
| Tyndale Open Bible Dictionary (CC BY-SA 4.0) | Many entries quote the copyrighted NLT. Left out. |
| Gill's Exposition module | The module file states no license of its own. Left out until the license is clear. |
| Generated databases (`data/*.sqlite`) | Large and rebuildable. Gitignored. |
| User documents imported into the Content Library | Belong to the user and stay in `data-private/`. |

## User imports

Documents you import are recorded with the license you declare, or "personal use" if you declare none. They are stored only in `data-private/library.sqlite`.

## Optional voice pack (not in the repository)

The Hear button uses a voice from the browser or Windows first. If none exists for Hebrew, Greek or Latin, it can use an optional voice pack in `tts-voices/`. The pack is not committed. `voice-packs.json` lists it with its SHA256; the app downloads it over HTTPS only when you press Download, or installs a zip you choose, and checks the checksum before extracting.

| Component | Use | License |
|---|---|---|
| Piper voice `el_GR-rapunzelina-medium` | Greek read-aloud | CC0. The model card (rhasspy/piper-voices) gives the dataset license as CC0. |
| eSpeak NG 1.52.0 | Hebrew read-aloud, Greek and Latin fallback | GPL-3.0-or-later |
| piper-tts 1.9.2 | Runs the Piper voice | GPL-3.0-or-later |
| LatinLingo Paradee-8M | Latin read-aloud | MIT |
| ONNX Runtime, NumPy, protobuf, flatbuffers, packaging, pathvalidate | Libraries used by Piper | MIT, BSD, Apache-2.0 |

Not included: Piper voice `he_IL-saspeech-medium` (Hebrew). Its model card points to the SASPEECH dataset (OpenSLR SLR134), which is under a custom non-commercial license held by the Israeli Public Broadcast Corporation. It is left out of the public voice pack; Hebrew uses eSpeak NG instead.
