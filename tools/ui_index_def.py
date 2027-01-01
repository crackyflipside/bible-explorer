"""BE-39 UI index definition for Bible Explorer (modelled on Code Explorer runtime/app/ui_ontology.py).

Stable semantic ids for every screen ("screen") and focus area ("focus") of the web UI.
Docs, tutorials, help answers and screenshot scripts refer to these ids, never to raw CSS selectors;
tools/ui_index.py resolves an id (or alias / deprecated id) to its current selector and the steps to open it.
The rows are stored in data/ontology.sqlite (tables ui_node, ui_alias, ui_link, ui_shot) by tools/build_ui_index.py.

Maintenance rule: when a control is renamed, moved or removed, update its selector / screen here (or add an
alias or deprecated_to so old references keep resolving), then rebuild and run tools/audit_ui_index.py.

Step format (open_steps): {"click": <ui id>} | {"select_verse": true} | {"select_text": true} | {"key": "F1"}
                         | {"type": <ui id>, "text": "..."} | {"wait": <ui id>}
Labels and descriptions never contain ESV verse text or ESV Study Bible note text.
"""

UI_INDEX_VERSION = "ui-1.0.0"

S = {}   # screens
F = {}   # focus areas

def screen(id, label, selector, desc, parent=None, steps=None, nav=None, how="", aliases=(), shows=(), dynamic=False, fallback=None, title=None):
    S[id] = dict(label=label, selector=selector, description=desc, parent=parent, steps=steps or [], nav=nav,
                 how=how, aliases=list(aliases), shows=list(shows), dynamic=dynamic, fallback=fallback, title=title)

def focus(id, screen_, label, selector, desc, steps=None, aliases=(), shows=(), dynamic=False, fallback=None, how=""):
    F[id] = dict(screen=screen_, label=label, selector=selector, description=desc, steps=steps, nav=None,
                 how=how, aliases=list(aliases), shows=list(shows), dynamic=dynamic, fallback=fallback, title=None)

MENU_TOOLS = [{"click": "menu-tools-btn"}]
MENU_VERSE = [{"click": "menu-verse-btn"}]
MENU_VIEW = [{"click": "menu-view-btn"}]

# ---------------- persistent layout ----------------
screen("app", "Bible Explorer window", "body", "The whole app: title bar, toolbar, Books list, reader, side column, Ask panel, status bar.",
       how="Open the app in the browser (local test server http://127.0.0.1:8799).", aliases=["window", "main-window"],
       shows=["Book", "Chapter", "Verse"])
screen("title-bar", "Title bar", "#titlebar", "Brand, current reference breadcrumb, AI and ESV status chips, Reference, theme and Help buttons.",
       parent="app", aliases=["topbar", "header"], shows=[])
screen("toolbar", "Toolbar", "#toolbar", "Reference box (Go), translation checkboxes, Divine names checkbox, Gallery button, word search box.",
       parent="app", aliases=["nav-toolbar"], shows=["Verse"])
screen("books-list", "Books list", "#rail", "Left rail: Old and New Testament book lists; click a book, then a chapter.",
       parent="app", aliases=["books", "book-tree", "rail"], shows=["Book", "Chapter"])
screen("reader", "Reader", "#reader", "Centre panel: the open passage in the chosen translations, verse numbers, cross-reference counts, divine-name column; click a verse to select it.",
       parent="app", aliases=["passage", "text", "bible-text"], shows=["Verse", "Chapter", "Book", "DivineName"])
screen("side-column", "Side column", "#side", "Right column: five side tabs on top and the Alternate language panel below.",
       parent="app", aliases=["side", "right-column"], shows=[])
screen("side-tabs", "Side tabs", "#side-tabs", "Tab strip: Cross references, Study notes, Maps & media, People · places · events, Articles.",
       parent="side-column", aliases=["tabs"], shows=[])
screen("tab-cross-references", "Cross references tab", "#xref-panel", "Cross references of the selected verse (OpenBible.info, with votes) and a minimum-votes filter.",
       parent="side-column", steps=[{"click": "side-tab-cross-references"}], nav="side-tab-cross-references",
       how="Click the Cross references tab in the side column, then click a verse.", aliases=["xrefs", "cross-references", "xref-panel"],
       shows=["CrossReference", "Verse"])
screen("tab-study-notes", "Study notes tab", "#notes-panel", "ESV Study Bible notes that cover the selected verse (Crossway interpretation, private).",
       parent="side-column", steps=[{"click": "side-tab-study-notes"}], nav="side-tab-study-notes",
       how="Click the Study notes tab in the side column, then click a verse.", aliases=["study-notes", "notes", "notes-panel"],
       shows=["StudyNote", "Verse"])
screen("tab-maps-media", "Maps & media tab", "#media-panel", "ESV Study Bible maps, charts and illustrations tied to the open passage, plus Open gallery.",
       parent="side-column", steps=[{"click": "side-tab-maps-media"}], nav="side-tab-maps-media",
       how="Click the Maps & media tab in the side column.", aliases=["maps-media", "media", "media-panel"],
       shows=["Media", "Passage"])
screen("tab-people-places-events", "People · places · events tab", "#ents-panel", "People, places, events, themes, passages, tables and interpretation badges for the open passage.",
       parent="side-column", steps=[{"click": "side-tab-people-places-events"}], nav="side-tab-people-places-events",
       how="Click the People · places · events tab in the side column.", aliases=["entities", "people-places-events", "ents-panel"],
       shows=["Person", "Place", "Event", "Group", "Theme", "Passage", "DivineName"])
screen("tab-articles", "Articles tab", "#art-panel", "ESV Study Bible articles and book introductions, with article search (private, interpretation).",
       parent="side-column", steps=[{"click": "side-tab-articles"}], nav="side-tab-articles",
       how="Click the Articles tab in the side column.", aliases=["articles", "art-panel"], shows=["Article", "Book"])
screen("alternate-language", "Alternate language panel", "#words-panel", "Original-language and alternate texts of the selected verse (Hebrew, Greek, LXX, Latin, Delitzsch) with word details, concordance and Hear button.",
       parent="side-column", steps=[{"select_verse": True}], how="Click a verse in the reader.",
       aliases=["words", "words-panel", "original-language", "alt-language"], shows=["Lemma", "Verse"])
screen("ask-panel", "Ask (local AI) panel", "#ask-panel", "Bottom panel: question box, answer mode, Deep, model dropdown, context chips and + Context, past conversations, cited answers.",
       parent="app", aliases=["ask", "ai-chat", "chat"], shows=["Verse", "StudyNote", "Article"])
