# Sources and licenses

Checked 2026-12-08 (America/New_York). Full sha256 values are in `data-src/SHA256SUMS`; `data-src/fetch.sh` re-downloads exactly these pinned files (GitHub tarballs by commit hash; eBible/OpenBible files have no version tag, so they are pinned by sha256 and fetch date). Every row in `data/bible.sqlite` carries a `source_id` pointing at the `source` table, which repeats this information.

| Source | License | URL | Pinned version | sha256 (prefix) | Attribution to show |
|---|---|---|---|---|---|
| King James Version (1769 text, protocanon) - eBible.org eng-kjv2006 VPL | Public Domain (outside the UK; Crown letters patent apply in the UK) | https://ebible.org/Scriptures/eng-kjv2006_vpl.zip | fetched 2026-12-08 | `47722e465ca2aec2…` | King James Version, public domain; text file courtesy of eBible.org. |
| American Standard Version (1901) - eBible.org eng-asv VPL | Public Domain | https://ebible.org/Scriptures/eng-asv_vpl.zip | fetched 2026-12-08 | `7102251c55f754e4…` | American Standard Version (1901), public domain; courtesy of eBible.org. |
| World English Bible - eBible.org eng-web VPL | Public Domain ("World English Bible" is a trademark of eBible.org) | https://ebible.org/Scriptures/eng-web_vpl.zip | fetched 2026-12-08 | `7101ebad4b893aef…` | World English Bible (WEB), public domain; WEB is a trademark of eBible.org. |
| STEPBible TAHOT - Translators Amalgamated Hebrew OT (Leningrad text, extended Strong's, morphology) | CC BY 4.0 | https://github.com/STEPBible/STEPBible-Data | commit 5de0a47f35f0fc13dfe1430d104e5db8a4285f9c | `c17a68913dce12c4…` | Data from STEP Bible (www.STEPBible.org), Tyndale House Cambridge, CC BY 4.0. Hebrew lemma/morphology based on the Open Scriptures Hebrew Bible. |
| STEPBible TAGNT - Translators Amalgamated Greek NT (NA/TR/Byz editions, Strong's, morphology) | CC BY 4.0 | https://github.com/STEPBible/STEPBible-Data | commit 5de0a47f35f0fc13dfe1430d104e5db8a4285f9c | `c17a68913dce12c4…` | Data from STEP Bible (www.STEPBible.org), Tyndale House Cambridge, CC BY 4.0. |
| STEPBible TBESH - Brief lexicon of Extended Strong's for Hebrew | CC BY 4.0 | https://github.com/STEPBible/STEPBible-Data | commit 5de0a47f35f0fc13dfe1430d104e5db8a4285f9c | `c17a68913dce12c4…` | Data from STEP Bible (www.STEPBible.org), CC BY 4.0 (abridged from BDB/Strong's). |
| STEPBible TBESG - Brief lexicon of Extended Strong's for Greek | CC BY 4.0 | https://github.com/STEPBible/STEPBible-Data | commit 5de0a47f35f0fc13dfe1430d104e5db8a4285f9c | `c17a68913dce12c4…` | Data from STEP Bible (www.STEPBible.org), CC BY 4.0 (abridged from Abbott-Smith/Strong's). |
| OpenBible.info cross references (Treasury of Scripture Knowledge + votes) | CC BY (Creative Commons Attribution) | https://a.openbible.info/data/cross-references.zip | file header dated 2026-12-07; fetched 2026-12-08 | `ec8144fd34f09d0f…` | Cross references from OpenBible.info (www.openbible.info), CC BY. |
| Open Scriptures Hebrew Bible (WLC + lemma/morphology), OSIS XML | WLC text Public Domain; lemma and morphology CC BY 4.0 | https://github.com/openscriptures/morphhb | commit db6c5c9b46b8f39346f10915ddb1a70dcd429901 (release v.2.2 line) | `e1d35063a29bbfa3…` | Original work of the Open Scriptures Hebrew Bible available at https://github.com/openscriptures/morphhb |
| MorphGNT SBLGNT (SBL Greek NT + MorphGNT parsing/lemmas) | SBLGNT text CC BY 4.0 (sblgnt.com/license); MorphGNT analysis CC BY-SA 3.0 | https://github.com/morphgnt/sblgnt | commit aaed91e57c8e4a8dc9a2383e129ca5e75fe6393d (tag 6.12) | `e760c941eebae0eb…` | SBLGNT (c) 2010 Society of Biblical Literature and Logos Bible Software, CC BY 4.0; Tauber, J. K., ed. MorphGNT: SBLGNT Edition, CC BY-SA 3.0. |
| Strong's Hebrew and Greek dictionaries (Open Scriptures XML/JS) | Strong's (1890) Public Domain; check repo files for per-file notes (no top-level LICENSE file at this commit) | https://github.com/openscriptures/strongs | commit 0acd2f251c2d35ff8db2dece4e0593979d3ac223 | `9f628453168566be…` | James Strong, Exhaustive Concordance dictionaries (1890), public domain; digitized by Open Scriptures. |
| Theographic Bible Metadata (people, places, events, periods) | CC BY-SA 4.0 | https://github.com/robertrouse/theographic-bible-metadata | commit 4886c5adb73e2237463cc35d3e97cb4a8614fabd | `d7884f25d948035a…` | Theographic Bible Metadata by Robert Rouse (viz.bible), CC BY-SA 4.0. |
| OpenBible.info Bible Geocoding Data | CC BY 4.0 | https://github.com/openbibleinfo/Bible-Geocoding-Data | commit 7eb18a5ee62f27b9b93bd6689ea272d76dd23b8f | `edc30458fe73c469…` | Bible geocoding data from OpenBible.info, CC BY 4.0. |

