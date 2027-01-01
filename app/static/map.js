/* Bible Explorer map panel. Offline-first: the Natural Earth basemap and every place come from this app's own server (data/geo.sqlite);
   satellite and terrain tiles go through /geo/tile/... (config-defined layers, only the visible view, size-capped local cache of viewed tiles).
   Patterns borrowed from the UAP explorer's map view: config-defined bases/overlays with attribution, precision halos, elevation readout
   and profile (terrarium tiles), coordinate-only link-outs, KML/GPX export. No ESV text is ever placed on the map or in exports.
   Public API: window.BEMap.open({ref, place, journey, names}), BEMap.close(), BEMap.renderCard(container, card). */
(function () {
'use strict';
const q1 = s => document.querySelector(s), E = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const J = async p => { const r = await fetch(p, { credentials: 'same-origin' }); const j = await r.json(); if (!r.ok) throw new Error(j.error || r.status); return j; };
const BLANK = 'data:image/gif;base64,R0lGODlhAQABAAAAACH5BAEKAAEALAAAAAABAAEAAAICTAEAOw==';
const TC = { certain: '#1a7f37', probable: '#2f6fd6', possible: '#d98a00', unknown: '#888888' };
const DATA_ATTR = 'Places: <a href="https://www.openbible.info/geo/">OpenBible.info</a> (CC BY 4.0), Theographic (CC BY-SA 4.0), <a href="https://pleiades.stoa.org">Pleiades</a> (CC BY 3.0) · <a href="https://www.naturalearthdata.com">Natural Earth</a>';
const hav = (a, b) => { const R = 6371.0088, r = Math.PI / 180, dl = (b[0] - a[0]) * r, dn = (b[1] - a[1]) * r, x = Math.sin(dl / 2) ** 2 + Math.cos(a[0] * r) * Math.cos(b[0] * r) * Math.sin(dn / 2) ** 2; return 2 * R * Math.asin(Math.sqrt(x)); };
const fmtKm = k => k.toFixed(k < 10 ? 1 : 0) + ' km (' + (k * 0.621371).toFixed(k < 10 ? 1 : 0) + ' mi)';
const M = { built: false, meta: null, all: [], byId: {}, basemap: null, geoms: null, mode: 'chapter', base: null, ov: {}, here: new Set(), herePlaces: [], sel: null, lastRef: null,
  opt: { halos: true, alts: true, areas: true, borders: false, others: true, labels: true }, journeys: new Set(), filter: {}, tool: null };
const MC = () => (M.meta && M.meta.config) || { bases: [], overlays: [] };
const fill = (u, o) => u.replace(/\{(\w+)\}/g, (m, k) => k in o ? o[k] : m);
const linkouts = (lat, lon) => (MC().linkouts?.place || []).map(L => `<a class="linkout" target="_blank" rel="noopener noreferrer" title="Opens ${E(L.name)} in a new tab; sends only these coordinates" href="${E(fill(L.url, { lat: (+lat).toFixed(5), lon: (+lon).toFixed(5) }))}">${E(L.name)} ↗</a>`).join('');
const app = () => (typeof S !== 'undefined' ? S : null);       // app.js state (top-level const in a classic script: shared by name, not on window)
const bookName = o => { const b = (app()?.books || []).find(x => x.osis === o.split('.')[0]); return b ? b.name : o.split('.')[0]; };
const refLabel = o => { const [b, c, v] = o.split('.'); return bookName(o) + ' ' + c + (v ? ':' + v : ''); };

async function ensure() {
  if (M.meta) return;
  M.meta = await J('api/geo/meta'); if (M.meta.available === false) throw new Error(M.meta.error || 'map data missing');
  const r = await J('api/geo/places?limit=2000'); M.all = r.places; for (const p of M.all) M.byId[p.id] = p;
  M.base = localStorage.getItem('bible_map_base') || MC().default_base || 'plain';
  if (!MC().bases.some(b => b.id === M.base)) M.base = 'plain';
}
async function basemapData() { if (!M.basemap) M.basemap = await J('api/geo/basemap'); return M.basemap; }

/* ---------------- panel ---------------- */
function build() {
  if (M.built) return; M.built = true;
  const el = document.createElement('div'); el.id = 'map-panel';          // visible before L.map() so Leaflet measures a real size
  const eras = Object.entries(MC().eras || {});
  const books = (app()?.books || []);
  const sats = MC().bases.filter(b => b.group === 'satellite');
  el.innerHTML = `<div class="ph"><span>🗺 Map</span><span id="map-title" class="dim"></span><span class="sp"></span><span id="map-offline" class="chip warn" hidden title="Remote tiles failed; showing the offline Natural Earth map">offline basemap</span><button id="map-ref" title="Read Wikipedia and the Bible dictionaries (for the selected place, or search)">📖 Reference</button><button id="map-help" title="How the map works">?</button><button id="map-close" title="Close the map (Esc)">✕ Close</button></div>
  <div class="maptb">
    <span class="seg" id="map-seg"><button data-g="satellite" title="Satellite imagery (needs internet; viewed tiles are cached)">Satellite</button><button data-g="plain" title="Offline map from Natural Earth">Plain</button><button data-g="terrain" title="Offline map + terrain shading (NOAA ETOPO, needs internet)">Terrain</button></span>
    <select id="map-base" title="Base map (all layers are defined in app/geo_config.json)">${MC().bases.map(b => `<option value="${b.id}">${E(b.name)}</option>`).join('')}</select>
    <input id="map-gibs" type="date" title="NASA GIBS date (daily imagery)" hidden>
    ${MC().overlays.map(o => `<label title="${E(o.attribution + ' · ' + o.license)}"><input type="checkbox" data-ov="${o.id}"> ${E(o.name.split(' (')[0])}</label><input type="range" min="0" max="1" step="0.05" value="${o.opacity ?? 0.6}" data-op="${o.id}" style="width:50px" title="opacity">`).join('')}
    <span class="sep"></span>
    <label>Show <select id="map-mode"><option value="chapter">Places in the open chapter</option><option value="all">All places</option><option value="book">A book…</option><option value="era">An era…</option><option value="person">A person…</option></select></label>
    <select id="map-book" hidden>${books.map(b => `<option value="${b.osis}">${E(b.name)}</option>`).join('')}</select>
    <select id="map-era" hidden>${eras.map(([k, v]) => `<option value="${k}">${E(v.label)}</option>`).join('')}</select>
    <span id="map-person-box" hidden><input id="map-person" list="map-people" placeholder="Person, e.g. Paul" size="14"><datalist id="map-people"></datalist></span>
    <input id="map-q" placeholder="Find a place…" size="14" list="map-places"><datalist id="map-places"></datalist>
    <label title="Journey lines are reconstructions drawn from the cited verses">Journey <select id="map-journey"><option value="">none</option>${(M.meta.journeys || []).map(j => `<option value="${j.id}">${E(j.label)}</option>`).join('')}<option value="paul-all">All of Paul's journeys</option></select></label>
    <span class="sep"></span>
    <label title="Dashed ring = how precise the location is"><input type="checkbox" data-opt="halos"> Halos</label>
    <label title="Other proposed sites for disputed places (ghost markers)"><input type="checkbox" data-opt="alts"> Alternates</label>
    <label title="Regions as areas, rivers as lines (OpenBible.info geometry)"><input type="checkbox" data-opt="areas"> Areas &amp; rivers</label>
    <label title="Show places outside the current selection faintly"><input type="checkbox" data-opt="others"> Others</label>
    <label title="Modern borders (Natural Earth), for orientation only"><input type="checkbox" data-opt="borders"> Modern borders</label>
    <span class="sep"></span>
    <button id="map-dock" title="Show the map beside the reader, or full width">◧ Beside reader</button><button id="map-fit" title="Zoom to the shown places">Fit</button><button id="map-profile" title="Draw a line (click points, double-click to finish) for an elevation profile">📈 Profile</button>
    <button id="map-kml" title="Download the shown places (and journey) as KML for Google Earth">⇩ KML</button><button id="map-gpx" title="Download as GPX">⇩ GPX</button>
    <span class="sp"></span><span id="map-readout" class="readout">click the map for elevation</span>
  </div>
  <div class="mapbody"><div class="maphost"><div id="map-leaflet"></div></div>
    <div class="be-rz be-rz-x mapside-resize" id="mapside-resize" role="separator" aria-orientation="vertical" tabindex="0" title="Drag to change the width of the places / journey stop list (double-click to reset)"></div>
    <div class="mapside"><div class="pb" id="map-side"></div><div class="src" id="map-src"></div></div><aside id="map-drawer" hidden><div id="md-tabs" class="md-tabs"></div><div id="md-body" class="pb"></div></aside></div>
  <div class="profhost" id="map-prof"></div>`;
  el.insertAdjacentHTML('afterbegin', '<div class="map-resize" id="map-resize" role="separator" aria-orientation="vertical" tabindex="0" title="Drag to resize the map (double-click to reset)"></div>');   // BE-8
  document.body.appendChild(el);
  q1('#map-close').onclick = close; q1('#map-help').onclick = help;
  q1('#map-ref').onclick = () => { const p = M.sel && M.byId[M.sel]; if (window.BEMapDrawer && p) BEMapDrawer.open({ kind: 'place', id: p.id, name: p.label, type: 'Place' }); else if (window.BERef && p) BERef.open({ id: p.id, name: p.label, type: 'Place' }); else { const b = document.getElementById('ref-btn'); if (b) b.click(); } };   // BE-8: in-map drawer
  q1('#map-seg').onclick = ev => { const b = ev.target.closest('button[data-g]'); if (!b) return; group(b.dataset.g); try { localStorage.setItem('bible_map_mode', b.dataset.g); } catch {} };   // BE-34: remember an explicit Satellite / Plain / Terrain choice
  q1('#map-base').onchange = () => { setBase(q1('#map-base').value); try { localStorage.setItem('bible_map_mode', isSat() ? 'satellite' : (MC().overlays.some(o => o.group === 'terrain' && M.ov[o.id]) ? 'terrain' : 'plain')); } catch {} };   // BE-34
  q1('#map-gibs').onchange = () => setBase(M.base, true);
  el.querySelectorAll('[data-ov]').forEach(c => c.onchange = () => { setOverlay(c.dataset.ov, c.checked); const od = MC().overlays.find(o => o.id === c.dataset.ov); if (od && od.group === 'terrain' && !isSat()) { try { localStorage.setItem('bible_map_mode', c.checked ? 'terrain' : 'plain'); } catch {} } });   // BE-34
  el.querySelectorAll('[data-op]').forEach(c => c.oninput = () => M.ov[c.dataset.op] && M.ov[c.dataset.op].setOpacity(+c.value));
  el.querySelectorAll('[data-opt]').forEach(c => { c.checked = M.opt[c.dataset.opt]; c.onchange = () => { M.opt[c.dataset.opt] = c.checked; if (c.dataset.opt === 'borders') drawBorders(); else render(); }; });
  q1('#map-mode').onchange = () => { M.mode = q1('#map-mode').value; modeUi(); refresh(true); };
  q1('#map-book').onchange = q1('#map-era').onchange = () => refresh(true);
  q1('#map-person').onchange = () => refresh(true);
  q1('#map-person').oninput = async () => { const v = q1('#map-person').value; if (v.length < 2) return; const r = await J('api/geo/people?q=' + encodeURIComponent(v)); q1('#map-people').innerHTML = r.people.map(p => `<option value="${E(p.label)} · ${E(p.id)}">`).join(''); };
  q1('#map-places').innerHTML = M.all.filter(p => p.lat != null).slice(0, 1600).map(p => `<option value="${E(p.label)}${p.modern_name && p.modern_name !== p.label ? ' · ' + E(p.modern_name) : ''} · ${E(p.id)}">`).join('');
  q1('#map-q').onchange = () => { const v = q1('#map-q').value, m = v.match(/(place:[\w\-]+)\s*$/); const p = m ? M.byId[m[1]] : M.all.find(x => x.label.toLowerCase() === v.trim().toLowerCase());
    if (p) { selectPlace(p.id, true); } };
  q1('#map-journey').onchange = () => { const v = q1('#map-journey').value; M.journeys = new Set(v === 'paul-all' ? ['journey:paul-1', 'journey:paul-2', 'journey:paul-3', 'journey:paul-rome'] : v ? [v] : []); drawJourneys(true); };
  const dock = on => { el.classList.toggle('docked', on); q1('#map-dock').classList.toggle('on', on); try { localStorage.setItem('be.map.docked', on ? '1' : '0'); } catch {} setTimeout(() => M.map && M.map.invalidateSize(), 0); };
  q1('#map-dock').onclick = () => dock(!el.classList.contains('docked'));
  let dk = null; try { dk = localStorage.getItem('be.map.docked'); } catch {} dock(dk ? dk === '1' : innerWidth >= 1300);
  initMapResize(el, dock);   // BE-8
  q1('#map-fit').onclick = () => fit(); q1('#map-profile').onclick = () => setTool(M.tool ? null : 'profile');
  q1('#map-kml').onclick = () => exportGeo('kml'); q1('#map-gpx').onclick = () => exportGeo('gpx');
  document.addEventListener('keydown', ev => { if (ev.key === 'Escape' && !q1('#map-panel').hidden) { if (M.tool) setTool(null); else close(); } });
  initMap();
  // BE-34: Terrain mode (plain map + NOAA ETOPO terrain shading) is the default when opening the map.
  // An explicit saved choice (bible_map_mode, set by the Satellite / Plain / Terrain buttons, the base list, or the terrain checkboxes) wins.
  let mm = null; try { mm = localStorage.getItem('bible_map_mode'); } catch {}
  if (mm === 'plain' || mm === 'satellite') { if (mm === 'satellite' && !isSat()) group('satellite'); if (mm === 'plain') group('plain'); } else group('terrain');
  segUi();
}
function modeUi() { q1('#map-book').hidden = M.mode !== 'book'; q1('#map-era').hidden = M.mode !== 'era'; q1('#map-person-box').hidden = M.mode !== 'person'; q1('#map-mode').value = M.mode; }

/* ---------------- Leaflet ---------------- */
function initMap() {
  const v = MC().default_view || { lat: 31.8, lon: 35.3, zoom: 7 };
  const map = L.map('map-leaflet', { preferCanvas: true, minZoom: 3, maxZoom: 16, zoomControl: true, worldCopyJump: false, maxBounds: [[-10, -40], [65, 90]] }).setView([v.lat, v.lon], v.zoom);
  M.map = map;
  for (const [n, z] of [['basemap', 150], ['areas', 360], ['ghosts', 420], ['routes', 430], ['places', 450]]) { map.createPane(n).style.zIndex = z; }
  map.getPane('basemap').style.pointerEvents = 'none';
  M.rBase = L.canvas({ pane: 'basemap' }); M.rAreas = L.svg({ pane: 'areas' }); M.rPlaces = L.canvas({ pane: 'places', tolerance: 4 }); M.rGhost = L.svg({ pane: 'ghosts' });
  map.attributionControl.setPrefix(DATA_ATTR);
  L.control.scale({ imperial: true }).addTo(map);
  M.gBase = L.layerGroup().addTo(map); M.gBorders = L.layerGroup().addTo(map); M.gAreas = L.layerGroup().addTo(map); M.gHalo = L.layerGroup().addTo(map); M.gGhost = L.layerGroup().addTo(map);
  M.gPlaces = L.layerGroup().addTo(map); M.gLabels = L.layerGroup().addTo(map); M.gRoutes = L.layerGroup().addTo(map); M.gSel = L.layerGroup().addTo(map); M.gNeLbl = L.layerGroup().addTo(map);
  map.on('moveend', () => layout());
  map.on('click', async e => { if (M.tool) return toolClick(e); const { lat, lng } = e.latlng; const ro = q1('#map-readout'); ro.textContent = lat.toFixed(4) + ', ' + lng.toFixed(4) + ' · …';
    try { ro.textContent = lat.toFixed(4) + ', ' + lng.toFixed(4) + ' · elevation ' + fmtElev(await elevationAt(lat, lng)) + ' (AWS Terrain Tiles, approximate)'; } catch { ro.textContent = lat.toFixed(4) + ', ' + lng.toFixed(4) + ' · elevation unavailable offline'; } });
  map.on('contextmenu', e => L.popup().setLatLng(e.latlng).setContent(`<b>${e.latlng.lat.toFixed(5)}, ${e.latlng.lng.toFixed(5)}</b><div>${linkouts(e.latlng.lat, e.latlng.lng)}</div>`).openOn(map));
  map.on('dblclick', e => { if (M.tool) { L.DomEvent.stop(e); finishTool(); } });
  new ResizeObserver(() => map.invalidateSize()).observe(q1('#map-leaflet'));
  drawBasemap(); setBase(M.base);
}
async function drawBasemap() {
  const B = await basemapData(); const sat = isSat();
  M.gBase.clearLayers();
  const add = (fc, st) => L.geoJSON(fc, { pane: 'basemap', renderer: M.rBase, interactive: false, style: st }).addTo(M.gBase);
  add(B.land, { stroke: false, fillColor: '#efe6cf', fillOpacity: 1 });
  add(B.lakes, { color: '#7aa6c8', weight: 0.6, fillColor: '#a8c6dd', fillOpacity: 1 });
  add(B.rivers, f => ({ color: '#5d8fbf', weight: (f.properties.scalerank ?? 8) <= 4 ? 1.6 : 0.9, opacity: 0.9 }));
  add(B.coast, { color: '#6d8fae', weight: 0.8 });
  M.neLbl = [];
  for (const [fc, cls] of [[B.seas, 'sea'], [B.regions, 'desert']]) for (const f of fc.features) { if (!f.properties.name) continue; const c = L.geoJSON(f).getBounds().getCenter(); M.neLbl.push({ c, name: f.properties.name, cls, rank: f.properties.scalerank ?? 5 }); }
  drawBorders(); neLabels();
}
function drawBorders() { M.gBorders.clearLayers(); if (!M.opt.borders || !M.basemap) return; L.geoJSON(M.basemap.countries, { pane: 'basemap', renderer: M.rBase, interactive: false, style: { color: '#a07a9a', weight: 0.8, dashArray: '4 3', fill: false } }).addTo(M.gBorders); }
function neLabels() { if (!M.map || !M.neLbl) return; M.gNeLbl.clearLayers(); const z = M.map.getZoom(), b = M.map.getBounds().pad(0.1), sz = M.map.getSize(); const occ = M.occ || new Occ();
  if (isSat() && z > 7) return;
  for (const l of M.neLbl) if (b.contains(l.c) && l.rank <= z + (l.cls === 'sea' ? 1 : 0)) {
    const pt = M.map.latLngToContainerPoint(l.c), w = textW(l.name, 'italic 12px Georgia, serif') + 4, rc = { x: pt.x - w / 2, y: pt.y - 8, w, h: 16 };
    if (rc.x < 0 || rc.y < 0 || rc.x + rc.w > sz.x || rc.y + rc.h > sz.y || !occ.free(rc)) continue; occ.add(rc);
    L.marker(l.c, { pane: 'basemap', interactive: false, keyboard: false, icon: L.divIcon({ className: 'nelbl ' + l.cls, html: '<span>' + E(l.name) + '</span>', iconSize: [0, 0] }) }).addTo(M.gNeLbl); } }
function isSat() { const b = MC().bases.find(x => x.id === M.base); return !!b && b.group === 'satellite'; }
function group(g) {
  const ov = MC().overlays.find(o => o.group === 'terrain');
  if (g === 'satellite') { const d = MC().bases.find(b => b.id === MC().default_base && b.group === 'satellite') || MC().bases.find(b => b.group === 'satellite'); setBase(isSat() ? M.base : d.id); }
  if (g === 'plain') { setBase('plain'); if (ov) setOverlay(ov.id, false); }
  if (g === 'terrain') { setBase('plain'); if (ov) setOverlay(ov.id, true); }
}
function segUi() { const ter = MC().overlays.some(o => o.group === 'terrain' && M.ov[o.id]);
  document.querySelectorAll('#map-seg button').forEach(b => b.classList.toggle('on', b.dataset.g === (isSat() ? 'satellite' : ter ? 'terrain' : 'plain'))); }
function tileUrl(def) { let u = 'geo/tile/' + def.id + '/{z}/{x}/{y}'; if (def.type === 'gibs') { const d = q1('#map-gibs').value || new Date(Date.now() - 2 * 864e5).toISOString().slice(0, 10); u += '?t=' + d; } return u; }
function tileLayer(def, extra) {
  const L1 = L.tileLayer(tileUrl(def), Object.assign({ attribution: def.attribution, maxNativeZoom: def.max_zoom || 15, maxZoom: 16, minZoom: def.min_zoom || 0, errorTileUrl: BLANK, keepBuffer: 1 }, extra || {}));
  L1.on('tileerror', () => { M.tileErr = (M.tileErr || 0) + 1; if (M.tileErr > 6) q1('#map-offline').hidden = false; });
  L1.on('tileload', () => { M.tileErr = 0; q1('#map-offline').hidden = true; });
  return L1;
}
function setBase(id, force) {
  const def = MC().bases.find(b => b.id === id) || MC().bases[0];
  if (M.baseLayer && (force || M.baseId !== def.id)) { M.baseLayer.remove(); M.baseLayer = null; }
  M.base = def.id; localStorage.setItem('bible_map_base', def.id); q1('#map-base').value = def.id; q1('#map-gibs').hidden = def.type !== 'gibs';
  if (def.type !== 'offline' && !M.baseLayer) { M.baseLayer = tileLayer(def).addTo(M.map); M.baseId = def.id; }
  if (def.type === 'offline') M.baseId = def.id;
  q1('#map-offline').hidden = true; M.tileErr = 0; segUi(); layout(); srcBox();
}
function setOverlay(id, on) {
  const def = MC().overlays.find(o => o.id === id); if (!def) return; const cb = document.querySelector(`[data-ov="${id}"]`); if (cb) cb.checked = on;
  if (on && !M.ov[id]) { const op = +(document.querySelector(`[data-op="${id}"]`)?.value ?? def.opacity ?? 0.6); M.ov[id] = tileLayer(def, { opacity: op, zIndex: 5 }).addTo(M.map); }
  if (!on && M.ov[id]) { M.ov[id].remove(); delete M.ov[id]; }
  segUi(); srcBox();
}
function srcBox() {
  const act = [MC().bases.find(b => b.id === M.base), ...Object.keys(M.ov).map(k => MC().overlays.find(o => o.id === k))].filter(Boolean);
  q1('#map-src').innerHTML = 'Layers: ' + act.map(a => `${E(a.name)} — ${a.attribution} (${E(a.license)})`).join(' · ') + '<br>Coordinates: OpenBible.info Bible Geocoding (CC BY 4.0), Theographic (CC BY-SA 4.0), Pleiades (CC BY 3.0). Confidence tiers follow OpenBible\'s scores; journey lines are reconstructions. ESV Study Bible maps stay in your private gallery.';
}

/* ---------------- which places ---------------- */
async function refresh(fitAfter) {
  const S = app(); let url = null, title = '';
  if (M.mode === 'chapter' && S) { url = 'api/geo/places?ref=' + encodeURIComponent(S.ref); title = 'places named in ' + S.ref; M.lastRef = S.ref; }
  else if (M.mode === 'book') { url = 'api/geo/places?book=' + q1('#map-book').value; title = 'places named in ' + q1('#map-book').selectedOptions[0].text; }
  else if (M.mode === 'era') { url = 'api/geo/places?era=' + q1('#map-era').value; title = q1('#map-era').selectedOptions[0].text; }
  else if (M.mode === 'person') { const v = q1('#map-person').value, m = v.match(/(person:[\w\-]+)/); if (m) { url = 'api/geo/places?person=' + m[1]; title = 'places linked to ' + v.split(' · ')[0]; } }
  if (M.mode === 'names' && M.names) { url = 'api/geo/places?names=' + encodeURIComponent(M.names.join(',')); title = M.names.join(', '); }
  if (url) { const r = await J(url); M.herePlaces = r.places; } else M.herePlaces = M.mode === 'all' ? M.all : [];
  if (M.mode === 'all') title = 'all ' + M.all.filter(p => p.lat != null).length + ' located places';
  M.here = new Set(M.herePlaces.map(p => p.id));
  q1('#map-title').textContent = '· ' + title;
  if (M.opt.areas && !M.geoms) { try { M.geoms = {}; for (const g of (await J('api/geo/geometry')).geometry) (M.geoms[g.place_id] = M.geoms[g.place_id] || []).push(g); } catch { M.geoms = null; } }
  await loadAlts(); render(); list(); if (fitAfter) fit();
}
async function loadAlts() {
  M.alts = M.alts || {};
  const need = M.herePlaces.filter(p => p.disputed && !M.alts[p.id] && M.mode !== 'all').slice(0, 40);
  await Promise.all(need.map(async p => { try { const d = await J('api/geo/place?id=' + encodeURIComponent(p.id)); M.alts[p.id] = d.candidates.filter(c => !c.is_best && c.lat != null); M.detail = M.detail || {}; M.detail[p.id] = d; } catch {} }));
}
function radius(p, hot) { return Math.min(11, (hot ? 4 : 2.5) + Math.sqrt(p.mentions || 0) * (hot ? 0.45 : 0.2)); }
function render() {
  if (!M.map) return; M.gPlaces.clearLayers(); M.gHalo.clearLayers(); M.gGhost.clearLayers(); M.gAreas.clearLayers(); M.items = [];
  const hot = M.restrict ? M.restrict : (M.mode === 'all' ? null : M.here);
  for (const p of M.all) {
    if (p.lat == null) continue; const h = !hot || hot.has(p.id);
    if (!h && (!M.opt.others || M.restrict || M.hideOthers)) continue;
    const c = TC[p.tier] || '#888', sel = M.sel === p.id;
    const mk = L.circleMarker([p.lat, p.lon], { renderer: M.rPlaces, pane: 'places', radius: radius(p, h && hot), color: sel ? '#000' : h && hot ? '#111' : '#fff', weight: sel ? 3 : h && hot ? 1.5 : 0.8, fillColor: c, fillOpacity: h ? 0.95 : 0.35, opacity: h ? 1 : 0.4 });
    mk.bindTooltip(`${E(p.label)}${p.modern_name && p.modern_name !== p.label ? ' — ' + E(p.modern_name) : ''}<br>${p.tier}${p.disputed ? ' · disputed' : ''} · ${p.mentions} verses${p.here && hot ? ' · ' + p.here + ' here' : ''}`);
    mk.on('click', ev => { L.DomEvent.stop(ev); selectPlace(p.id); });
    const it = { p, h: !!(hot && h), faint: !h, sel, layers: [mk], rad: radius(p, h && hot) }; M.items.push(it);
    if (h && hot && p.disputed) { const ring = L.circleMarker([p.lat, p.lon], { renderer: M.rPlaces, pane: 'places', radius: radius(p, true) + 4, color: '#b00000', weight: 1.5, dashArray: '3 3', fill: false, interactive: false }); it.layers.push(ring); }
    if (M.opt.halos && h && hot && p.precision_m && p.precision_m >= 400 && p.precision_m <= 60000 && p.kind !== 'region' && !(M.opt.areas && M.geoms && M.geoms[p.id])) L.circle([p.lat, p.lon], { radius: Math.min(p.precision_m, 250000), pane: 'areas', renderer: M.rAreas, color: c, weight: 1, dashArray: '5 4', fillColor: c, fillOpacity: 0.06, interactive: false }).addTo(M.gHalo);
  }
  // areas and rivers (OpenBible.info geometry) for the shown places, or the selected one
  if (M.opt.areas && M.geoms) for (const id of new Set([...(hot ? (M.restrict ? [...M.restrict] : [...M.here]) : Object.keys(M.geoms)), ...(M.sel ? [M.sel] : [])])) for (const g of (M.geoms[id] || [])) {
    const p = M.byId[id]; if (!p) continue; if (!hot && id !== M.sel && g.role !== 'line') continue;   // all-places view: rivers only, areas for the selected place
    const c = TC[p.tier] || '#888', water = p.kind === 'water' || p.kind === 'line';
    const st = g.role === 'line' ? { color: '#1f6fd0', weight: hot ? 3 : 1.5, opacity: 0.85 } : g.role === 'area_outer' ? { color: c, weight: 1, dashArray: '6 4', fillOpacity: 0.04 } : water ? { color: '#1f6fd0', weight: 1, fillColor: '#3b8ee6', fillOpacity: 0.25 } : { color: c, weight: 1.2, fillColor: c, fillOpacity: hot ? 0.12 : 0.06 };
    L.geoJSON(g.geojson, { pane: 'areas', renderer: M.rAreas, style: Object.assign({ interactive: true }, st) }).bindTooltip(E(p.label) + (g.note ? ' · ' + E(g.note) : '') + ' · ' + (g.role === 'line' ? 'river/route line' : 'area') + ' (OpenBible.info)', { sticky: true }).on('click', ev => { L.DomEvent.stop(ev); selectPlace(id); }).addTo(M.gAreas);
  }
  // alternates as linked ghost markers
  if (M.opt.alts) for (const [id, alts] of Object.entries(M.alts || {})) {
    if (hot && !hot.has(id) && id !== M.sel) continue; if (!hot && id !== M.sel) continue; const p = M.byId[id]; if (!p || p.lat == null) continue;
    for (const a of alts) {
      L.polyline([[p.lat, p.lon], [a.lat, a.lon]], { pane: 'ghosts', renderer: M.rGhost, color: '#666', weight: 1, dashArray: '2 4', interactive: false }).addTo(M.gGhost);
      L.circleMarker([a.lat, a.lon], { pane: 'ghosts', renderer: M.rGhost, radius: 6, color: '#444', weight: 1.5, dashArray: '3 2', fillColor: '#fff', fillOpacity: 0.35 })
        .bindTooltip(`<b>Alternative site for ${E(p.label)}:</b> ${E(a.label)}<br>${E((a.attribution || '').slice(0, 220))}<br><i>${a.score ? 'OpenBible score ' + a.score + ' · ' : ''}${a.km_from_best} km from the best site</i>`)
        .on('click', ev => { L.DomEvent.stop(ev); selectPlace(id); }).addTo(M.gGhost);
    }
  }
  layout(); drawJourneys(false);
}
/* ---------------- BE-8: drag-resizable map panel (shared helper static/resize.js) ---------------- */
function mapRedraw() { if (!M.map) return; M.map.invalidateSize({ animate: false }); layout(); }
function initMapResize(el, dock) {
  if (!window.BEResize) return;
  const docked = () => el.classList.contains('docked');
  const defW = () => docked() ? Math.max(320, innerWidth - Math.max(0.46 * innerWidth, 560)) : innerWidth;
  const bounds = () => ({ min: 320, max: innerWidth });
  let raf = 0;
  const during = () => { if (raf) return; raf = requestAnimationFrame(() => { raf = 0; mapRedraw(); }); };
  M.resize = BEResize.attach({ handle: '#map-resize', axis: 'x', sign: -1, key: () => docked() ? 'bible_map_w_docked' : 'bible_map_w_full',
    defaultSize: defW, bounds, getSize: () => el.getBoundingClientRect().width,
    apply: v => { if (Math.abs(v - defW()) < 2) { el.classList.remove('sized'); el.style.removeProperty('--map-w'); } else { el.classList.add('sized'); el.style.setProperty('--map-w', v + 'px'); } },
    onDrag: during, onEnd: mapRedraw });
  q1('#map-dock').addEventListener('click', () => setTimeout(() => { M.resize && M.resize.restore(); M.sideResize && M.sideResize.restore(); mapRedraw(); }, 0));
  initMapSideResize(el);   // BE-11   // each mode (docked / full) keeps its own width
}
function initMapSideResize(el) {   // BE-11: drag handle between the map and the places / journey stop list on its right
  if (!window.BEResize) return;
  const docked = () => el.classList.contains('docked');
  const defW = () => docked() ? 280 : 360;
  const sideEl = () => el.querySelector('.mapside');
  const bounds = () => { const w = el.getBoundingClientRect().width; return {min: 180, max: Math.max(180, w - 260)}; };
  let raf = 0;
  const during = () => { if (raf) return; raf = requestAnimationFrame(() => { raf = 0; mapRedraw(); }); };
  M.sideResize = BEResize.attach({handle: '#mapside-resize', axis: 'x', sign: -1, key: () => docked() ? 'bible_mapside_w_docked' : 'bible_mapside_w_full',
    defaultSize: defW, bounds, getSize: () => sideEl().getBoundingClientRect().width,
    apply: v => { if (Math.abs(v - defW()) < 2) { el.classList.remove('side-sized'); el.style.removeProperty('--mapside-w'); } else { el.classList.add('side-sized'); el.style.setProperty('--mapside-w', v + 'px'); } },
    onDrag: during, onEnd: mapRedraw, bodyClass: 'be-resizing-x'});
}

/* ---------------- clustering + label collision engine ----------------
   layout() runs on every move/zoom: (1) cluster nearby markers into count bubbles at low/mid zoom, (2) place text labels greedily by priority
   (selected, open-chapter, confidence tier, mentions) and hide any label that would overlap one already placed, (3) place the basemap
   (sea/region) labels last, under the same rule. A hidden label's full name is still in the marker's hover tooltip. */
const TIER_RANK = { certain: 3, probable: 2, possible: 1, unknown: 0 };
const prio = it => (it.sel ? 1e12 : 0) + (it.h ? 1e11 : 0) + (TIER_RANK[it.p.tier] || 0) * 1e8 + Math.min(it.p.mentions || 0, 9e7);
const _mc = document.createElement('canvas').getContext('2d'), _mw = {};
function textW(txt, font) { const k = font + '|' + txt; return _mw[k] ?? (_mw[k] = (_mc.font = font, _mc.measureText(txt).width)); }
const hit = (a, b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
class Occ {   // occupied pixel rectangles, bucketed on a coarse grid so collision tests stay fast
  constructor() { this.g = new Map(); this.n = 0; }
  _k(r, f) { const x0 = Math.floor(r.x / 64), x1 = Math.floor((r.x + r.w) / 64), y0 = Math.floor(r.y / 64), y1 = Math.floor((r.y + r.h) / 64); for (let i = x0; i <= x1; i++) for (let j = y0; j <= y1; j++) f(i + ',' + j); }
  free(r) { let ok = true; this._k(r, k => { if (!ok) return; for (const o of (this.g.get(k) || [])) if (hit(r, o)) { ok = false; return; } }); return ok; }
  add(r) { this.n++; this._k(r, k => { let a = this.g.get(k); if (!a) this.g.set(k, a = []); a.push(r); }); }
}
const CL_MAXZ = 12, CL_R = 13;
function layout() {
  if (!M.map || !M.items) return;
  const map = M.map, z = map.getZoom(), sz = map.getSize(), bnd = map.getBounds().pad(0.05), sat = isSat(), hot = M.restrict ? M.restrict : (M.mode === 'all' ? null : M.here);
  M.gPlaces.clearLayers(); M.gLabels.clearLayers(); M.occ = new Occ();
  const vis = [];
  for (const it of M.items) { const p = it.p; if (!bnd.contains([p.lat, p.lon])) continue; it.pt = map.latLngToContainerPoint([p.lat, p.lon]); it.k = prio(it); vis.push(it); }
  vis.sort((a, b) => b.k - a.k);
  // (1) clustering: greedy by priority; the selected place and faint "others" far from anything stay individual
  const clusters = []; const single = [];
  for (const it of vis) {
    if (it.sel || z > CL_MAXZ || it.p.kind === 'region') { single.push(it); continue; }
    const R = it.faint ? CL_R + 3 : CL_R; let c = null;
    for (const k of clusters) { const dx = k.pt.x - it.pt.x, dy = k.pt.y - it.pt.y; if (dx * dx + dy * dy <= R * R) { c = k; break; } }
    if (c) c.members.push(it); else clusters.push({ seed: it, pt: it.pt, members: [it] });
  }
  const bubbles = [];
  for (const k of clusters) { if (k.members.length === 1) single.push(k.seed); else bubbles.push(k); }
  for (const it of single) { for (const l of it.layers) l.addTo(M.gPlaces); const r = it.rad + 2; M.occ.add({ x: it.pt.x - r, y: it.pt.y - r, w: 2 * r, h: 2 * r }); }
  for (const k of bubbles) {
    const n = k.members.length, d = n < 4 ? 24 : n < 10 ? 24 : n < 100 ? 30 : 36, anyHot = k.members.some(m => m.h), tr = k.seed.p.tier;
    const names = k.members.slice(0, 8).map(m => E(m.p.label)).join(', ') + (n > 8 ? ' … +' + (n - 8) + ' more' : '');
    const mk = L.marker([k.seed.p.lat, k.seed.p.lon], { pane: 'places', keyboard: false, icon: L.divIcon({ className: 'mclust' + (anyHot ? ' here' : '') + (sat ? ' sat' : ''), html: `<div style="width:${d}px;height:${d}px;line-height:${d - 5}px;font-size:var(--fs-small);border-width:${n < 4 ? 2 : 3}px;border-color:${TC[tr] || '#888'}">${n}</div>`, iconSize: [d, d] }) });
    mk.bindTooltip(`<b>${n} places</b> (click to zoom in)<br>${names}`);
    mk.on('click', ev => { L.DomEvent.stop(ev); const bb = L.latLngBounds(k.members.map(m => [m.p.lat, m.p.lon])); if (bb.getSouthWest().equals(bb.getNorthEast()) || z >= CL_MAXZ) map.setView(bb.getCenter(), Math.min(16, z + 3), { animate: false }); else map.fitBounds(bb, { padding: [60, 60], maxZoom: Math.min(14, z + 4), animate: false }); });
    mk.addTo(M.gPlaces); M.occ.add({ x: k.pt.x - d / 2, y: k.pt.y - d / 2, w: d, h: d });
  }
  // (2) labels, in priority order. Zoom-dependent density: low zoom shows only well-known places, more as you zoom in.
  const thr = z <= 5 ? 150 : z <= 6 ? 60 : z <= 7 ? 25 : z <= 8 ? 8 : z <= 9 ? 3 : z <= 10 ? 1 : 0;
  let shown = 0, hidden = 0;
  const lblItems = single.concat(bubbles.map(k => ({ p: k.seed.p, pt: k.pt, k: k.seed.k, sel: false, h: k.members.some(m => m.h), faint: k.seed.faint, rad: (k.members.length < 4 ? 9 : k.members.length < 10 ? 12 : k.members.length < 100 ? 15 : 18), more: k.members.length - 1 }))).sort((a, b) => b.k - a.k);
  for (const it of lblItems) {
    const p = it.p, imp = it.sel || it.h; if (it.faint && (!M.opt.others || M.restrict || M.hideOthers)) continue;
    if (!imp && (p.mentions || 0) < thr) { hidden++; continue; }
    if (!imp && it.faint && z < 8) { hidden++; continue; }
    const txt = p.label.replace(/ \(of Palestine\)$/, '') + (p.disputed && it.h && !it.more ? ' ?' : '') + (it.more ? ' +' + it.more : '');
    const reg = p.kind === 'region', big = it.sel || it.h, font = (reg ? 'italic bold 12px ' : big ? 'bold 12.5px ' : 'bold 12px ') + 'Segoe UI, Arial, sans-serif';
    const w = textW(txt, font) + (reg ? txt.length : 0) + 4, h = big ? 17 : 16, r0 = it.rad + 3, x = it.pt.x, y = it.pt.y;
    const opts = [['r', { x: x + r0, y: y - h / 2, w, h }], ['l', { x: x - r0 - w, y: y - h / 2, w, h }], ['t', { x: x - w / 2, y: y - r0 - h, w, h }], ['b', { x: x - w / 2, y: y + r0, w, h }]];
    let pos = null;
    for (const [c, rc] of opts) { if (rc.x < 0 || rc.y < 0 || rc.x + rc.w > sz.x || rc.y + rc.h > sz.y) continue; if (M.occ.free(rc)) { pos = [c, rc]; break; } }
    if (!pos) { hidden++; continue; }
    M.occ.add(pos[1]); shown++;
    L.marker([p.lat, p.lon], { pane: 'places', interactive: false, keyboard: false, icon: L.divIcon({ className: 'maplbl lp-' + pos[0] + (sat ? ' sat' : '') + (it.h ? ' here' : '') + (it.sel ? ' sel' : '') + (reg ? ' region' : ''), html: '<span>' + E(txt) + '</span>', iconSize: [0, 0] }) }).addTo(M.gLabels);
  }
  M.lblStat = { shown, hidden, clusters: bubbles.length }; neLabels();
}
function fit() {
  M.map.invalidateSize();
  const pts = (M.restrict ? M.all.filter(p => M.restrict.has(p.id)) : (M.mode === 'all' ? M.all : M.herePlaces)).filter(p => p.lat != null && !(p.kind === 'region' && (p.precision_m || 0) > 300000)).map(p => [p.lat, p.lon]);
  for (const j of M.journeys) { const jj = (M.jdata || {})[j]; if (jj) for (const s of jj.stops) if (s.lat != null) pts.push([s.lat, s.lon]); }
  if (!pts.length) return; if (pts.length === 1) return M.map.setView(pts[0], 10);
  // ignore far outliers (e.g. one mention of Tarshish or Rome) when many places cluster together: fit the 5th-95th percentile box
  if (pts.length >= 25 && !M.journeys.size) {
    const q = (a, f) => a[Math.min(a.length - 1, Math.max(0, Math.round(f * (a.length - 1))))];
    const la = pts.map(p => p[0]).sort((a, b) => a - b), lo = pts.map(p => p[1]).sort((a, b) => a - b);
    return M.map.fitBounds([[q(la, .05), q(lo, .05)], [q(la, .95), q(lo, .95)]], { padding: [30, 30], maxZoom: 11, animate: false });
  }
  M.map.fitBounds(pts, { padding: [40, 40], maxZoom: 11, animate: false });
}
function list() {
  const S = app(), hot = M.restrictList || M.herePlaces, side = q1('#map-side'); if (M.sel) return;   // BE-29
  const unl = hot.filter(p => p.lat == null);
  side.innerHTML = `<div class="legend">${Object.entries(TC).map(([k, c]) => `<span><i style="background:${c}"></i>${k}</span>`).join('')}<span><i class="ghost"></i>alternative site</span><span style="color:var(--map-disputed-fg)">◌ disputed</span></div>
    <h4>${E(M.restrictList && M.restrictTitle ? M.restrictTitle : q1('#map-title').textContent.replace(/^· /, ''))} (${hot.length})</h4>
    ${M.mode === 'chapter' ? '<div class="dim">Follows the reader: open another chapter and the map updates.</div>' : ''}
    <div class="plist">${hot.filter(p => p.lat != null).slice(0, 400).map(p => `<div class="pi" data-id="${E(p.id)}"><span class="dot" style="background:${TC[p.tier]}"></span><b>${E(p.label)}</b><span class="dim">${E(p.modern_name && p.modern_name !== p.label ? p.modern_name : '')}</span><span class="sp"></span>${p.disputed ? '<span class="disp">disputed</span>' : ''}<span class="dim">${p.here || p.mentions}</span></div>`).join('')}</div>
    ${unl.length ? `<h4>Not on the map (${unl.length})</h4><div class="plist">${unl.map(p => `<div class="pi" data-id="${E(p.id)}"><span class="dot" style="background:var(--map-marker-unknown)"></span>${E(p.label)} <span class="dim">${E((p.note || '').slice(0, 80))}</span></div>`).join('')}</div>` : ''}
    <h4>Coverage</h4><div class="dim">${covText()}</div>`;
  side.onclick = ev => { const r = ev.target.closest('.pi'); if (r) selectPlace(r.dataset.id, true); };
}
function covText() { const c = M.meta.coverage || {}, P = c.places || {}, V = c.mentions || {}; if (!P.total) return '';
  return `${P.with_coords} of ${P.total} places located (${P.certain} certain, ${P.probable} probable, ${P.possible} possible, ${P.unknown} unknown); ${V.with_coords} of ${V.total} verse mentions (${(100 * V.with_coords / V.total).toFixed(1)}%). ${P.disputed} disputed places keep their alternatives.`; }

/* ---------------- one place ---------------- */
async function selectPlace(id, fly) {
  M.sel = id; const p = M.byId[id]; let d = (M.detail || {})[id];
  if (!d) { d = await J('api/geo/place?id=' + encodeURIComponent(id)); M.detail = M.detail || {}; M.detail[id] = d; }
  M.alts = M.alts || {}; M.alts[id] = d.candidates.filter(c => !c.is_best && c.lat != null);
  if (fly && d.lat != null && M.alts[id].length && d.disputed) M.map.fitBounds([[d.lat, d.lon], ...M.alts[id].map(a => [a.lat, a.lon])], { padding: [50, 50], maxZoom: 10, animate: false });
  else if (fly && d.lat != null) M.map.setView([d.lat, d.lon], Math.max(M.map.getZoom(), d.kind === 'region' ? 7 : 10), { animate: false });
  else if (fly && M.alts[id].length) M.map.fitBounds(M.alts[id].map(a => [a.lat, a.lon]), { padding: [60, 60], maxZoom: 9, animate: false });
  render(); detail(d);
}
function detail(d) {
  const side = q1('#map-side'), src = d.sources || {}, sn = id => (src[id] || {}).name || id;
  const cands = d.candidates.filter(c => c.lat != null || c.score > 0);
  side.innerHTML = `<div class="row"><button id="mp-back">← List</button><span class="sp"></span>${d.lat != null ? `<button id="mp-zoom">Zoom</button>` : ''}</div>
    <h3 style="margin:var(--space-1) var(--space-0) var(--space-05)">${E(d.label)} <span class="tier ${d.tier}">${d.tier}</span> ${d.disputed ? '<span class="disp">DISPUTED</span>' : ''}</h3>
    ${window.BERef ? `<div class="row">${BERef.buttons({ id: d.id, label: d.label, type: 'Place' })}</div>` : ''}
    ${d.lat != null ? `<div><b>Best site:</b> ${E(d.modern_name || '')} · ${d.lat.toFixed(4)}, ${d.lon.toFixed(4)}${d.precision_m ? ' · ±' + (d.precision_m >= 1000 ? Math.round(d.precision_m / 1000) + ' km' : d.precision_m + ' m') : ''}</div>
      <div class="dim">${E(d.kind)}${d.feature_type ? ' · ' + E(d.feature_type) : ''} · coordinates: ${E(sn(d.coord_source_id))} (${E(d.coord_method)}) · tier: ${E(d.tier_method)}</div>
      ${d.pleiades_id ? `<div class="dim">Pleiades <a target="_blank" rel="noopener noreferrer" href="https://pleiades.stoa.org/places/${E(d.pleiades_id)}">${E(d.pleiades_id)} ↗</a>${d.pleiades_km != null ? ' · ' + d.pleiades_km + ' km from the best site' : ''}</div>` : ''}
      <div>${linkouts(d.lat, d.lon)}</div>` : `<div class="dim">Not placed on the map: ${E(d.note || 'no coordinates')}</div>`}
    ${d.note && d.lat != null ? `<div class="dim">${E(d.note)}</div>` : ''}
    ${cands.length > 1 || d.lat == null ? `<h4>Proposed sites (${cands.length})</h4>${cands.map(c => `<div class="cand ${c.is_best ? 'best' : ''}" data-lat="${c.lat ?? ''}" data-lon="${c.lon ?? ''}"><b>${E(c.label)}</b> ${c.is_best ? '<span class="dim">(best)</span>' : c.km_from_best != null ? `<span class="dim">${c.km_from_best} km away</span>` : '<span class="dim">(not a location)</span>'} ${c.score ? `<span class="dim">· score ${c.score}</span>` : ''}<div class="att">${E(c.attribution || '')}</div><div class="att">source: ${E(sn(c.source_id))} · ${E(c.method)}</div></div>`).join('')}` : ''}
    ${d.esv_media.length ? `<h4>ESV Study Bible maps (private gallery)</h4>${d.esv_media.map(m => `<div><a class="esvmap" data-t="${E(m.title)}">🗺 ${E(m.title)}</a> <span class="dim">${E(m.kind)}</span></div>`).join('')}<div class="dim">Opens in your private gallery; Crossway's maps are never copied into the map data.</div>` : ''}
    ${d.journeys.length ? `<h4>On journeys</h4>${d.journeys.map(j => `<div><a class="jlink" data-j="${E(j)}">${E((M.meta.journeys.find(x => x.id === j) || {}).label || j)}</a></div>`).join('')}` : ''}
    ${d.people.length ? `<h4>People</h4><div class="chips">${d.people.slice(0, 24).map(x => `<a class="chip ent" data-id="${E(x.id)}" title="${E(x.rel)}">${E(x.label)}</a>`).join('')}</div>` : ''}
    ${d.events.length ? `<h4>Events</h4><div class="chips">${d.events.slice(0, 24).map(x => `<a class="chip ent" data-id="${E(x.id)}">${E(x.label)}</a>`).join('')}</div>` : ''}
    <h4>Verses (${d.verse_count}) <span class="dim">${E(d.verse_translation || 'ESV')}</span></h4>${d.verses.map(v => `<div class="vref"><b data-o="${E(v.osis)}">${E(refLabel(v.osis))}</b> <span class="t">${E(v.text)}</span></div>`).join('')}
    <div class="row" style="margin-top:var(--space-1)"><a class="ent chip" data-id="${E(d.id)}">Ontology card</a></div>`;
  q1('#mp-back').onclick = () => { M.sel = null; render(); list(); };
  const z = q1('#mp-zoom'); if (z) z.onclick = () => M.map.setView([d.lat, d.lon], d.kind === 'region' ? 8 : 12);
  side.onclick = async ev => {
    const c = ev.target.closest('.cand'); if (c && c.dataset.lat) { M.map.setView([+c.dataset.lat, +c.dataset.lon], Math.max(10, M.map.getZoom())); return; }
    const v = ev.target.closest('b[data-o]'); if (v) return toReader(v.dataset.o);
    const e = ev.target.closest('a.ent'); if (e && window.BEMapDrawer) return BEMapDrawer.open({ kind: 'entity', id: e.dataset.id });   // BE-8: ontology card in the in-map drawer
    const e2 = ev.target.closest('a.ent'); if (e2 && window.showEntity) { const o = await J('api/ontology/object?id=' + encodeURIComponent(e2.dataset.id)); window.showEntity(o); return; }
    const m = ev.target.closest('a.esvmap'); if (m && window.BEMapDrawer) return BEMapDrawer.open({ kind: 'study', mediaTitle: m.dataset.t, place: M.sel });   // BE-8
    const m2 = ev.target.closest('a.esvmap'); if (m2 && window.openGallery) return window.openGallery(m2.dataset.t);
    const j = ev.target.closest('a.jlink'); if (j) { M.journeys = new Set([j.dataset.j]); q1('#map-journey').value = j.dataset.j; drawJourneys(true); }
  };
}
function toReader(osis) {   // BE-8: from the map, a verse reference opens in the in-map drawer (never leaves the map)
  if (window.BEMapDrawer) BEMapDrawer.open({ kind: 'verse', ref: osis });
}

/* ---------------- journeys ---------------- */
async function drawJourneys(fitAfter) {
  if (!M.map) return; M.gRoutes.clearLayers(); if (!M.journeys.size) { renderJourneyInfo(); return; }
  if (!M.jload) M.jload = J('api/geo/journeys').then(r => { const o = {}; for (const j of r.journeys) o[j.id] = j; M.jdata = o; });   // one shared load (avoids a race between render() and open())
  await M.jload;
  for (const id of M.journeys) { const j = M.jdata[id]; if (!j) continue; if (M.journeyKeep && !M.journeyKeep(j)) continue;   // BE-29 map filter
    const pts = j.stops.filter(s => s.lat != null);
    L.polyline(pts.map(s => [s.lat, s.lon]), { pane: 'routes', color: '#fff', weight: 6, opacity: 0.7, interactive: false }).addTo(M.gRoutes);
    L.polyline(pts.map(s => [s.lat, s.lon]), { pane: 'routes', color: j.color || '#c00', weight: 3, opacity: 0.95, dashArray: '8 5' }).bindTooltip(E(j.label) + ' · reconstruction · about ' + Math.round(j.km) + ' km in straight lines', { sticky: true }).addTo(M.gRoutes);
    pts.forEach((s, i) => L.marker([s.lat, s.lon], { pane: 'routes', icon: L.divIcon({ className: '', html: `<div class="stopno" style="border-color:${j.color}">${i + 1}</div>`, iconSize: [24, 24], iconAnchor: [-4, 18] }) })
      .bindTooltip(`${i + 1}. ${E(s.label)} · ${E(refLabel(s.ref))}${s.tier !== 'certain' ? ' · ' + s.tier : ''}${s.disputed ? ' · disputed site' : ''}`).on('click', () => showStopFromMap(id, s)).addTo(M.gRoutes)); }   // BE-8
  if (fitAfter) { const pts = [...M.journeys].flatMap(id => (M.jdata[id]?.stops || []).filter(s => s.lat != null).map(s => [s.lat, s.lon])); if (pts.length) { M.map.invalidateSize(); M.map.fitBounds(pts, { padding: [40, 40], animate: false }); } }
  renderJourneyInfo();
}
function renderJourneyInfo() {
  const old = q1('#map-jinfo'); if (old) old.remove(); if (!M.journeys.size || M.sel) return;
  const box = document.createElement('div'); box.id = 'map-jinfo';
  box.innerHTML = [...M.journeys].map(id => { const j = M.jdata[id]; if (!j) return ''; return `<h4><span style="color:${j.color}">━━</span> ${E(j.label)}</h4><div class="lbl interp">Reconstruction: stops come from the cited verses; lines are straight, not real roads (about ${Math.round(j.km)} km). ${E(j.attribution || '')}.</div>
    ${j.stops.map((s, i) => stopRowHtml(j, s, i)).join('')}
    ${j.note ? `<div class="dim">${E(j.note)}</div>` : ''}`; }).join('');
  q1('#map-side').prepend(box);
  box.onclick = onStopListClick;
}
// BE-8: journey / stop lists. Clicking a stop's city flies the map there, highlights it and expands the stop's cited verse (ESV) inline.
// Clicking the stop's verse reference expands the same inline verse. "View more" opens the in-map drawer. Nothing here leaves the map.
function stopRowHtml(j, s, i) {
  const key = j.id + '#' + i;
  return `<div class="vref stoprow" data-key="${E(key)}" data-j="${E(j.id)}" data-i="${i}"><b class="stopname" data-stop="${E(key)}" title="Fly the map here and show the cited verse">${i + 1}. ${E(s.label)}</b> <a class="stopref" data-stop="${E(key)}" title="Show this verse here (ESV)">${E(refLabel(s.ref))}</a><span class="dim">${s.lat == null ? ' · not located' : s.tier !== 'certain' ? ' · ' + s.tier : ''}${s.disputed ? ' · disputed' : ''}${s.auto ? ' · from Num 33 list' : ''}</span><div class="stopexp" hidden></div></div>`;
}
function stopOf(key) { const [jid, i] = key.split('#'); const j = (M.jdata || {})[jid]; return j && j.stops[+i] ? { j, s: j.stops[+i], i: +i } : null; }
async function onStopListClick(ev) {
  const more = ev.target.closest('[data-viewmore]'); if (more) { ev.preventDefault(); if (window.BEMapDrawer) BEMapDrawer.open({ kind: 'place', id: more.dataset.viewmore, tab: more.dataset.tab || 'details' }); return; }
  const rd = ev.target.closest('[data-openreader]'); if (rd) { ev.preventDefault(); openInReaderKeepMap(rd.dataset.openreader); return; }
  const vr = ev.target.closest('a.vlink'); if (vr) { ev.preventDefault(); if (window.BEMapDrawer) BEMapDrawer.open({ kind: 'verse', ref: vr.dataset.vlink }); return; }
  const t = ev.target.closest('b.stopname, a.stopref'); if (!t) return;
  ev.preventDefault(); await toggleStop(t.dataset.stop, t.classList.contains('stopname'));
}
async function toggleStop(key, fly) {
  const st = stopOf(key); if (!st) return;
  const row = document.querySelector(`.stoprow[data-key="${CSS.escape(key)}"]`); if (!row) return;
  const exp = row.querySelector('.stopexp');
  if (!exp.hidden && !fly) { exp.hidden = true; row.classList.remove('open'); return; }   // clicking the reference again collapses
  document.querySelectorAll('.stoprow.open').forEach(r => { if (r !== row) { r.classList.remove('open'); r.querySelector('.stopexp').hidden = true; } });
  row.classList.add('open'); exp.hidden = false;
  if (st.s.place) highlightStop(st.s, fly);
  if (!exp.dataset.loaded) {
    exp.innerHTML = '<span class="dim">Loading…</span>';
    let items = []; try { items = (await J('api/vtext?osis=' + encodeURIComponent(st.s.ref))).items || []; } catch (e) {}
    const trs = [...new Set(items.map(x => x.translation))].join('+') || 'ESV';
    exp.innerHTML = `<div><a class="vlink" data-vlink="${E(st.s.ref)}" title="Read this verse in the drawer beside the map"><b>${E(refLabel(st.s.ref))}</b></a> <span class="dim">(${E(trs)})</span></div>
      <div class="sx-t">${items.length ? items.map(x => E((x.text || '').replace(/^¶\s*/, ''))).join(' ') : '<span class="dim">No verse text found.</span>'}</div>
      <div class="row"><a href="#" data-viewmore="${E(st.s.place || '')}" ${st.s.place ? '' : 'hidden'}>View more</a><a href="#" class="dim" data-openreader="${E(st.s.ref)}">Open in reader</a></div>`;
    exp.dataset.loaded = '1';
  }
  row.scrollIntoView({ block: 'nearest' });
}
function highlightStop(s, fly) {
  if (!M.map || s.lat == null) return;
  M.gSel.clearLayers();
  L.circleMarker([s.lat, s.lon], { pane: 'routes', radius: 14, color: '#ffcc00', weight: 4, fillColor: '#ffcc00', fillOpacity: 0.25, interactive: false }).addTo(M.gSel);
  if (fly) M.map.flyTo([s.lat, s.lon], Math.max(M.map.getZoom(), 7), { duration: 0.8 });
}
function openInReaderKeepMap(osis) {           // explicit "Open in reader": loads the verse in the reader behind the map; the map stays open
  const S = app(); if (!S) return; const [b, c] = osis.split('.'); S.ref = bookName(osis) + ' ' + c; S.sel = osis; if (window.load) window.load();
}
async function showStopFromMap(jid, s) {       // BE-8: numbered stop markers on the map behave like the stop in the list
  const j = (M.jdata || {})[jid]; if (!j) return;
  if (M.sel) { M.sel = null; render(); list(); }
  if (!q1('#map-jinfo')) renderJourneyInfo();
  await toggleStop(jid + '#' + j.stops.indexOf(s), false);
  highlightStop(s, false);
}

/* ---------------- elevation (terrarium RGB: h = R*256 + G + B/256 - 32768), via the app's tile proxy ---------------- */
const etiles = new Map();
function etile(z, x, y) { const k = z + '/' + x + '/' + y; if (etiles.has(k)) return etiles.get(k);
  const pr = new Promise((res, rej) => { const im = new Image(); im.onload = () => { const c = document.createElement('canvas'); c.width = c.height = 256; const g = c.getContext('2d', { willReadFrequently: true }); g.drawImage(im, 0, 0); res(g.getImageData(0, 0, 256, 256).data); }; im.onerror = () => { etiles.delete(k); rej(new Error('elevation tile failed')); }; im.src = 'geo/tile/' + (MC().elevation?.id || 'aws_terrain') + '/' + k; });
  etiles.set(k, pr); if (etiles.size > 80) etiles.delete(etiles.keys().next().value); return pr; }
async function elevationAt(lat, lon, z) { z = z ?? MC().elevation?.sample_zoom ?? 11; const n = 2 ** z, xf = (lon + 180) / 360 * n, lr = lat * Math.PI / 180, yf = (1 - Math.log(Math.tan(lr) + 1 / Math.cos(lr)) / Math.PI) / 2 * n;
  const d = await etile(z, Math.floor(xf), Math.floor(yf)), px = Math.min(255, Math.floor((xf % 1) * 256)), py = Math.min(255, Math.floor((yf % 1) * 256)), i = (py * 256 + px) * 4; return d[i] * 256 + d[i + 1] + d[i + 2] / 256 - 32768; }
const fmtElev = h => h == null ? '?' : h < 0 ? Math.round(-h).toLocaleString() + ' m (' + Math.round(-h * 3.281).toLocaleString() + ' ft) below sea level' : Math.round(h).toLocaleString() + ' m (' + Math.round(h * 3.281).toLocaleString() + ' ft)';
function setTool(t) { M.tool = t; M.toolPts = []; M.toolLine && M.toolLine.remove(); M.toolLine = null; q1('#map-profile').classList.toggle('on', !!t); M.map.doubleClickZoom[t ? 'disable' : 'enable']();
  q1('#map-readout').textContent = t ? 'Click points along a route; double-click to finish; Esc cancels' : 'click the map for elevation'; }
function toolClick(e) { M.toolPts.push([e.latlng.lat, e.latlng.lng]); if (!M.toolLine) M.toolLine = L.polyline(M.toolPts, { color: '#ff0', weight: 3, dashArray: '6 4' }).addTo(M.map); else M.toolLine.setLatLngs(M.toolPts); }
async function finishTool() { const pts = M.toolPts.slice(); setTool(null); if (pts.length < 2) return; profileFor(pts); }
async function profileFor(pts) {
  M.pfLine && M.pfLine.remove(); M.pfLine = L.polyline(pts, { color: '#ff0', weight: 3 }).addTo(M.map); q1('#map-prof').innerHTML = '<div class="dim">Sampling elevation…</div>';
  const N = MC().elevation?.profile_samples || 160, segs = pts.slice(1).map((p, i) => hav(pts[i], p)), total = segs.reduce((a, b) => a + b, 0); let z = MC().elevation?.sample_zoom || 11;
  while (z > 6 && total / (40075 * Math.cos(pts[0][0] * Math.PI / 180) / 2 ** z) > 30) z--;
  const out = []; for (let k = 0; k < N; k++) { let d = total * k / (N - 1), i = 0; while (i < segs.length - 1 && d > segs[i]) { d -= segs[i]; i++; } const f = segs[i] ? Math.min(1, d / segs[i]) : 0;
    out.push({ d: total * k / (N - 1), lat: pts[i][0] + (pts[i + 1][0] - pts[i][0]) * f, lon: pts[i][1] + (pts[i + 1][1] - pts[i][1]) * f }); }
  await Promise.all(out.map(async o => { try { o.h = await elevationAt(o.lat, o.lon, z); } catch { o.h = null; } }));
  const hs = out.map(s => s.h).filter(h => h != null); if (!hs.length) { q1('#map-prof').innerHTML = '<div class="err">Elevation tiles are not available (offline?).</div>'; return; }
  const W = 900, H = 150, pad = 40, lo = Math.min(...hs), hi = Math.max(...hs), rng = (hi - lo) || 1, xs = s => pad + s.d / (total || 1) * (W - pad - 8), ys = h => H - 18 - (h - lo) / rng * (H - 30);
  const path = out.filter(s => s.h != null).map((s, i) => (i ? 'L' : 'M') + xs(s).toFixed(1) + ',' + ys(s.h).toFixed(1)).join('');
  const gain = Math.round(out.reduce((g, s, i) => g + (i && s.h != null && out[i - 1].h != null ? Math.max(0, s.h - out[i - 1].h) : 0), 0));
  q1('#map-prof').innerHTML = `<div class="row" style="display:flex;gap:var(--space-1)"><span id="pf-info" class="dim">Elevation profile · ${fmtKm(total)} · min ${Math.round(lo)} m · max ${Math.round(hi)} m · climb ${gain} m · AWS Terrain Tiles z${z} (approximate)</span><span class="sp" style="flex:1"></span><button id="pf-x">✕</button></div>
   <div class="profile"><svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none"><path class="pf-fill" d="${path}L${W - 8},${H - 18}L${pad},${H - 18}Z"/><path class="pf-line" d="${path}"/><text x="2" y="14">${Math.round(hi)} m</text><text x="2" y="${H - 20}">${Math.round(lo)} m</text><text x="${W - 90}" y="${H - 4}">${total.toFixed(1)} km</text><line class="pf-cur" x1="0" x2="0" y1="0" y2="${H - 18}"/></svg></div>`;
  q1('#pf-x').onclick = () => { q1('#map-prof').innerHTML = ''; M.pfLine && M.pfLine.remove(); M.pfMark && M.pfMark.remove(); M.pfMark = null; };
  const svg = q1('#map-prof svg'), cur = q1('#map-prof .pf-cur');
  svg.addEventListener('pointermove', e => { const r = svg.getBoundingClientRect(), fx = (e.clientX - r.left) / r.width * W, s = out.reduce((a, b) => Math.abs(xs(b) - fx) < Math.abs(xs(a) - fx) ? b : a);
    cur.setAttribute('x1', xs(s)); cur.setAttribute('x2', xs(s)); q1('#pf-info').textContent = s.d.toFixed(1) + ' km · ' + fmtElev(s.h) + ' · ' + s.lat.toFixed(4) + ', ' + s.lon.toFixed(4);
    if (!M.pfMark) M.pfMark = L.circleMarker([s.lat, s.lon], { radius: 6, color: '#000', fillColor: '#ff0', fillOpacity: 1, weight: 2 }).addTo(M.map); else M.pfMark.setLatLng([s.lat, s.lon]); });
}

/* ---------------- export (no ESV text: names, coordinates, tiers, verse references and attributions only) ---------------- */
function exportGeo(kind) {
  const ps = (M.restrict ? M.all.filter(p => M.restrict.has(p.id)) : (M.mode === 'all' ? M.all : M.herePlaces)).filter(p => p.lat != null), js = [...M.journeys].map(id => (M.jdata || {})[id]).filter(Boolean);
  const x = s => String(s ?? '').replace(/[<>&"]/g, c => ({ '<': '&lt;', '>': '&gt;', '&': '&amp;', '"': '&quot;' }[c]));
  const title = 'Bible Explorer map: ' + q1('#map-title').textContent.replace(/^· /, '');
  const credit = 'Coordinates: OpenBible.info Bible Geocoding Data (CC BY 4.0), Theographic Bible Metadata (CC BY-SA 4.0), Pleiades (CC BY 3.0). Journey lines are reconstructions. No Bible text included.';
  const kcol = h => 'ff' + h.slice(5, 7) + h.slice(3, 5) + h.slice(1, 3);
  let out, mime, ext;
  if (kind === 'kml') {
    const st = Object.entries(TC).map(([k, c]) => `<Style id="t-${k}"><IconStyle><color>${kcol(c)}</color><Icon><href>http://maps.google.com/mapfiles/kml/shapes/placemark_circle.png</href></Icon></IconStyle></Style>`).join('') + '<Style id="ghost"><IconStyle><color>88ffffff</color><scale>0.7</scale><Icon><href>http://maps.google.com/mapfiles/kml/shapes/open-diamond.png</href></Icon></IconStyle></Style>';
    const pm = ps.map(p => `<Placemark><name>${x(p.label)}</name><styleUrl>#t-${p.tier}</styleUrl><description>${x((p.modern_name ? 'Best site: ' + p.modern_name + '. ' : '') + 'Confidence: ' + p.tier + (p.disputed ? ' (disputed; alternates in the "Alternate sites" folder)' : '') + '. ' + p.mentions + ' verses. ' + credit)}</description><Point><coordinates>${p.lon},${p.lat}</coordinates></Point></Placemark>`).join('');
    const alts = Object.entries(M.alts || {}).filter(([id]) => ps.some(p => p.id === id)).flatMap(([id, as]) => as.map(a => `<Placemark><name>${x(M.byId[id].label + ' (alt.): ' + a.label)}</name><styleUrl>#ghost</styleUrl><description>${x((a.attribution || '').slice(0, 300))}</description><Point><coordinates>${a.lon},${a.lat}</coordinates></Point></Placemark>`)).join('');
    const jr = js.map(j => `<Placemark><name>${x(j.label + ' (reconstruction)')}</name><Style><LineStyle><color>${kcol(j.color || '#cc0000')}</color><width>3</width></LineStyle></Style><description>${x(j.stops.map(s => s.label + ' (' + refLabel(s.ref) + ')').join(' → '))}</description><LineString><tessellate>1</tessellate><coordinates>${j.stops.filter(s => s.lat != null).map(s => s.lon + ',' + s.lat).join(' ')}</coordinates></LineString></Placemark>`).join('');
    out = `<?xml version="1.0" encoding="UTF-8"?>\n<kml xmlns="http://www.opengis.net/kml/2.2"><Document><name>${x(title)}</name><description>${x(credit)}</description>${st}<Folder><name>Places (${ps.length})</name>${pm}</Folder>${alts ? '<Folder><name>Alternate sites</name>' + alts + '</Folder>' : ''}${jr ? '<Folder><name>Journeys</name>' + jr + '</Folder>' : ''}</Document></kml>\n`; mime = 'application/vnd.google-earth.kml+xml'; ext = 'kml';
  } else {
    out = `<?xml version="1.0" encoding="UTF-8"?>\n<gpx version="1.1" creator="Bible Explorer" xmlns="http://www.topografix.com/GPX/1/1"><metadata><name>${x(title)}</name><desc>${x(credit)}</desc></metadata>` +
      ps.map(p => `<wpt lat="${p.lat}" lon="${p.lon}"><name>${x(p.label)}</name><desc>${x((p.modern_name || '') + ' · ' + p.tier + (p.disputed ? ' · disputed' : ''))}</desc></wpt>`).join('') +
      js.map(j => `<trk><name>${x(j.label + ' (reconstruction)')}</name><trkseg>${j.stops.filter(s => s.lat != null).map(s => `<trkpt lat="${s.lat}" lon="${s.lon}"><name>${x(s.label)}</name></trkpt>`).join('')}</trkseg></trk>`).join('') + '</gpx>\n'; mime = 'application/gpx+xml'; ext = 'gpx';
  }
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([out], { type: mime })); a.download = 'bible-map-' + (app()?.ref || 'places').replace(/\W+/g, '-') + '.' + ext; document.body.appendChild(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
}

function help() {
  if (!window.openHelp) return; window.openHelp(); const qi = q1('#help-q'); if (qi) { qi.value = 'How do I use the map?'; }
}

/* ---------------- open / close / reader sync ---------------- */
async function open(o) {
  o = o || {};
  try { await ensure(); } catch (e) { alert('Map data is not available: ' + e.message); return; }
  build(); q1('#map-panel').hidden = false; M.map.invalidateSize();
  if (o.mode) M.mode = o.mode; else if (o.names) { M.mode = 'names'; M.names = o.names; } else if (o.ref || !M.opened) M.mode = M.mode === 'names' ? 'chapter' : M.mode;
  M.opened = true; modeUi();
  if (o.journey) { M.journeys = new Set(o.journey === 'paul-all' ? ['journey:paul-1', 'journey:paul-2', 'journey:paul-3', 'journey:paul-rome'] : [].concat(o.journey)); q1('#map-journey').value = o.journey.length && !Array.isArray(o.journey) ? o.journey : ''; }
  if (o.base) setBase(o.base);
  await refresh(!o.place && !o.journey);
  if (o.journey) await drawJourneys(true);
  if (o.place) await selectPlace(o.place, true);
  if (!M.timer) M.timer = setInterval(() => { const S = app(); if (!q1('#map-panel').hidden && M.mode === 'chapter' && S && S.ref !== M.lastRef) { M.sel = null; refresh(true); } }, 800);
}
function close() { const p = q1('#map-panel'); if (p) p.hidden = true; if (M.tool) setTool(null); }

/* ---------------- map card in Ask answers ---------------- */
function cardHtml(card) {
  const ps = (card.places || []), js = card.journeys || [], ds = card.distances || [];
  return `<div class="mapcard"><div class="mc-h">🗺 Map <span class="dim">${ps.length ? ps.length + ' place' + (ps.length > 1 ? 's' : '') : ''}${js.length ? ' · ' + js.map(j => E(j.label)).join(', ') : ''}</span><span class="sp" style="flex:1"></span><button type="button" class="mc-open">Open in map</button></div>
    <div class="mc-map"></div><div class="mc-b">${ps.map(p => `<span class="tier ${p.tier}">${p.tier}</span> <b>${E(p.label)}</b>${p.modern_name && p.modern_name !== p.label ? ' (' + E(p.modern_name) + ')' : ''}${p.disputed ? ' <span class="disp">disputed</span>' : ''}`).join(' · ')}
    ${ds.map(d => `<div>📏 ${E(d.a)} → ${E(d.b)}: <b>${d.km} km (${d.mi} mi)</b>, ${E(d.direction)}, straight line (computed by the app${d.alternates.length ? '; other sites: ' + d.alternates.map(a => E(a.site) + ' ' + a.km + ' km').join(', ') : ''})</div>`).join('')}
    ${js.length ? '<div class="dim">Journey lines are reconstructions from the cited verses, not known roads.</div>' : ''}<div class="dim">${E(card.label || '')}</div></div></div>`;
}
async function renderCard(container, card) {
  if (!card || !container || !window.L) return; const wrap = document.createElement('div'); wrap.innerHTML = cardHtml(card); const el = wrap.firstElementChild; container.appendChild(el);
  el.querySelector('.mc-open').onclick = () => open({ names: card.journeys?.length ? null : (card.places || []).map(p => p.id), journey: card.journeys?.length ? (card.journeys.length > 1 ? 'paul-all' : card.journeys[0].id) : null, mode: card.journeys?.length ? 'chapter' : null });
  const mm = L.map(el.querySelector('.mc-map'), { zoomControl: false, attributionControl: true, scrollWheelZoom: false, dragging: true, preferCanvas: true });
  mm.attributionControl.setPrefix('Natural Earth · OpenBible.info · Theographic');
  try { const B = await basemapData(); const rr = L.canvas();
    L.geoJSON(B.land, { renderer: rr, interactive: false, style: { stroke: false, fillColor: '#efe6cf', fillOpacity: 1 } }).addTo(mm);
    L.geoJSON(B.rivers, { renderer: rr, interactive: false, style: { color: '#5d8fbf', weight: 0.8 } }).addTo(mm);
    L.geoJSON(B.lakes, { renderer: rr, interactive: false, style: { color: '#7aa6c8', weight: 0.5, fillColor: '#a8c6dd', fillOpacity: 1 } }).addTo(mm); } catch {}
  const pts = [];
  for (const j of card.journeys || []) { const s = j.stops.filter(x => x.lat != null); L.polyline(s.map(x => [x.lat, x.lon]), { color: j.color || '#c00', weight: 2.5, dashArray: '6 4' }).addTo(mm); s.forEach(x => { pts.push([x.lat, x.lon]); L.circleMarker([x.lat, x.lon], { radius: 3, color: j.color, fillOpacity: 1 }).bindTooltip(E(x.label)).addTo(mm); }); }
  for (const p of card.places || []) if (p.lat != null) { pts.push([p.lat, p.lon]); L.circleMarker([p.lat, p.lon], { radius: 6, color: '#111', weight: 1.5, fillColor: TC[p.tier], fillOpacity: 1 }).bindTooltip(E(p.label), { permanent: (card.places || []).length <= 4, direction: 'right' }).addTo(mm); }
  for (const d of card.distances || []) { const a = (card.places || []).find(p => p.id === d.a_id), b = (card.places || []).find(p => p.id === d.b_id); if (a && b) L.polyline([[a.lat, a.lon], [b.lat, b.lon]], { color: '#333', weight: 1.5, dashArray: '2 3' }).addTo(mm); }
  if (pts.length > 1) mm.fitBounds(pts, { padding: [20, 20], maxZoom: 10 }); else if (pts.length) mm.setView(pts[0], 8); else mm.setView([31.8, 35.3], 6);
}
window.BEMap = { M, refresh, render, list, drawJourneys, open, close, renderCard, cardHtml, refLabel, openInReaderKeepMap, detailCache: id => (M.detail || {})[id] || null, get meta() { return M.meta; }, view: (lat, lon, z) => M.map && M.map.setView([lat, lon], z, { animate: false }), stats: () => M.lblStat };

/* reader integration: Map buttons + #map=1 in the URL (also &mj=<journey> &mp=<place> &mb=<base>) */
function hookUi() {
  const tb = q1('#toolbar'); if (tb && !q1('#map-btn')) { const b = document.createElement('button'); b.id = 'map-btn'; b.type = 'button'; b.title = 'Open the map at the places in the open chapter (M)'; b.textContent = '🗺 Map'; b.onclick = () => open({ ref: app()?.ref, mode: 'chapter' }); const g = q1('#gallery-btn'); g ? g.before(b) : tb.appendChild(b); }
  const rt = q1('#reader .ph'); if (rt && !q1('#reader-map-btn')) { const b = document.createElement('button'); b.id = 'reader-map-btn'; b.type = 'button'; b.title = 'Map of the places in this chapter'; b.textContent = '🗺 Map this chapter'; b.onclick = () => open({ ref: app()?.ref, mode: 'chapter' }); rt.appendChild(b); }
  document.addEventListener('keydown', ev => { if ((ev.key === 'm' || ev.key === 'M') && !ev.ctrlKey && !ev.metaKey && !ev.altKey && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName || '')) { ev.preventDefault(); const p = q1('#map-panel'); if (p && !p.hidden) close(); else open({ mode: 'chapter' }); } });
}
function boot() {
  hookUi();
  const h = new URLSearchParams(location.hash.slice(1));
  if (h.get('map') === '1') { const wait = setInterval(() => { const S = app(); if (S && S.books && S.books.length && S.passage) { clearInterval(wait); open({ mode: h.get('mm') || 'chapter', journey: h.get('mj') || null, place: h.get('mp') || null, base: h.get('mb') || null }); } }, 200); }
}
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot); else boot();
})();