screen("status-bar", "Status bar", "#status", "Bottom bar: data summary, Checks item (findings and tickets), Sources & licenses link.",
       parent="app", aliases=["status", "statusbar"], shows=["Source"])

# ---------------- drawer views (one right-hand drawer, many contents) ----------------
screen("drawer", "Right-hand drawer", "#drawer", "Right-hand drawer that pushes the page; hosts Help, Sources, Gallery, Passage guide, Topics, Search everything, Timeline, Family, graphs, entity cards, interpretations, articles, media and Data checks.",
       parent="app", aliases=["right-drawer"], shows=[])
def dview(id, label, title, desc, steps, nav, how, aliases=(), shows=()):
    screen(id, label, "#drawer", desc, parent="drawer", steps=steps, nav=nav, how=how, aliases=aliases, shows=shows, dynamic=True, title=title)
dview("help-chat", "Help drawer (Help chat)", "Help", "Ask how to use the app; answers come from the help notes only, with its own model dropdown.",
      [{"click": "help-btn"}], "help-btn", "Click Help in the title bar (or press F1).", ["help", "help-drawer"], [])
dview("grok-mcp-security", "Grok CLI Security & Audit drawer", "Grok CLI Security & Audit", "Shows the AI backend, Grok CLI found/not found, security invariants, and the live in-memory audit ring buffer.",
      [{"click": "settings-btn"}, {"click": "backend-audit-btn"}], "backend-audit-btn", "Click Settings in the title bar, then Security & Audit.", ["grok-security", "grok-audit", "mcp-audit", "cli-audit"], [])
dview("ai-backend-settings", "AI backend settings drawer", "AI backend settings", "Backend switcher: Local (default) or xAI Grok (online, optional) via the Grok Build CLI; CLI path, Save, Test Grok CLI, and a link to Security & Audit.",
      [{"click": "settings-btn"}], "settings-btn", "Click Settings in the title bar (or the AI backend chip).", ["backend-settings", "ai-settings"], [])
dview("sources-licenses", "Sources & licenses drawer", "Sources & licenses", "Every data source with its license and attribution.",
      [{"click": "sources-link"}], "sources-link", "Click Sources & licenses in the status bar.", ["sources", "licenses"], ["Source"])
dview("gallery", "Gallery drawer", "Gallery: ESV Study Bible maps, charts and illustrations", "Search and browse the study Bible's maps, charts and illustrations (private).",
      [{"click": "menu-tools-btn"}, {"click": "tools-gallery-btn"}], "tools-gallery-btn", "Open the Tools menu in the reader header and click Gallery.", ["gallery-drawer", "media-gallery"], ["Media"])
dview("passage-guide", "Passage guide drawer", "Passage guide: ", "One page for the open passage: study notes, commentaries, cross references, people/places/events/themes, key words, textual notes, maps and media.",
      MENU_TOOLS + [{"click": "tools-passage-guide-btn"}], "tools-passage-guide-btn", "Open the Tools menu in the reader header and click Passage guide.", ["guide"], ["Verse", "StudyNote", "CrossReference", "Person", "Place", "Event", "Theme", "Lemma", "Media"])
dview("topics-browser", "Topics drawer", "Topics: ", "Browse Nave's Topical Bible and Torrey's New Topical Textbook by letter or filter.",
      MENU_TOOLS + [{"click": "tools-topics-btn"}], "tools-topics-btn", "Open the Tools menu in the reader header and click Topics.", ["topics"], ["Verse"])
dview("search-everything", "Search everything drawer", "Search everything", "One search across the Bible, study notes, articles, dictionaries, encyclopedias and topical indexes.",
      MENU_TOOLS + [{"click": "tools-search-all-btn"}], "tools-search-all-btn", "Open the Tools menu in the reader header and click Search all.", ["search-all"], ["Verse", "StudyNote", "Article"])
dview("timeline", "Timeline drawer", "Timeline", "Interactive timeline of events, filterable by era, book and person.",
      MENU_TOOLS + [{"click": "tools-timeline-btn"}], "tools-timeline-btn", "Open the Tools menu in the reader header and click Timeline.", [], ["Event", "Person"])
dview("family-graph", "Family and relationships drawer", "Family", "Family and relationship graph or list for a person (parents, spouses, siblings, children).",
      MENU_TOOLS + [{"click": "tools-family-btn"}], "tools-family-btn", "Open the Tools menu in the reader header and click Family.", ["family", "family-tree"], ["Person", "Group"])
dview("graph-cross-reference-arcs", "Cross-reference arcs drawer", "Cross-reference arcs", "Arc diagram of cross references across the Bible.",
      MENU_TOOLS + [{"click": "tools-arcs-btn"}], "tools-arcs-btn", "Open the Tools menu in the reader header and click Cross-reference arcs.", ["arcs"], ["CrossReference", "Verse", "Book"])
dview("graph-quotations", "Quotations, fulfilments and parallels drawer", "Quotations, fulfilments and parallels", "Old Testament quotations, fulfilments and parallels drawn as arcs.",
      MENU_TOOLS + [{"click": "tools-links-btn"}], "tools-links-btn", "Open the Tools menu in the reader header and click Quotations & fulfilments.", ["links-graph", "quotations"], ["Verse", "Prophecy"])
dview("graph-passage-network", "Passage network drawer", "Passage network: ", "Network of cross references around the selected verse.",
      [{"select_verse": True}] + MENU_TOOLS + [{"click": "tools-network-btn"}], "tools-network-btn", "Select a verse, open the Tools menu and click Passage network.", ["network", "passage-network"], ["CrossReference", "Verse"])
dview("graph-people-places", "People, places and events drawer", "People, places and events", "Network of people, places and events linked to a chosen person, place or event.",
      MENU_TOOLS + [{"click": "tools-people-btn"}], "tools-people-btn", "Open the Tools menu in the reader header and click People & places.", ["people-places-graph"], ["Person", "Place", "Event"])
dview("graph-heatmap", "Heatmap drawer", "Heatmap across the Bible", "Where a word, theme or topic appears, chapter by chapter.",
      MENU_TOOLS + [{"click": "tools-heatmap-btn"}], "tools-heatmap-btn", "Open the Tools menu in the reader header and click Heatmaps.", ["heatmap", "heatmaps"], ["Lemma", "Theme", "Chapter"])
dview("entity-card", "Entity card drawer", None, "Card for one person, place, event, group or theme: properties, links, verses, reference buttons, summaries.",
      [{"click": "side-tab-people-places-events"}, {"click": "entity-chip"}], "entity-chip", "Open the People · places · events tab and click an entity chip.", ["ontology-card", "entity"], ["Person", "Place", "Event", "Group", "Theme"])