## Imported into data/bible.sqlite now
KJV, ASV, WEB (66 books), STEPBible TAHOT + TAGNT words (Hebrew/Greek with extended Strong's + morphology), TBESH + TBESG lexicons, OpenBible cross references.
Downloaded but not yet imported (phase 2): OSHB morphhb, MorphGNT SBLGNT, Open Scriptures Strong's, Theographic (people/places/events), OpenBible geocoding.

## Share-alike and attribution duties
- CC BY sources (STEPBible, OSHB, SBLGNT, OpenBible): credit as in the table; the app shows credits under each panel and in Sources & licenses.
- CC BY-SA sources (MorphGNT analysis, Theographic): anything we derive from them and ever share must stay CC BY-SA. This app is private, so nothing is shared.
- KJV: public domain outside the UK (Crown letters patent apply inside the UK). WEB: public domain; "World English Bible" is an eBible.org trademark.

## Copyrighted translations (NOT stored here, never in a repo, template or skill)
- **ESV** (Crossway): live from api.esv.org with `ESV_API_KEY`, under the ESV API conditions: https://api.esv.org/ (copy saved in notes/esv-api-terms-2026-12-08.html). See SCHEMA.md "ESV storage" and PLAN.md.
- **Names of God Bible (NOG)** / **GOD'S WORD (GW)**: no licensed API found; see PLAN.md "Names of God Bible". Not stored.

## Box-only tooling (not shipped to the PC)
- Ollama v0.40.21 Linux (MIT), `ollama-linux-amd64.tar.zst` sha256 cd138f8e33433ad7d5c227859e7dc04f6333e69fb1ad1729da5d972602064d7b (GitHub release asset digest), CPU libraries only, in box-ollama/.
- Model qwen3.5:2b (Apache 2.0 per its Ollama license layer), blobs verified against the registry manifest digests; model blob sha256:e8bf47d40c5ba68baf8f3e503ee36710da6e8641cb0a670a508cff5b3f0cfbf7.
- Python package zstandard==0.23.0 in venv-tools/ (only to unpack the Ollama archive).

## ESV Study Bible (Crossway, 2016 ePub) – personal use, owner's purchased copy
- What: the owner's own DRM-free ePub (`ESV Study Bible - Crossway - 2016.epub`, sha256 979f95f69526efd145c30877baabfab22cea31880e1d37549852ea78f2251ca4), copied once (read-only) from his Desktop to `data-private/esvsb.epub` on 2026-12-08 at his request.
- License: Copyright © Crossway. **Personal, non-public use only, owner's purchased copy.** ESV text, headings, footnotes, cross-references, study notes, articles, charts, maps and images stay in `data-private/` (git-ignored, mode 700) and in `data-private/ontology-esv.sqlite`. Never in `data/`, templates, skills, memory, public pages, exports or anything shared.
- Attribution in the app: every fact drawn from the study notes or charts is shown as "ESV Study Bible (Crossway)"; scholarly views in notes are shown as that source's interpretation, never as plain fact.

## Map (data/geo.sqlite, app/geo.py, app/static/map.js) – added 2026-12-08
Built by `python3 ontology/geo_build.py` from open data only (no ESV). Every row in `data/geo.sqlite` has a `source_id`; the `source` table there repeats name, license, version, file and sha256. Downloads are pinned in `data-src/geo/SHA256SUMS`.

| Source | License | Pinned version | sha256 (prefix) | Attribution shown |
|---|---|---|---|---|
| OpenBible.info Bible Geocoding Data (identifications, confidence scores, areas/lines) | CC BY 4.0; geometry credited to OpenStreetMap is ODbL | commit 7eb18a5ee62f27b9b93bd6689ea272d76dd23b8f | `edc30458fe73c469…` | Bible geocoding data from OpenBible.info, CC BY 4.0 (OSM-derived shapes © OpenStreetMap contributors, ODbL) |
| Theographic Bible Metadata (place coordinates) | CC BY-SA 4.0 | commit 4886c5adb73e2237463cc35d3e97cb4a8614fabd | `d7884f25d948035a…` | Theographic Bible Metadata by Robert Rouse, CC BY-SA 4.0 |
| Pleiades gazetteer (places + names CSV dumps) | CC BY 3.0 (US) | dumps fetched 2026-12-08 (atlantides.org/downloads/pleiades/dumps) | places `85c81e7982d33668…`, names `7136b9f3ceaaf921…` | Pleiades, https://pleiades.stoa.org, CC BY 3.0 |
| Natural Earth vectors (land, coast, lakes, rivers, countries, seas, regions) – offline basemap | Public domain | github.com/nvkelso/natural-earth-vector commit ca96624a56bd078437bca8184e78163e5039ad19 | see SHA256SUMS | Made with Natural Earth |
| Leaflet 1.9.4 (vendored in app/static/vendor/leaflet, no CDN) | BSD-2-Clause | npm leaflet-1.9.4.tgz (integrity sha512 verified) | tgz `84c65a256e506578…`, leaflet.js `db49d009…` (same file as the UAP explorer) | © Leaflet contributors |
| Curated scholar/tradition attributions for disputed sites (ontology/geo/curated_attributions.json) | written for this project; names only, no coordinates | geo-1.0.0 | – | shown as "curated attribution" |
| Grok name matches (ontology/geo/grok_matches.jsonl) | matches names to Pleiades/OpenBible entries only; never invents coordinates | geo-1.0.0 | – | method `grok_match` |

### Remote map tiles (fetched only for the visible view, through the app's own proxy /geo/tile/…; never bulk-downloaded)
Layers are defined in `app/geo_config.json`; the map shows the attribution of every active layer.
| Layer | License / terms (checked 2026-12-08) | Default | Cached |
|---|---|---|---|
| Sentinel-2 cloudless 2016 (EOX, s2cloudless_3857) | CC BY 4.0 – "EOxCloudless by EOX IT Services GmbH (Contains modified Copernicus Sentinel data 2016 & 2017)". EOX asks users to cache locally and avoid bursts. | **default satellite** | yes |
| Sentinel-2 cloudless 2024 (EOX) | CC BY-NC-SA 4.0 (2018+ editions): personal, non-commercial use only – fits this private app | optional | yes |
| NASA GIBS VIIRS / MODIS true colour | NASA open data, no restrictions; credit NASA EOSDIS GIBS | optional | yes |
| ETOPO 2022 hillshade (NOAA NCEI) | US Government public domain | overlay, off | yes |
| GEBCO grid (WMS) | public domain, attribution requested ("GEBCO Compilation Group (2024) GEBCO Grid") | overlay, off | yes |
| AWS Terrain Tiles (terrarium) – elevation readout and profiles | open data, various licences (SRTM, GMTED, ETOPO1 …), see tilezen/joerd attribution | used on click / profile | yes |
| Esri World Imagery / Transportation | Esri Terms of Use (may need an ArcGIS account) | **off** (enabled:false) | never |
US-only layers from the UAP explorer were left out.
Tile cache: `data-private/tile-cache.sqlite`, LRU, capped at 400 MB (`tile_cache.max_mb`), only tiles you viewed, only layers whose terms allow caching. Private, never packaged or shared. When tiles fail the map falls back to the offline Natural Earth basemap.
Google Maps / Google Earth / OpenStreetMap / EO Browser links send only coordinates. KML/GPX export contains place names, coordinates, tiers, sources and verse references only – never ESV text.
ESV Study Bible maps: the place panel only links to the private gallery images already in `data-private/`; nothing from them is copied into `data/geo.sqlite`.

## Reference reader (data/reference.sqlite, app/ref.py, app/wiki.py) – added 2026-12-08
Built by `python3 ontology/ref_build.py` (~11 s, 53.5 MB). Dictionary modules are CrossWire SWORD downloads pinned in `data-src/ref/SHA256SUMS`; every entry row carries its `source_id`, and every link row its `method`, `confidence` and `evidence`.

| Source | License | Pinned version | sha256 | Shown as |
|---|---|---|---|---|
| Easton's Bible Dictionary (M. G. Easton, 1897) | Public domain | SWORD Easton 2.0.1 | `f6dd054554764e2e…` | 19th-century reference work; interpretation |
| Smith's Bible Dictionary (William Smith, 1863/1884) | Public domain | SWORD Smith 1.3 | `88a2c2d11f70b248…` | same |
| International Standard Bible Encyclopedia (James Orr, ed., 1915) | Public domain | SWORD ISBE 2.2 | `4de747545d9c349a…` | early 20th-century reference work; interpretation |
| Hitchcock's Bible Names Dictionary (1869) | Public domain | SWORD Hitchcock 2.0 | `1c22a6482246274f…` | "name meaning" (traditional etymologies, many doubtful) |
| Nave's Topical Bible (Orville J. Nave, 1905) | Public domain | SWORD Nave 3.0 | `52d9b7cde04c2abb…` | topical index |
| Torrey's New Topical Textbook (R. A. Torrey, 1897) | Public domain (module notes no copyright notice) | SWORD Torrey 1.3 | `9db6e3f1720f868c…` | topical index |
| Tyndale Open Bible Dictionary (Tyndale House Publishers, release 1.6, 2023) – BE-9 | **CC BY-SA 4.0**, Copyright (C) 2023 Tyndale House Publishers. Required credit, stored in the source row and shown in the reader footer: "Adapted from Tyndale Open Bible Dictionary. The original work by Tyndale House Publishers is available for free at http://www.tyndaleopenresources.com. CC BY-SA 4.0." Changes: markup converted to the app's HTML subset; text boxes and charts inlined; picture/map includes replaced by captions (images are not in the download); verse links mapped to OSIS codes; "*" markers on titles removed. Any copy shared outside this private app must stay CC BY-SA 4.0 with this credit. Bible quotations marked "nlt" inside entries are New Living Translation text (Tyndale House, copyrighted) as printed in the dictionary; used only inside this private, non-public app. | TyndaleOpenBibleDictionary.zip | `10758ea00dbea7540f9337e43e59c8e4000295c1261e3426bab6f31c31dcff5b` | modern reference work (2023, evangelical); interpretation |
| Catholic Encyclopedia (Robert Appleton Company, 1907-1913), Bible-relevant articles only (558 of 568 selected; 10 Wikisource stubs/hub/incomplete pages left out) – BE-9 | Public domain (published 1907-1913). Wikisource transcription: Wikisource formatting is CC BY-SA 4.0. Changes: wikitext converted to the app's HTML subset; navigation header removed (the article's contributor is kept in a line at the end); articles whose text sits only on ProofreadPage scan pages are assembled from those pages (noinclude blocks and running headers removed). | English Wikisource dump 2026-12-01: wikisource_catholic_encyclopedia_1913_pages.xml + wikisource_catholic_encyclopedia_scan_pages.xml | `3053c5e852b73044edabc4889384362cba9b6eb1befdeaa79815a9c327143ecd`, `3a2334dff6d118e19d5a33238f5416387dab21d75fa16d1a11fa34436361c71e` | Catholic perspective, early 20th century; interpretation |
| Schaff's Dictionary of the Bible (Philip Schaff, ed., 3rd ed., American Sunday-School Union, 1880) – BE-9 | Public domain (the CCEL ThML header says "Public Domain"). Dataset packaging by neuu-org: CC BY 4.0. Changes: ThML converted to the app's HTML subset; images, front matter and indexes left out. | schaff_dictionary_of_the_bible_1880.xml (neuu-org/bible-dictionary-dataset, file named hastings_dict_bible.xml) | `40a5c8aee33505bb38627c3deeb4875301b0b914584487ddc8c146bce665bd9f` | 19th-century reference work (1880); interpretation |
| American Tract Society Bible Dictionary (W. W. Rand, ed., 1859) – BE-9 | Public domain (SWORD module AmTract 1.1: DistributionLicense=Public Domain). Changes: markup converted; plain-text verse references linked. | SWORD AmTract 1.1 (AmTract.zip) | `ef921a77d299648acfeaadffda4c58fd31a8d0771d59fe8f3d5f39204500ea4c` | 19th-century reference work (1859); interpretation |
| Wikipedia (English) article text | CC BY-SA 4.0 | read on demand, never bulk-downloaded | – | "From Wikipedia, CC BY-SA 4.0" + "Open on Wikipedia" link on every article |
| Wikidata QIDs / sitelinks (via OpenBible.info and the Wikidata API) | CC0 | 2026-12-08 | – | link provenance only |

