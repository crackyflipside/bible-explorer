/* BE-8: in-map drawer. Opens beside the map side panel (inside the Map tab) and hosts the reference reader (static/ref.js),
   so "View more", verse references, Wikipedia / Reference buttons, ontology cards and ESV Study Bible maps never leave the Map tab.
   One "← Back" in the drawer header returns to the stop list / place card in the map side panel. */
(function () {
const q1 = s => document.querySelector(s);
const E = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const J = async u => { const r = await fetch(u); const d = await r.json().catch(() => ({ error: 'bad response' })); if (!r.ok && !d.error) d.error = 'HTTP ' + r.status; return d; };
const D = { open: false };

function mapOpen() { const m = q1('#map-panel'); return !!(m && !m.hidden); }
function el() { return q1('#map-drawer'); }
function showDrawer() {
  const d = el(); if (!d) return;
  d.hidden = false; D.open = true;
  q1('#md-tabs').hidden = true; q1('#md-body').hidden = true;
  window.BERef.hostIn(d, { onOpen: o => openInDrawer(o), onClose: () => closeDrawer(), onBack: () => closeDrawer() });
}
function closeDrawer() {
  const d = el(); if (!d) return;
  d.hidden = true; D.open = false;
  if (window.BERef) { window.BERef.hostIn(null); window.BERef.close(); }
}
async function refCard(id, name, type) {
  const q = new URLSearchParams(); if (id) q.set('id', id); if (name) q.set('name', name); if (type) q.set('type', type);
  const c = await J('api/ref/entity?' + q); return c.error ? null : c;
}
async function placeDetails(id) {
  let d = (window.BEMap && BEMap.detailCache && BEMap.detailCache(id)) || null;
  if (!d) d = await J('api/geo/place?id=' + encodeURIComponent(id));
  if (!d || d.error) return null;
  return d;
}
function detailsHtml(d) {          // the place card content, for the drawer's Details tab (map stays visible)
  const M = window.BEMap, src = d.sources || {}, sn = id => (src[id] || {}).name || id;
  const cands = (d.candidates || []).filter(c => c.lat != null || c.score > 0);
  const jl = j => ((M && M.meta && M.meta.journeys || []).find(x => x.id === j) || {}).label || j;
  return `<h3 style="margin:4px 0 2px">${E(d.label)} <span class="tier ${d.tier}">${E(d.tier)}</span> ${d.disputed ? '<span class="disp">DISPUTED</span>' : ''}</h3>
    ${d.lat != null ? `<div><b>Best site:</b> ${E(d.modern_name || '')} · ${d.lat.toFixed(4)}, ${d.lon.toFixed(4)}</div>
      <div class="dim">${E(d.kind)}${d.feature_type ? ' · ' + E(d.feature_type) : ''} · coordinates: ${E(sn(d.coord_source_id))}</div>` : `<div class="dim">Not placed on the map: ${E(d.note || 'no coordinates')}</div>`}
    ${d.note && d.lat != null ? `<div class="dim">${E(d.note)}</div>` : ''}
    ${cands.length > 1 ? `<h4>Proposed sites (${cands.length})</h4>${cands.map(c => `<div class="cand ${c.is_best ? 'best' : ''}"><b>${E(c.label)}</b> ${c.is_best ? '<span class="dim">(best)</span>' : c.km_from_best != null ? `<span class="dim">${c.km_from_best} km away</span>` : ''}</div>`).join('')}` : ''}
    ${(d.journeys || []).length ? `<h4>On journeys</h4>${d.journeys.map(j => `<div>${E(jl(j))}</div>`).join('')}` : ''}
    ${(d.people || []).length ? `<h4>People</h4><div class="chips">${d.people.slice(0, 24).map(x => `<a class="chip ent" data-oid="${E(x.id)}" title="${E(x.rel || '')}">${E(x.label)}</a>`).join('')}</div>` : ''}
    ${(d.events || []).length ? `<h4>Events</h4><div class="chips">${d.events.slice(0, 24).map(x => `<a class="chip ent" data-oid="${E(x.id)}">${E(x.label)}</a>`).join('')}</div>` : ''}
    <h4>Verses (${d.verse_count}) <span class="dim">${E(d.verse_translation || 'ESV')}</span></h4>${(d.verses || []).map(v => `<div class="vref"><b><a href="#" class="vlink" data-vlink="${E(v.osis)}">${E(window.BEMap && BEMap.refLabel ? BEMap.refLabel(v.osis) : v.osis)}</a></b> <span class="t">${E(v.text)}</span></div>`).join('')}`;
}
async function openInDrawer(o) {
  // o: {kind:'place'|'entity'|'verse'|'study'|'wiki', id, name, type, tab, ref, label}
  showDrawer();
  if (o.kind === 'verse') {
    const card = o.id ? await refCard(o.id) : (o.place ? await refCard(o.place) : null);
    BERef.setDetails(null);
    if (card && o.place) { const pd = await placeDetails(o.place); if (pd) { BERef.setDetails({ id: card.id, html: detailsHtml(pd) }); const firstRef = (pd.verses && pd.verses[0] && pd.verses[0].osis) || (pd.refs && pd.refs[0]) || ''; if (window.BEBridges) setTimeout(() => BEBridges.decorateMapDrawer(el(), firstRef, pd.label || o.name || ''), 120); } }
    return BERef.openVerse(o.ref, o.label, card);
  }
  if (o.kind === 'study' && o.mediaTitle != null) {   // ESV Study Bible map/image from the place card
    return openStudyMedia(o);
  }
  const card = await refCard(o.id, o.name, o.type);
  BERef.setDetails(null);
  let tab = o.tab || '', pd = null;
  const pid = (card && card.id) || o.id || '';
  if (card && pid.startsWith('place:')) {
    pd = await placeDetails(pid);
    if (pd) BERef.setDetails({ id: card.id, html: detailsHtml(pd) });   // Details tab available; the "Reference" button still opens the best dictionary
  }
  if (o.tab === 'wikipedia') tab = 'wikipedia';
  const res = await BERef.open({ id: card ? card.id : (o.id || ''), name: o.name || '', type: o.type || '', tab });
  if (window.BEBridges) { const firstRef = (typeof pd !== 'undefined' && pd && pd.verses && pd.verses[0] && pd.verses[0].osis) ? pd.verses[0].osis : ''; BEBridges.decorateMapDrawer(el(), firstRef, (typeof pd !== 'undefined' && pd && pd.label) || o.name || ''); }
  return res;
}
async function openStudyMedia(o) {
  const card = o.place ? await refCard(o.place) : null;
  BERef.setDetails(null);
  if (card && o.place && o.place.startsWith('place:')) { const pd = await placeDetails(o.place); if (pd) BERef.setDetails({ id: card.id, html: detailsHtml(pd) }); }
  await BERef.open({ id: card ? card.id : '', tab: 'studybible' });
  const rp = q1('#ref-body'); if (!rp) return;
  const m = [...rp.querySelectorAll('.mcard[data-media]')].find(x => (x.title || '') === o.mediaTitle);
  if (m) m.click();
}
function wire() {
  const d = el(); if (!d || d.dataset.wired) return; d.dataset.wired = '1';
  d.addEventListener('click', ev => {            // links inside the drawer stay in the drawer
    const r = ev.target.closest('[data-openreader]'); if (r) { ev.preventDefault(); if (window.BEMap && BEMap.openInReaderKeepMap) BEMap.openInReaderKeepMap(r.dataset.openreader); return; }
    const v = ev.target.closest('a.vlink'); if (v) { ev.preventDefault(); const card = BERef.currentCard(); BERef.openVerse(v.dataset.vlink, null, card); return; }
  });
}
window.BEMapDrawer = { open: o => { wire(); return openInDrawer(o); }, close: closeDrawer, isOpen: () => D.open, mapOpen };
})();