dview("interpretations-drawer", "Interpretations drawer", "Interpretations: ", "Contested or ambiguous readings of a verse or entity, each attributed, with red/yellow source-check flags.",
      [{"click": "interpretation-badge"}], "interpretation-badge", "Click an interpretation badge (in the reader or on an entity card).", ["interpretations", "contested-readings"], ["Verse", "Prophecy", "Person", "Place"])
dview("article-view", "Article drawer", None, "One ESV Study Bible article or book introduction (private, interpretation).",
      [{"click": "side-tab-articles"}, {"click": "article-link"}], "article-link", "Open the Articles tab and click an article.", ["article"], ["Article"])
dview("media-viewer", "Media viewer drawer", "· ESV Study Bible", "One ESV Study Bible map, chart or illustration, with deep zoom (private).",
      [{"click": "side-tab-maps-media"}, {"click": "media-card"}], "media-card", "Open the Maps & media tab and click an image.", ["media-view", "image-viewer"], ["Media"])
dview("data-checks", "Data checks drawer (findings and tickets)", "Data checks: findings and tickets", "Classified findings and fix tickets from the background consistency checker, grouped by class.",
      [{"click": "status-checks"}], "status-checks", "Click the Checks item in the status bar.", ["checks", "findings", "findings-tickets"], [])

# ---------------- other panels, menus and popups ----------------
screen("map-panel", "Map panel", "#map-panel", "Map of Bible places: base map choice, Show filter (chapter, all, book, era, person), place search, journeys and playback, side list, in-map drawer.",
       parent="app", steps=[{"click": "map-btn"}], nav="map-btn", how="Click Map in the toolbar (or press M).", aliases=["map"], dynamic=True,
       shows=["Place", "Event", "Person"])
screen("map-in-map-drawer", "In-map drawer", "#map-drawer", "Drawer inside the Map panel that hosts the reference reader, verse text and study-Bible maps without leaving the map.",
       parent="map-panel", steps=[{"click": "map-btn"}], how="Open the map, then click View more, a verse reference or a Reference button in the map side panel.",
       aliases=["map-drawer"], dynamic=True, shows=["Place", "Verse"])
screen("reference-panel", "Reference panel", "#ref-panel", "Docked reference reader with tabs Wikipedia, Easton, Smith, ISBE, Hitchcock, Nave, Torrey; search; entity questions to the local AI.",
       parent="app", steps=[{"click": "reference-btn"}], nav="reference-btn", how="Click Reference in the title bar.", aliases=["reference", "dictionaries", "ref-panel"], dynamic=True,
       shows=["Person", "Place", "Event"])
screen("menu-verse", "Verse menu", "#menu-verse .bemenu-pop", "Reader-header menu: personal note, highlight, bookmark and tag for the selected verse.",
       parent="reader", steps=MENU_VERSE, nav="menu-verse-btn", how="Click Verse ▾ in the reader header.", aliases=["verse-menu"], dynamic=True, shows=["Verse"])
screen("menu-tools", "Tools menu", "#menu-tools .bemenu-pop", "Reader-header menu: Passage guide, Speakers, Search all, Topics, Gallery, Timeline, Family, and the Graphs section.",
       parent="reader", steps=MENU_TOOLS, nav="menu-tools-btn", how="Click Tools ▾ in the reader header.", aliases=["tools-menu", "tools"], dynamic=True, shows=[])
screen("menu-view", "View menu", "#menu-view .bemenu-pop", "Reader-header menu: text size, saved layouts, recent and saved passages, Map this chapter.",
       parent="reader", steps=MENU_VIEW, nav="menu-view-btn", how="Click View ▾ in the reader header.", aliases=["view-menu"], dynamic=True, shows=[])
screen("selection-menu", "Selection menu (Ask local AI)", "#selmenu", "Popup shown after selecting text: Explain, Word study, Cross-references, Compare translations, What do scholars say, Ask…; also Hear in alternate language.",
       parent="reader", steps=[{"select_text": True}], how="Select some text in the reader or a panel.", aliases=["selmenu", "ask-selection"], dynamic=True, shows=["Verse"])
screen("context-picker", "Add context popup", "#scope-pop", "Choose extra chapters or books for the AI context, or limit search to them (Add to context / Only search within).",
       parent="ask-panel", steps=[{"click": "ask-context-add-btn"}], nav="ask-context-add-btn", how="Click + Context in the Ask panel.", aliases=["scope-picker", "add-context", "scope-pop"],
       shows=["Book", "Chapter", "Passage"])
screen("speakers-legend", "Speakers legend", "#spk-legend", "Legend and toggles for colouring verses by who is speaking (after turning Speakers on).",
       parent="reader", steps=MENU_TOOLS + [{"click": "tools-speakers-btn"}], nav="tools-speakers-btn", how="Open the Tools menu and click Speakers.", aliases=["speakers"], dynamic=True, shows=["Verse", "Person"])

# ---------------- title bar and toolbar controls ----------------
focus("breadcrumb", "title-bar", "Reference breadcrumb", "#crumb", "Shows the open reference.")
focus("grok-status-chip", "title-bar", "AI backend chip", "#grok-chip", "Shows the AI backend (Local or Grok CLI); opens AI backend settings.", aliases=["grok-chip", "grok-mcp-chip", "backend-chip"])
focus("settings-btn", "title-bar", "Settings button", "#settings-btn", "Opens AI backend settings (Local default, or xAI Grok CLI).", aliases=["settings-button"])
focus("ai-status-chip", "title-bar", "AI status chip", "#ai-chip", "Local AI (Ollama) health.", aliases=["ai-chip"])
focus("esv-status-chip", "title-bar", "ESV status chip", "#esv-chip", "Whether ESV text is available.", aliases=["esv-chip"])
focus("reference-btn", "title-bar", "Reference button", "#ref-btn", "Opens the Reference panel.", aliases=["reference-button"])
focus("theme-btn", "title-bar", "Light / dark button", "#theme-btn", "Switches light and dark theme.", aliases=["theme-toggle"])
focus("help-btn", "title-bar", "Help button", "#help-btn", "Opens the Help drawer (also F1).", aliases=["help-button"])
focus("reference-input", "toolbar", "Reference box", "#ref-input", "Type a reference such as John 3:16-21 and press Go.", aliases=["go-to-reference", "ref-box"], shows=["Verse"])
focus("translation-checkboxes", "toolbar", "Translation checkboxes", "#tr-boxes", "Choose which translations the reader shows (KJV, ASV, WEB, ESV where available).", aliases=["translations"], shows=["Verse"])
focus("divine-names-checkbox", "toolbar", "Divine names checkbox", "#names-box", "Adds the Hebrew divine-names column to the reader.", aliases=["divine-names"], dynamic=True, shows=["DivineName"])
focus("gallery-btn", "toolbar", "Gallery button (toolbar)", "#gallery-btn", "Toolbar Gallery button (also in the Tools menu).", aliases=["gallery-button"])
focus("search-input", "toolbar", "Word search box", "#search-input", "Search words in the Bible text.", aliases=["word-search"], shows=["Verse"])
focus("map-btn", "toolbar", "Map button", "#map-btn", "Opens the Map panel (also M).", aliases=["map-button"], dynamic=True, shows=["Place"])