- BE-9 (2026-12-08): the four rows marked BE-9 were added to `data/reference.sqlite` by the additive importer `python3 ontology/be9/import_be9.py --db data/reference.sqlite` (inserts only; refuses to import a source twice). Their downloads are pinned in `data-src/ref/be9/SHA256SUMS`. Do not rebuild `reference.sqlite` with `ontology/ref_build.py` unless the BE-9 import is re-run afterwards (a rebuild keeps only the six CrossWire works).
- Wikipedia: fetched one article at a time when the user opens it, by the app's own server (User-Agent `BibleExplorerPrivate/1.0 …`, at most one request per second, honours Retry-After), sanitized (no scripts, styles, images, forms), cached only in `data-private/wiki-cache.sqlite` (LRU, 80 MB cap, 30-day refresh). The cache is private, protected from updates and never packaged. Only article titles (links) ship in `data/reference.sqlite`, never article text.
- The Ask AI uses dictionary excerpts as evidence labelled "Reference (19th/early-20th-century interpretation)" with the entry named; Wikipedia text is not used as AI evidence.
- Copyrighted reference sites are link-outs only (opened in the browser, never fetched or stored): BibleHub topical pages, Bible Gateway Encyclopedia of the Bible, BiblePlaces.com search, OpenBible.info place pages.

