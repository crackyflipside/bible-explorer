# Map

## Opening the map
Press the 🗺 Map button in the toolbar, the "🗺 Map this chapter" button in the reader header, or the M key. The map opens beside the reader (◧ Beside reader toggles full width) and shows the places named in the open chapter. Turn pages in the reader and the map follows. Esc closes it.

## What the markers mean
Marker colour is the confidence tier: green certain, blue probable, orange possible (unknown places have no marker and are listed in the side panel). Tiers come from OpenBible.info's confidence scores, checked against Theographic and Pleiades. A red dashed ring means the site is disputed. Hollow grey "ghost" markers joined by dotted lines are alternative sites proposed by other scholars or traditions; hover one to see who proposed it. A dashed halo shows how precise a location is (wider halo = less certain spot). Regions and rivers are drawn as areas and lines when the data has them.

## Clicking a place
Click a marker or a name in the list. The side panel shows the best site, its modern name, tier and sources, every proposed site with its attribution and score, the verses (click one to open it in the reader), the people and events linked to it (they open their ontology cards), the journeys it is on, and links to your private ESV Study Bible maps that show it. Right-click the map for Google Maps, Google Earth, OpenStreetMap and EO Browser links (only the coordinates are sent). Click empty ground for the elevation there.

## Resizing the map
Drag the thin handle on the map's left edge to make the map wider or narrower (minimum 320 px). Double-click the handle to go back to the default width. The width is remembered separately for "beside reader" and full width, and the tiles and place labels redraw to fit.

## Names that don't overlap
Place names are laid out so they never sit on top of each other. Zoomed out, nearby places merge into a numbered bubble (click it to zoom in on that group); zoomed in, names appear for the most mentioned and most certain places first and fill in as you zoom. A name that has no room stays hidden but still shows on hover and in the side-panel list. Names are drawn with a light outline so they stay readable over satellite imagery.

## Reading about a place or person (Reference and Wikipedia)
The map place panel has two buttons: "Reference", which opens the Bible dictionaries (ISBE, Easton, Smith, Nave, Hitchcock, Torrey) and the ESV Study Bible tab, and a separate "Wikipedia" button. Both open in a drawer inside the Map tab, beside the map side panel, so the map stays open. The drawer's "← Back" returns to the stop list or place card.

## Journey stop lists
Choose a journey in the Journey menu to see its numbered stops in the side panel. Click a stop's city name: the map flies there and highlights the stop, and the row opens to show the ESV text of the stop's verse. Clicking the stop's verse reference does the same. The numbered stop markers on the map behave the same way.
Under the verse, "View more" opens the drawer beside the map with tabs: Details (site, proposed sites, journeys, people, events, all verses that mention the place), the dictionary tabs, and Study Bible (ESV Study Bible notes that mention the place, articles that name it, and maps or images that depict it; private, on this computer only). The verse reference in the open row opens that verse in the drawer; "Open in reader" loads it in the reader behind the map without closing the map. Nothing in the stop list or the map side panel switches you away from the Map tab.

## Showing other places
Use "Show": places in the open chapter, all places, a book, an era, or a person's places. The "Find a place" box jumps to any place. "Others" shows faint markers for places not in the current selection. Since BE-29, while a filter is active the places outside it are hidden even if "Others" is ticked; use "show all" on the filter chip to see them again.

## Journeys
The Journey menu draws Abraham's journey, the Exodus (from the Numbers 33 stations), Paul's three journeys and the voyage to Rome (the shipwreck on Malta, Acts 27–28). These are reconstructions: stops come from the cited verses, lines are straight, not real roads, and doubtful stops say so.

## Switching to satellite (base maps)
1. In the map toolbar, click Satellite, Plain or Terrain.
2. Satellite uses Sentinel-2 cloudless 2016 (EOX, CC BY 4.0) by default. The menu next to it offers the 2024 edition (personal non-commercial use only) and NASA GIBS daily imagery (pick a date).
3. Plain is the offline Natural Earth map: it works without internet.
4. Terrain adds ETOPO hillshade; "Bathymetry + topography" adds the GEBCO layer. Each overlay has an opacity slider.
5. Place names stay on top of the imagery. The credits for every layer you have on are shown at the bottom right.
Tiles load only for the area you are looking at and the last 400 MB you viewed are kept on this PC so they reopen fast. If the internet is down the map falls back to the Plain map and shows "offline".

## Elevation profile and export
📈 Profile: click points on the map, double-click to finish, and an elevation profile (AWS Terrain Tiles) appears with distance and climb, e.g. Jericho up to Jerusalem. KML and GPX export the shown places (and journeys) with names, coordinates, tiers and verse references, never ESV text.

## Maps in Ask answers
Ask questions like "Where did Abraham travel?", "How far was Jerusalem from Bethlehem?" or "Where was Paul shipwrecked?". The app looks the places up in its map data, computes distances itself (straight-line, never by the AI), gives the AI the verses, and shows a small map card under the answer with an "Open in map" button.

## Where the locations come from
OpenBible.info Bible Geocoding (CC BY 4.0), Theographic Bible Metadata (CC BY-SA 4.0), the Pleiades gazetteer (CC BY 3.0) and Natural Earth (public domain). 1,499 of 1,537 places (98.7% of place mentions) have coordinates: 916 certain, 353 probable, 230 possible, 38 unknown. 296 disputed places keep all their proposed sites. Full list: Sources & licenses.

## Filters: seeing only the places in your selection (BE-29)
When a filter is active, the map shows only the places that belong to it. Places outside the filter are hidden, not shown faintly. A yellow chip at the top of the map says what is shown, for example "Showing 5 places in John 3 — show all". Click "show all" to bring back every place; the chip then offers "apply filter" to turn the filter back on.

These filters drive the map, in this order (the first one that applies wins):
1. A filter set by another view through the map filter (BEMapFilter.set).
2. The Timeline, while it is open and narrowed by Period, Book, Person, or by zooming or panning to a year range. The map shows places named in the verses of the events that the timeline shows.
3. The Ask scope, when it is set to "only" and has passages.
4. An ESV section heading you click in the reader (click it again to clear). The section runs from that heading to the next heading.
5. The map's own "Show" choice: the open chapter (or a verse range typed as the reference, such as John 3:22-36), a book, an era, a person's places, or a list of names.

"All places" in "Show", with no other filter, shows every place as before. If the filter names no located places, the chip says so and a note appears in the middle of the map; the map is not left blank without explanation.

Journey lines follow the filter: a journey is drawn only if at least one of its stops is a shown place whose verse is inside the filter. Region areas and rivers are drawn only for the shown places. The place list beside the map lists the filtered places.


## Journey playback (BE-27)
Pick one journey in **Journey** (Abraham, the Exodus, or one of Paul's journeys) and press **▶ Play**: a marker travels from stop to stop and the line grows behind it, with the stop and its verse shown above the map. Choose the speed, pause, or ⏮ to start again. Tick **follow in reader** to open each stop's verse in the reader behind the map. Journey lines are reconstructions: straight lines between the stops the verses name, not the actual roads.