# ---------------- books and reader ----------------
focus("book-item", "books-list", "Book entry", "#book-tree .bk", "One book in the Books list.", shows=["Book"])
focus("chapter-links", "books-list", "Chapter links", "#book-tree .chs a", "Chapter numbers under an opened book.", shows=["Chapter"])
focus("reader-title", "reader", "Reader title", "#reader-title", "Title of the reader panel.")
focus("chapter-prev-btn", "reader", "Previous chapter button", "#ch-prev", "Loads the previous chapter.", dynamic=True, shows=["Chapter"])
focus("chapter-next-btn", "reader", "Next chapter button", "#ch-next", "Loads the next chapter.", dynamic=True, shows=["Chapter"])
focus("menu-verse-btn", "reader", "Verse ▾ menu button", "#menu-verse .bemenu-btn", "Opens the Verse menu.", dynamic=True)
focus("menu-tools-btn", "reader", "Tools ▾ menu button", "#menu-tools .bemenu-btn", "Opens the Tools menu.", dynamic=True)
focus("menu-view-btn", "reader", "View ▾ menu button", "#menu-view .bemenu-btn", "Opens the View menu.", dynamic=True)
focus("reader-note", "reader", "Reader note", "#reader-note", "Short note at the right of the reader header.")
focus("reader-body", "reader", "Reader text area", "#reader-body", "The verse table.", shows=["Verse"])
focus("reader-verse-row", "reader", "Verse row", "#reader-body tr[data-o]", "One verse row; click to select the verse and load the side panels.", aliases=["verse-row"], shows=["Verse"])
focus("verse-number", "reader", "Verse number cell", "#reader-body td.vn", "Verse number and cross-reference count.", shows=["Verse", "CrossReference"])
focus("esv-notice", "reader", "ESV copyright notice", "#esv-notice", "ESV copyright notice under the reader.")
focus("interpretation-badge", "reader", "Interpretation badge", ".ibadge", "Badge marking contested or interpreted content; opens the Interpretations drawer.", aliases=["interp-badge"], dynamic=True)

# ---------------- reader menus ----------------
focus("study-bar", "menu-verse", "Verse study bar", "#study-bar", "Selected verse label with Note, Highlight, Bookmark and Tag.", steps=MENU_VERSE, dynamic=True, shows=["Verse"])
focus("verse-note-btn", "menu-verse", "Note button", "#study-bar button[data-a=note]", "Write a personal note on the selected verse.", steps=MENU_VERSE, dynamic=True)
focus("verse-highlight-select", "menu-verse", "Highlight dropdown", "#study-bar select[data-a=hl]", "Highlight colour for the selected verse.", steps=MENU_VERSE, dynamic=True)
focus("verse-bookmark-btn", "menu-verse", "Bookmark button", "#study-bar button[data-a=bm]", "Bookmark the selected verse.", steps=MENU_VERSE, dynamic=True)
focus("verse-tag-btn", "menu-verse", "Tag button", "#study-bar button[data-a=tag]", "Add the selected verse to a tagged verse list.", steps=MENU_VERSE, dynamic=True)
focus("tools-passage-guide-btn", "menu-tools", "Passage guide", "#guide-btn", "Opens the Passage guide drawer.", steps=MENU_TOOLS, dynamic=True)
focus("tools-speakers-btn", "menu-tools", "Speakers", "#spk-btn", "Colours verses by who is speaking.", steps=MENU_TOOLS, dynamic=True)
focus("tools-search-all-btn", "menu-tools", "Search all", "#sa-btn", "Opens Search everything.", steps=MENU_TOOLS, dynamic=True)
focus("tools-topics-btn", "menu-tools", "Topics", "#topics-btn", "Opens the Topics browser.", steps=MENU_TOOLS, dynamic=True)
focus("tools-gallery-btn", "menu-tools", "Gallery", "#menu-tools #gallery-btn", "Opens the Gallery drawer.", steps=MENU_TOOLS, fallback="#gallery-btn", dynamic=True)
focus("tools-timeline-btn", "menu-tools", "Timeline", "#tl-btn", "Opens the Timeline drawer.", steps=MENU_TOOLS, dynamic=True)
focus("tools-family-btn", "menu-tools", "Family", "#fg-btn", "Opens Family and relationships.", steps=MENU_TOOLS, dynamic=True)
focus("tools-graphs-section", "menu-tools", "Graphs section", "#vz-sec", "Graphs section of the Tools menu.", steps=MENU_TOOLS, dynamic=True)
focus("tools-arcs-btn", "menu-tools", "Cross-reference arcs", "#vz-arcs-btn", "Opens the cross-reference arc diagram.", steps=MENU_TOOLS, dynamic=True)
focus("tools-links-btn", "menu-tools", "Quotations & fulfilments", "#vz-links-btn", "Opens quotations, fulfilments and parallels as arcs.", steps=MENU_TOOLS, dynamic=True)
focus("tools-network-btn", "menu-tools", "Passage network", "#vz-net-btn", "Opens the passage network for the selected verse.", steps=MENU_TOOLS, dynamic=True)
focus("tools-people-btn", "menu-tools", "People & places", "#vz-ppl-btn", "Opens the people, places and events network.", steps=MENU_TOOLS, dynamic=True)
focus("tools-heatmap-btn", "menu-tools", "Heatmaps", "#vz-heat-btn", "Opens the heatmap drawer.", steps=MENU_TOOLS, dynamic=True)
focus("view-layout-bar", "menu-view", "Text size and layouts", ".lay-bar", "Text size buttons and saved layouts.", steps=MENU_VIEW, dynamic=True)
focus("font-smaller-btn", "menu-view", "Smaller text", "#font-dn", "Decrease text size.", steps=MENU_VIEW, dynamic=True)
focus("font-larger-btn", "menu-view", "Larger text", "#font-up", "Increase text size.", steps=MENU_VIEW, dynamic=True)
focus("layout-select", "menu-view", "Saved layouts dropdown", "#lay-sel", "Saved layouts: panel sizes and text size.", steps=MENU_VIEW, dynamic=True, aliases=["settings", "layouts"])
focus("history-select", "menu-view", "Recent and saved passages dropdown", "#hist-sel", "Recent passages, bookmarks and tagged verse lists.", steps=MENU_VIEW, dynamic=True)
focus("reader-map-btn", "menu-view", "Map this chapter", "#reader-map-btn", "Opens the map at the places in this chapter.", steps=MENU_VIEW, dynamic=True, shows=["Place"])
focus("selection-hear-btn", "selection-menu", "Hear in alternate language", "#tts-sel", "Reads the selected verse in the alternate language.", dynamic=True)