## Contested readings (src:accuracy-review, 2026-12-08)
- `src:accuracy-review` = the accuracy reviewer's review "contested-tags" (477 tags: status, attributed readings, key verses, sources). It is an internal review product written by this project's own reviewer; it contains no ESV or other copyrighted Bible text, only short summaries, verse references and bibliographic citations. Its citations were written from memory; `ontology/fixes/interp_verify.py` and `interp_manual.py` check each against a fetched public page or the app's own data (public-domain or openly licensed pages only: vatican.va, sefaria.org, newadvent.org, opc.org, papalencyclicals.net, Open Library, Crossref, Wikipedia, OpenBible.info CC BY). Fetched pages are not stored in the app; only the verdict, the level checked and the URL are. Readings are interpretations, attributed, not facts.


## Speaker tags (BE-25b, added 2026-12-12)
| Source | License | URL | Fetched | sha256 |
|---|---|---|---|---|
| World English Bible USFM (words-of-Christ wj markup) - eBible.org eng-web_usfm | Public Domain ("World English Bible" is an eBible.org trademark) | https://ebible.org/Scriptures/eng-web_usfm.zip | 2026-12-12 | 984d0b408d89bad316f591e10f333b6f8184462fba6e57cd9de557970c7c5fc1 |

God/angel/Angel of the LORD/Satan tags in data/speakers.json are this app's own rule-based pass (tools/build_speakers.py) over the public-domain WEB text; they are marked provisional. MACULA/Clear Bible and STEPBible speaker annotations were not imported in this pass.