# ---------------- side tabs and panels ----------------
focus("side-tab-cross-references", "side-tabs", "Cross references tab button", "#side-tabs button[data-tab=xref-panel]", "Shows the Cross references tab.")
focus("side-tab-study-notes", "side-tabs", "Study notes tab button", "#side-tabs button[data-tab=notes-panel]", "Shows the Study notes tab.")
focus("side-tab-maps-media", "side-tabs", "Maps & media tab button", "#side-tabs button[data-tab=media-panel]", "Shows the Maps & media tab.")
focus("side-tab-people-places-events", "side-tabs", "People · places · events tab button", "#side-tabs button[data-tab=ents-panel]", "Shows the People · places · events tab.")
focus("side-tab-articles", "side-tabs", "Articles tab button", "#side-tabs button[data-tab=art-panel]", "Shows the Articles tab.")
focus("xref-votes-input", "tab-cross-references", "Minimum votes filter", "#xref-votes", "Hides OpenBible cross references with fewer votes.", shows=["CrossReference"])
focus("xref-body", "tab-cross-references", "Cross references list", "#xref-body", "The cross-reference list of the selected verse.", shows=["CrossReference"])
focus("notes-title", "tab-study-notes", "Study notes passage label", "#notes-title", "Which passage the notes belong to.")
focus("notes-body", "tab-study-notes", "Study notes list", "#notes-body", "The study notes covering the selected verse.", shows=["StudyNote"])
focus("media-open-gallery-btn", "tab-maps-media", "Open gallery button", "#gallery-btn2", "Opens the Gallery drawer.", shows=["Media"])
focus("media-body", "tab-maps-media", "Maps & media grid", "#media-body", "Images for the open passage.", shows=["Media"])
focus("media-card", "tab-maps-media", "Media card", "#media-body .mcard", "One image card; click to open the media viewer.", dynamic=True, shows=["Media"])
focus("ents-body", "tab-people-places-events", "Entities list", "#ents-body", "Entity chips and passage information.", shows=["Person", "Place", "Event", "Theme"])
focus("entity-chip", "tab-people-places-events", "Entity chip", "#ents-body .chip.ent", "One person, place, event or theme chip; click to open its entity card.", dynamic=True, shows=["Person", "Place", "Event", "Theme"])
focus("articles-search-input", "tab-articles", "Article search box", "#art-q", "Search the articles and book introductions.", shows=["Article"])
focus("articles-body", "tab-articles", "Articles list", "#art-body", "Articles for the open book.", shows=["Article"])
focus("article-link", "tab-articles", "Article link", "#art-body .art-open", "One article; click to open it in the drawer.", dynamic=True, shows=["Article"])
focus("alt-language-switch", "alternate-language", "Alternate language switch", "#alt-sw", "Buttons for the original or alternate text (differs for OT and NT).", shows=["Verse"])
focus("alt-language-original-btn", "alternate-language", "Original language button", "#alt-sw button[data-alt=orig]", "Hebrew (OT) or Greek (NT) text of the selected verse.", dynamic=True, shows=["Lemma"])
focus("alt-language-alt-btn", "alternate-language", "Alternate text button", "#alt-sw button[data-alt=alt]", "Greek LXX (OT) or Hebrew Delitzsch (NT).", dynamic=True)
focus("alt-language-latin-btn", "alternate-language", "Latin button", "#alt-sw button[data-alt=lat]", "Latin Vulgate text.", dynamic=True)
focus("tts-play-btn", "alternate-language", "Hear button", "#tts-play", "Reads the verse in the alternate language.", dynamic=True)
focus("words-body", "alternate-language", "Alternate language text", "#words-body", "Words of the selected verse; click a word or Strong's number for the concordance.", shows=["Lemma"])
focus("words-source", "alternate-language", "Alternate language source line", "#words-src", "Source and license of the text shown.")

# ---------------- ask panel ----------------
focus("ask-new-chat-btn", "ask-panel", "New chat button", "#ask-new", "Starts a new conversation.")
focus("ask-conversations-select", "ask-panel", "Past conversations dropdown", "#ask-convs", "Reopens a past conversation.")
focus("ask-context-chip", "ask-panel", "Open-passage context chip", "#ask-ctx", "Shows the open passage sent with the question; ✕ leaves it out for the next question.", shows=["Chapter"])
focus("ask-scope-chips", "ask-panel", "Added context chips", "#ask-scope", "Extra passages added as context.", shows=["Book", "Chapter"])
focus("ask-context-add-btn", "ask-panel", "+ Context button", "#ask-scope-add", "Opens the Add context popup.", aliases=["add-context-btn"])
focus("scope-book-select", "context-picker", "Context book dropdown", "#scope-book", "Book to add.", shows=["Book"])
focus("scope-add-btn", "context-picker", "Add (book/chapters)", "#scope-addbtn", "Adds the chosen book and chapters.")
focus("scope-typed-input", "context-picker", "Typed references box", "#scope-typed", "Type references to add.")
focus("scope-quick-picks", "context-picker", "Quick picks", "#scope-quick", "Quick context choices.")
focus("scope-mode-choice", "context-picker", "Add to context / Only search within", ".scope-mode", "Whether chosen passages add evidence or limit every search.")
focus("ask-input", "ask-panel", "Question box", "#ask-input", "Type a question for the local AI.")
focus("ask-mode-select", "ask-panel", "Answer mode dropdown", "#ask-mode", "Auto, Word study, Passage, Topical, Compare translations, Harmony / parallels, Timeline / itinerary.", aliases=["mode-dropdown"])
focus("ask-deep-checkbox", "ask-panel", "Deep checkbox", "#ask-deep", "The model thinks before answering; slower.")
focus("ask-model-select", "ask-panel", "AI model dropdown (Ask)", "#ask-model-sel", "AI model for Ask; the local default model, with the installed local Ollama models selectable.", aliases=["model-dropdown", "ask-model-dropdown"])
focus("ask-grok-note", "ask-panel", "Grok CLI backend banner (Ask)", "#ask-grok-note", "Shown only when the xAI Grok CLI backend is selected; says whether the CLI was found and links to AI backend settings.", aliases=["grok-note"])
focus("backend-local-radio", "ai-backend-settings", "Local backend option", "#backend-local", "Selects the Local backend (default).", steps=[{"click": "settings-btn"}], dynamic=True)
focus("backend-grok-cli-radio", "ai-backend-settings", "xAI Grok CLI backend option", "#backend-grok-cli", "Selects the optional online xAI Grok Build CLI backend.", steps=[{"click": "settings-btn"}], dynamic=True)
focus("backend-cli-path", "ai-backend-settings", "Grok CLI path box", "#backend-cli-path", "Absolute path to the Grok Build CLI executable.", steps=[{"click": "settings-btn"}], dynamic=True)
focus("backend-save-btn", "ai-backend-settings", "Save backend button", "#backend-save", "Saves the backend choice and CLI path.", steps=[{"click": "settings-btn"}], dynamic=True)
focus("backend-test-btn", "ai-backend-settings", "Test Grok CLI button", "#backend-test", "Runs exactly one tiny Grok CLI request and shows the result.", steps=[{"click": "settings-btn"}], dynamic=True)
focus("backend-audit-btn", "ai-backend-settings", "Security & Audit button", "#backend-audit", "Opens the Grok CLI Security & Audit drawer.", steps=[{"click": "settings-btn"}], dynamic=True)
focus("ask-btn", "ask-panel", "Ask button", "#ask-btn", "Sends the question.")
focus("ask-stop-btn", "ask-panel", "Stop button", "#ask-stop", "Stops a running answer.", dynamic=True)
focus("ask-output", "ask-panel", "Answer area", "#ask-out", "Conversation turns with cited verses and sources.", shows=["Verse"])

# ---------------- status, drawer ----------------
focus("status-data", "status-bar", "Data summary", "#st-data", "Data summary text.")
focus("status-checks", "status-bar", "Checks item", "#st-consistency", "Background check result; click to open Data checks.", aliases=["checks-status"], dynamic=True)
focus("sources-link", "status-bar", "Sources & licenses link", "#sources-link", "Opens Sources & licenses.")
focus("drawer-title", "drawer", "Drawer title", "#drawer-title", "Title of the current drawer view.")
focus("drawer-close-btn", "drawer", "Drawer close button", "#drawer-close", "Closes the drawer (also Esc).")
focus("drawer-body", "drawer", "Drawer content", "#drawer-body", "Content of the current drawer view.")
focus("help-question-input", "help-chat", "Help question box", "#help-q", "Ask how to use the app.", steps=[{"click": "help-btn"}], dynamic=True)
focus("help-model-select", "help-chat", "AI model dropdown (Help)", "#help-model-sel", "AI model for Help.", steps=[{"click": "help-btn"}], dynamic=True)
focus("help-output", "help-chat", "Help answer area", "#help-out", "Help answers.", steps=[{"click": "help-btn"}], dynamic=True)

# ---------------- map ----------------
focus("map-base-select", "map-panel", "Base map dropdown", "#map-base", "Base map choice.", steps=[{"click": "map-btn"}], dynamic=True)
focus("map-basemap-switch", "map-panel", "Satellite / Plain / Terrain switch", "#map-seg", "Base imagery choice.", steps=[{"click": "map-btn"}], dynamic=True)
focus("map-show-select", "map-panel", "Show filter dropdown", "#map-mode", "Places in the open chapter, all places, a book, an era, a person.", steps=[{"click": "map-btn"}], dynamic=True, shows=["Place"])
focus("map-place-search", "map-panel", "Find a place box", "#map-q", "Find a place by name.", steps=[{"click": "map-btn"}], dynamic=True, shows=["Place"])
focus("map-journey-select", "map-panel", "Journey dropdown", "#map-journey", "Show a journey (a reconstruction).", steps=[{"click": "map-btn"}], dynamic=True, shows=["Event", "Place"])
focus("map-filter-chip", "map-panel", "Map filter chip", "#map-filter-chip", "Says which restriction filters the places shown.", dynamic=True)
focus("map-side-list", "map-panel", "Map side list", "#map-side", "Places or journey stops beside the map.", steps=[{"click": "map-btn"}], dynamic=True, shows=["Place"])
focus("map-close-btn", "map-panel", "Close map button", "#map-close", "Closes the map (also Esc).", steps=[{"click": "map-btn"}], dynamic=True)
focus("map-canvas", "map-panel", "Map canvas", "#map-leaflet", "The Leaflet map.", steps=[{"click": "map-btn"}], dynamic=True, shows=["Place"])

# ---------------- reference ----------------
focus("reference-tabs", "reference-panel", "Reference source tabs", "#ref-tabs", "Wikipedia, Easton, Smith, ISBE, Hitchcock, Nave, Torrey.", steps=[{"click": "reference-btn"}], dynamic=True)
focus("reference-search-input", "reference-panel", "Dictionary search box", "#ref-q", "Search the dictionaries.", steps=[{"click": "reference-btn"}], dynamic=True)
focus("reference-body", "reference-panel", "Reference entry area", "#ref-body", "The entry shown.", steps=[{"click": "reference-btn"}], dynamic=True)
focus("reference-close-btn", "reference-panel", "Close Reference button", "#ref-close", "Closes the Reference panel (also Esc).", steps=[{"click": "reference-btn"}], dynamic=True)
focus("entity-ask-input", "reference-panel", "Ask about this entry box", "#sm-q", "Ask the local AI about the entry shown.", dynamic=True)
focus("entity-ask-model-select", "reference-panel", "AI model dropdown (entry)", "#sm-model-sel", "AI model for asking about an entry.", dynamic=True)

# ---------------- resize handles ----------------
focus("resize-books", "app", "Books list resize handle", "#rz-books", "Drag to change the Books list width.")
focus("resize-side", "app", "Side column resize handle", "#rz-side", "Drag to change the right column width.")
focus("resize-alternate-language", "side-column", "Alternate language resize handle", "#rz-words", "Drag to change the Alternate language height.")
focus("resize-ask", "ask-panel", "Ask panel resize handle", "#ask-resize", "Drag to resize the Ask panel.")

# ---- BE-45: Distant Kinship Bridges 1-8 ----
screen("tab-commentary", "Commentary tab", "#comm-panel", "Attributed public-domain commentary for the selected verse or chapter with source filter chips (BE-45 Bridge 1).",
       parent="side-column", steps=[{"click": "side-tab-commentary"}], nav="side-tab-commentary",
       how="Click the Commentary tab in the side column.", aliases=["commentary", "commentary-tab", "comm-panel"],
       shows=["Verse", "Chapter", "Book", "Source"])