## Commentaries (BE-26b, added 2026-12-12)
| Source | License | URL | Fetched | sha256 |
|---|---|---|---|---|
| Matthew Henry's Complete Commentary (CrossWire SWORD module MHC 2.2, prepared from CCEL) | Public Domain (module DistributionLicense=Public Domain; 'Public Domain--Copy Freely') | https://crosswire.org/ftpmirror/pub/sword/packages/rawzip/MHC.zip | 2026-12-12 | 6bcb936873ca144e317805e5c1677940fd86e2403f7c14517752e44f25c8882b |
| Jamieson, Fausset and Brown, Commentary Critical and Explanatory (1871) (CrossWire SWORD module JFB 3.0) | Public Domain (module DistributionLicense=Public Domain) | https://crosswire.org/ftpmirror/pub/sword/packages/rawzip/JFB.zip | 2026-12-12 | 6289a334d02d22cb2ace53e3a5f49946ed0dbf66c3168f2d4a20e64fd5542f3e |

| John Gill's Exposition of the Entire Bible (MySword module gill.cmt.mybible v1.1.2, 2022-07-06, compiled by Costas Stergiou) | Text public domain (John Gill, d. 1771). The module file states no license of its own (Details table: none); distributed free on mysword.info. Treated as public-domain text; remove data row source_id='gill' if a formal license is required. | https://mysword-bible.info/download/getfile.php?file=gill.cmt.mybible.gz | 2026-12-12 | gz f65f5117eed0e21aa9e97e1fbb3a175e5c8eb8c456a6c751685603e4537ed43d; unpacked ae5eb8ff358137396d9c78a8f8db5ea5f36c7153dbca459dd0eb2a61784e40f0 |