focus("side-tab-commentary", "side-tabs", "Commentary tab button", "#side-tab-comm",
      "Opens the public-domain Commentary side tab (BE-45 Bridge 1).", aliases=["commentary-button"])
focus("comm-scope-select", "tab-commentary", "Commentary scope selector", "#comm-scope-sel",
      "Switches Commentary tab between selected verse and full chapter (BE-45 Bridge 1).", steps=[{"click": "side-tab-commentary"}], shows=["Verse", "Chapter"])
focus("comm-source-chips", "tab-commentary", "Commentary source filter chips", "#comm-src-chips",
      "Filters Commentary by public-domain commentator and links to source provenance (BE-45 Bridge 1).", steps=[{"click": "side-tab-commentary"}], shows=["Source"])
focus("xref-method-chips", "tab-cross-references", "Cross-reference source and method chips", "#xref-method-chips",
      "Filters cross references by OpenBible voted vs. curated quotations, fulfilments, parallels, and allusions (BE-45 Bridge 2).",
      shows=["CrossReference", "Source"])
focus("book-intro-btn", "reader", "Book introduction button", "#br-book-intro-btn",
      "Opens the active book's introduction article from the Reader header (BE-45 Bridge 4).", shows=["Book", "Article"])
focus("book-media-btn", "reader", "Book media button", "#br-book-media-btn",
      "Opens Gallery filtered to maps and charts for the active book (BE-45 Bridge 4).", shows=["Book", "Media"])
focus("verse-media-pill", "reader", "Active verse media pill", "#br-verse-media-pill",
      "Opens study media anchored to the active verse directly from the Reader header (BE-45 Bridge 8).", shows=["Verse", "Media"])
focus("reader-entities-bar", "reader", "Reader passage entities strip", "#br-reader-ents",
      "Compact inline entity chips for the active passage opening grounded EntitySummary popovers (BE-45 Bridge 7).",
      shows=["Person", "Place", "Event"])
focus("entity-summary-popover", "app", "Entity summary popover", "#br-summary-pop",
      "Lightweight grounded summary popover with one-click jumps to Entity Card and Reference Panel (BE-45 Bridge 7).",
      dynamic=True, shows=["Person", "Place", "Event"])
focus("verse-timeline-pill", "reader", "Reader verse timeline marker", "#reader-body .br-tl-pill",
      "Inline timeline badge on Reader verses linked to historical events; opens Timeline focused on that event (BE-45 Bridge 6).",
      dynamic=True, shows=["Verse", "Event"])
focus("journey-commentary-btn", "map-in-map-drawer", "Map journey commentary button", "#br-journey-comm-btn",
      "Jumps from a map location or journey stop directly to the Reader and Commentary side tab (BE-45 Bridge 5).",
      dynamic=True, shows=["Place", "Verse"])

# ---------------- GitHub copy: Content Library, document ingest, user relationships ----------------
LIB_OPEN = [{"click": "library-btn"}]
screen("content-library", "Content Library drawer", "#lib-root", "Lists the user's ingested documents with title, type, license, pages, ingest date, chunks, anchored chunks and status. Empty state when nothing is imported. 0 documents shipped.",
       parent="drawer", steps=LIB_OPEN, nav="library-btn", how="Click Content Library in the title bar.", aliases=["library", "content-library-drawer"], shows=["LibraryDocument"], dynamic=True)
focus("library-btn", "title-bar", "Content Library button", "#library-btn", "Opens the Content Library drawer.", shows=["LibraryDocument"])
focus("library-documents-table", "content-library", "Library documents table", "#lib-docs", "One row per ingested document: title, type, license, page count, ingest date, chunk count, verse-anchor count, status, tags.", steps=LIB_OPEN, shows=["LibraryDocument"], dynamic=True)
focus("library-filter", "content-library", "Library filter and sort form", "#lib-filter", "Filters documents by title or text, type, tag and collection; sorts by ingest date, title, type, pages or chunks.", steps=LIB_OPEN, shows=["LibraryDocument"])
focus("library-collections", "content-library", "Collections and folders", "#lib-add-coll", "Creates collections or folders and deletes them; documents can be added to collections from the document view.", steps=LIB_OPEN, shows=["Collection"])
focus("library-import", "content-library", "Import PDF tab", "#lib-import", "Imports a user-owned PDF with the document ingest agent (local only). Choose title, type, license and classifier (references only, local AI, or Grok CLI if selected).", steps=LIB_OPEN + [{"click": "lib-tab-import"}], shows=["LibraryDocument"])
focus("lib-tab-import", "content-library", "Import PDF tab button", "#lib-tab-import", "Opens the Import PDF tab.")
focus("library-document-view", "content-library", "Document view", "#lib-doc-title", "One document: rename, edit type and license, tags, collections, re-run ingest, remove with confirmation, page-by-page chunks.", steps=LIB_OPEN, shows=["LibraryDocument", "LibraryChunk"], dynamic=True)
focus("library-pages", "content-library", "Document page selector", "#lib-pages", "Moves page by page through a document's chunks.", steps=LIB_OPEN, shows=["LibraryChunk"], dynamic=True)
focus("library-chunks", "content-library", "Document chunks", "#lib-chunks", "Chunks with page, kind, verse anchor or 'unanchored' flag, anchor form, local-AI suggestion, and Link button.", steps=LIB_OPEN, shows=["LibraryChunk", "Verse"], dynamic=True)
focus("library-search", "content-library", "Search library", "#lib-search-form", "Searches across library text and links hits to their anchored verses.", steps=LIB_OPEN + [{"click": "lib-tab-search"}], shows=["LibraryChunk"])
focus("lib-tab-search", "content-library", "Search library tab button", "#lib-tab-search", "Opens library search.")
focus("library-coverage", "content-library", "Anchor coverage summary", "#lib-coverage", "Per document: chunks anchored, unanchored, coverage percent, and the books and chapters touched.", steps=LIB_OPEN + [{"click": "lib-tab-coverage"}], shows=["LibraryDocument", "Book", "Chapter"])
focus("lib-tab-coverage", "content-library", "Anchor coverage tab button", "#lib-tab-coverage", "Opens the anchor coverage summary.")
focus("library-verse", "content-library", "This verse tab", "#lib-verse-title", "Library chunks and user links anchored to the current Reader verse (Reader to library).", steps=LIB_OPEN + [{"click": "lib-tab-verse"}], shows=["LibraryChunk", "Verse"], dynamic=True)
focus("lib-tab-verse", "content-library", "This verse tab button", "#lib-tab-verse", "Opens the library chunks for the current verse.")
focus("library-verse-side-button", "side-tabs", "My library side button", "#lib-verse-btn", "Opens the Content Library on the current verse.", shows=["LibraryChunk", "Verse"])
focus("library-marker-toggle", "reader", "My material marker toggle", "#lib-marker-toggle", "Turns subtle per-verse markers for anchored library chunks and user links on or off (off by default).", shows=["Verse"])
focus("library-verse-marker", "reader", "Reader verse marker for user material", "#reader-body .lib-marker", "Subtle count on a verse where the user's library chunks or links attach; opens the library for that verse.", dynamic=True, shows=["Verse", "LibraryChunk"])
focus("library-rollup", "reader", "Chapter roll-up of user material", "#lib-rollup", "Counts of library chunks and user links attached to the open chapter, grouped by mapped relation.", dynamic=True, shows=["Chapter"])
focus("my-relationships", "content-library", "My relationships view", "#rel-types", "User relationship types and links, filter by type, export and import JSON. User links are labelled 'your link'.", steps=LIB_OPEN + [{"click": "lib-tab-rels"}], shows=["Verse"])
focus("lib-tab-rels", "content-library", "My relationships tab button", "#lib-tab-rels", "Opens My relationships.")
focus("relationship-link-dialog", "content-library", "New link dialog", "#lib-link-dialog", "Creates a user link from a chunk, verse or entity to a target with a built-in or user relation type and an optional note.", dynamic=True, shows=["Verse"])
focus("entity-your-links", "drawer", "Your links on an entity card", "#drawer-body .lib-entity-links", "User links touching an entity, labelled 'your link' and kept separate from source data.", dynamic=True, shows=["Person", "Place", "Event"])
focus("licensed-empty-state", "side-tabs", "Licensed data empty state", ".licensed-empty", "Shown on the Study notes, Maps & media and Articles tabs when no licensed data is loaded: 'No licensed data loaded. See docs/adding-licensed-translations.md'. 0 licensed rows shipped.", dynamic=True, shows=["StudyNote", "Article", "Media"])


# ---------------- BE-47: languages, translations tool, language packs, command palette, AI Translation ----------------
screen("translations-tool", "Translations tool drawer", "#drawer", "Add a language, edit or override any interface string, see untranslated keys and machine drafts, import or export a catalog, and localize data display names.",
       parent="drawer", steps=[{"click": "settings-btn"}, {"click": "open-translations-btn"}], nav="open-translations-btn",
       how="Click Settings, then Translations tool.", aliases=["ui-translations", "language-editor"], dynamic=True, title="Translations tool")
screen("language-packs", "Language packs drawer", "#drawer", "Optional downloadable commentary translation packs: manifest URL, check for packs, download with SHA-256 check, installed size, uninstall per language.",
       parent="drawer", steps=[{"click": "settings-btn"}, {"click": "open-packs-btn"}], nav="open-packs-btn",
       how="Click Settings, then Language packs.", aliases=["packs", "language-pack"], dynamic=True, title="Language packs")
screen("command-palette", "Command palette", "#cmd-palette", "Go to any screen or control by its name in the interface language or in English (Ctrl+K).",
       parent="app", steps=[{"click": "cmd-palette-btn"}], nav="cmd-palette-btn", how="Click Go to... in the title bar, or press Ctrl+K.", aliases=["palette", "go-to"], dynamic=True)
screen("ait-profile", "AI Translation profile drawer", "#drawer", "Style guide and glossary (Strong's number to term, lockable) used for the AI Translation Bible in the interface language.",
       parent="drawer", aliases=["ait-glossary", "translation-profile"], dynamic=True, title="AI Translation profile")
screen("ait-verse-detail", "AI Translation verse detail drawer", "#drawer", "One verse of the AI Translation (machine) next to the KJV and the original-language words with Strong's numbers and morphology.",
       parent="drawer", aliases=["ait-detail"], dynamic=True, title="AI Translation verse detail")
screen("ait-batch", "AI Translation batch drawer", "#drawer", "Background translation of chapters with progress, pause, resume and stop.",
       parent="drawer", aliases=["ait-batch-jobs"], dynamic=True, title="AI Translation batch")
focus("language-settings", "ai-backend-settings", "Language settings section", "#lang-settings", "Interface language, custom language code, AI output language, and buttons for the translations tool, language packs and AI Translation profile.",
      steps=[{"click": "settings-btn"}], dynamic=True)
focus("ui-language-select", "ai-backend-settings", "Interface language dropdown", "#ui-lang-sel", "Chooses the interface language (about 30 languages, shown by native name).", steps=[{"click": "settings-btn"}], dynamic=True)
focus("ui-language-custom", "ai-backend-settings", "Custom language code box", "#ui-lang-custom", "Any BCP-47 language code.", steps=[{"click": "settings-btn"}], dynamic=True)
focus("output-language-select", "ai-backend-settings", "AI output language dropdown", "#out-lang-sel", "Language of AI answers: same as the interface, or a chosen language.", steps=[{"click": "settings-btn"}], dynamic=True)
focus("open-translations-btn", "ai-backend-settings", "Translations tool button", "#open-translations", "Opens the Translations tool.", steps=[{"click": "settings-btn"}], dynamic=True)
focus("open-packs-btn", "ai-backend-settings", "Language packs button", "#open-packs", "Opens Language packs.", steps=[{"click": "settings-btn"}], dynamic=True)
focus("cmd-palette-btn", "title-bar", "Go to button (command palette)", "#cmd-btn", "Opens the command palette (Ctrl+K).", aliases=["go-to-btn"])
focus("ait-checkbox", "toolbar", "AI Translation checkbox (AIT)", "#tr-boxes input[value=AIT]", "Shows the AI Translation (machine, from Hebrew/Greek + KJV) column in the interface language.")
focus("ait-bar", "reader", "AI Translation bar", "#ait-bar", "Translate this chapter, Regenerate chapter, Profile & glossary, Batch.", dynamic=True)
focus("ait-column", "reader", "AI Translation column", "#reader-body td.ait-col", "Machine translation of each verse in the interface language, labelled as machine translation.", dynamic=True, shows=["Verse"])
focus("ait-heading", "reader", "AI section heading", "#reader-body tr.ait-heading", "Section heading written by the AI Translation in the interface language, in its own words.", dynamic=True)
focus("commentary-translation-bar", "tab-commentary", "Commentary translation bar", "#comm-body .ct-bar", "Machine translation (AI) label and Show original / Translate with local AI.", dynamic=True)