Gill is not in the current CrossWire repository (gill.zip returned 404 on the main, ftp and bible.org paths, 2026-12-12). Chapter and book introductions in the Gill module (1,115 entries) are not imported; verse comments (31,090) are.
- BE-30 (2026-12-13): re-imported from the accuracy reviewer's `tags.v2.jsonl` (same 477 tags; copy `ontology/fixes/interp-tags.accuracy-review-v2-2026-12-13.jsonl`, sha256 dd5e872b707f..., recorded in `src:accuracy-review`). v2 adds the accuracy reviewer's source-check result per source: `check_status` (verified / corrected / unverifiable / wrong / unchecked), red flags (10 sources on 9 tags: unverifiable or wrong attribution) and yellow flags (23 sources: partly supported), plus 11 corrected locators with the old value in `original_locator`. Flags are stored with the source and shown in the readings drawer and in AI answers; nothing is removed. Same provenance and licence status as above (internal review record, no third-party text).


## Graphics views (BE-27, 2026-12-13)
No third-party library was added. The WebGL2 renderer, force layout, tree layout and heatmaps in app/static/viz.js and app/static/viz-extra.js (server side: app/viz.py) were written for this project; no CDN, nothing downloaded at runtime. They draw only open data already listed above (OpenBible.info cross references CC BY; Theographic CC BY-SA 4.0; STEPBible CC BY 4.0; Nave's and Torrey's, public domain; app ontology links with their own source, method and confidence). No ESV text is drawn into any graph; verse text appears only in the usual hover previews.

## Latin read-aloud: LatinLingo Classical Latin TTS (added 2026-12-16)
- Model: Paradee-8M ONNX (paradee_latin_int8.onnx, 8,491,342 bytes, sha256 c2ebbba29361c96216b0d22b77ca843ec81778e4c425eb28dbfc85d05d3aecb2) and config.json, from https://huggingface.co/tlousky/latinlingo-classical-latin-tts at revision 502e398ccc14a229bd68497e925c1c04d7059e2d. Installed by the voice-pack add-on into tts-voices/latinlingo/.
- Code: g2p.py and long_form.py from https://github.com/Tlousky/classical-latin-tts at commit a9463511f3fd9abe7c647b49130a911abeda48fd, copied into app/latinlingo/. long_form.py was trimmed to the Paradee path (the unused PyTorch/Kokoro imports and synth_kokoro_chunk were removed); g2p.py is unchanged.
- License: MIT, Copyright (c) 2026 Tlousky. The full notice is in app/latinlingo/LICENSE. Runs on CPU with numpy and onnxruntime, which are already in the voice pack; no new packages were added.
- eSpeak NG stays as the Latin fallback if LatinLingo is not installed or fails to load.
