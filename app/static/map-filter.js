/* BE-29 map filter: when a filter restriction is active (map "Show" chapter/book/era/person/names, a passage range,
   an ESV heading section, a timeline period/book/person/visible years, or an Ask scope set to "only"), the map shows ONLY the
   places that belong to it. A chip on the map says what is shown and offers "show all".
   API for other views (see ontology/runs/be29-progress.md):
     BEMapFilter.current()            -> Promise<{active, source, label, places:[ids], refs:[osis]}>  (the active restriction)
     BEMapFilter.placeSet()           -> Set|null  (ids currently allowed on the map; null = no restriction)
     BEMapFilter.set({label, refs|places|ids, source})  -> apply an external restriction (refs: human refs or osis ids)
     BEMapFilter.clear(source?)       -> remove an external restriction
     BEMapFilter.showAll() / .resume()
     BEMapFilter.refresh()
     event 'bemapfilter' on window, detail = current() result (without promises)
*/
(function () {
  const $ = s => document.querySelector(s);
  const J = async u => { const r = await fetch(u); if (!r.ok) throw new Error(r.status); return r.json(); };
  const F = { ext: [], showAllKey: null, section: null, cur: { active: false, source: null, label: '', places: [], refs: [] }, busy: 0, cache: new Map() };
  const app = () => (typeof S !== 'undefined' ? S : window.S);
  const BM = () => window.BEMap;
  const M = () => BM() && BM().M;

  async function versesFor(refs) {
    const key = 'v:' + refs.join(';'); if (F.cache.has(key)) return F.cache.get(key);
    const ids = [], places = [];
    for (let i = 0; i < refs.length; i += 150) {
      const d = await J('api/map/verses?refs=' + encodeURIComponent(refs.slice(i, i + 150).join(';')));
      ids.push(...(d.ids || [])); places.push(...(d.places || []));
    }
    const out = { ids: [...new Set(ids)], places: [...new Set(places)] }; F.cache.set(key, out); return out;
  }
  async function mapPlaces(qs) {
    const key = 'm:' + qs; if (F.cache.has(key)) return F.cache.get(key);
    const d = await J('api/geo/places?' + qs); const out = (d.places || []).map(p => p.id); F.cache.set(key, out); return out;
  }
  const txt = el => (el && el.selectedOptions && el.selectedOptions[0] ? el.selectedOptions[0].text : '');

  function timelineState() {
    const d = $('#drawer'); if (!d || d.hidden) return null;
    if (($('#drawer-title') || {}).textContent !== 'Timeline' || !$('#tl-view')) return null;
    let st = {}; try { st = JSON.parse(localStorage.getItem('be.timeline') || '{}') || {}; } catch {}
    st = Object.assign({ era: '', book: '', person: '', x0: -2200, x1: 100 }, st);
    const zoomed = st.x0 > -2200 || st.x1 < 100;
    if (!st.era && !st.book && !st.person && !zoomed) return null;
    return st;
  }
  const ERAS = [[-5000, -2100, 'Primeval'], [-2100, -1500, 'Patriarchs'], [-1500, -1050, 'Exodus, conquest, judges'], [-1050, -930, 'United kingdom'], [-930, -586, 'Divided kingdom'], [-586, -400, 'Exile and return'], [-400, -5, 'Between the testaments'], [-5, 35, 'Life of Jesus'], [35, 100, 'Early church']];
  async function timelineItems(st) {
    if (!F.tl) F.tl = await J('api/timeline');
    const person = (st.person || '').toLowerCase();
    return (F.tl.items || []).filter(i => (!st.era || ERAS.some(e => e[2] === st.era && i.year >= e[0] && i.year < e[1]))
      && (!st.book || i.book === st.book) && (!person || (i.people || []).some(p => String(p[1]).toLowerCase().includes(person)))
      && (i.to != null ? i.to : i.year) >= st.x0 && (i.from != null ? i.from : i.year) <= st.x1);
  }
  const yr = y => y < 0 ? (-y) + ' BC' : 'AD ' + y;

  // ESV heading section: verses from the heading up to the verse before the next heading (or chapter end)
  function sectionRefs() {
    const s = F.section; if (!s) return null;
    const rows = [...document.querySelectorAll('#reader-body tr[data-o]')].map(tr => tr.dataset.o);
    if (!rows.length || rows[0].split('.').slice(0, 2).join('.') !== s.osis.split('.').slice(0, 2).join('.')) { F.section = null; return null; }
    const heads = [...document.querySelectorAll('#reader-body tr.ehead')].map(h => h.nextElementSibling && h.nextElementSibling.dataset ? h.nextElementSibling.dataset.o : null).filter(Boolean);
    const i0 = rows.indexOf(s.osis); if (i0 < 0) return null;
    let i1 = rows.length - 1;
    for (const h of heads) { const k = rows.indexOf(h); if (k > i0 && k - 1 < i1) i1 = k - 1; }
    return { refs: rows.slice(i0, i1 + 1), label: s.title + ' (' + label(rows[i0]) + (i1 > i0 ? '–' + rows[i1].split('.').pop() : '') + ')' };
  }
  function refIn(ref, rset) {
    const parts = String(ref).split(/[-–]/); const a = parts[0].split('.'); if (a.length < 2) return true;
    if (parts.length === 1) return a.length >= 3 ? rset.has(parts[0]) : [...rset].some(o => o.startsWith(parts[0] + '.'));
    return rset.has(parts[0]) || rset.has(parts[1]) || [...rset].some(o => o.startsWith(parts[0].split('.').slice(0,2).join('.') + '.') && parts[0].split('.')[0] !== parts[1].split('.')[0]);
  }
  function label(osis) {
    const [b, c, v] = osis.split('.'); const S0 = app(); const bk = S0 && S0.books && S0.books.find(x => x.osis === b);
    return (bk ? bk.name : b) + ' ' + c + ':' + v;
  }

  async function detect() {
    const m = M(); const S0 = app();
    if (F.ext.length) {
      const e = F.ext[F.ext.length - 1];
      let places = e.places, refs = e.ids || [];
      if (!places) { const v = await versesFor(e.refs || []); places = v.places; refs = v.ids; }
      return { active: true, source: e.source || 'external', label: e.label || 'selection', places, refs, key: 'ext:' + (e.source || '') + ':' + e.label };
    }
    const ts = timelineState();
    if (ts) {
      const its = await timelineItems(ts);
      const refs = [...new Set(its.map(i => i.ref).filter(Boolean))];
      const v = refs.length ? await versesFor(refs) : { ids: [], places: [] };
      const parts = []; if (ts.era) parts.push(ts.era); if (ts.book) parts.push('book ' + ts.book); if (ts.person) parts.push('“' + ts.person + '”');
      if (ts.x0 > -2200 || ts.x1 < 100) parts.push(yr(ts.x0) + ' – ' + yr(ts.x1));
      return { active: true, source: 'timeline', label: 'timeline: ' + parts.join(', '), places: v.places, refs: v.ids, events: its.length,
        key: 'tl:' + JSON.stringify([ts.era, ts.book, ts.person, ts.x0, ts.x1]) };
    }
    if (S0 && S0.scope && S0.scope.mode === 'only' && S0.scope.items && S0.scope.items.length) {
      const specs = S0.scope.items.map(i => i.spec);
      const v = await versesFor(specs);
      return { active: true, source: 'scope', label: 'Ask scope: ' + S0.scope.items.map(i => i.label || i.spec).join(', '), places: v.places, refs: v.ids, key: 'scope:' + specs.join(';') };
    }
    const sec = sectionRefs();
    if (sec) { const v = await versesFor(sec.refs); return { active: true, source: 'section', label: sec.label, places: v.places, refs: v.ids, key: 'sec:' + F.section.osis }; }
    if (!m || !BM()) return { active: false, source: null, label: '', places: [], refs: [], key: 'none' };
    if (m.mode === 'all') return { active: false, source: null, label: '', places: [], refs: [], key: 'none' };
    if (m.mode === 'chapter' && S0) {
      const ref = S0.ref || '';
      let refs = []; try { refs = (await versesFor([ref])).ids; } catch {}
      return { active: true, source: 'chapter', label: ref, places: [...m.here], refs, key: 'ch:' + ref };
    }
    if (m.mode === 'book') { const b = $('#map-book'); return { active: true, source: 'book', label: txt(b) || (b && b.value), places: [...m.here], refs: [], key: 'book:' + (b && b.value) }; }
    if (m.mode === 'era') { const e = $('#map-era'); return { active: true, source: 'era', label: txt(e) || (e && e.value), places: [...m.here], refs: [], key: 'era:' + (e && e.value) }; }
    if (m.mode === 'person') { const p = $('#map-person'); const v = p ? p.value : ''; return { active: true, source: 'person', label: (v.split(' · ')[0] || 'person'), places: [...m.here], refs: [], key: 'person:' + v }; }
    if (m.mode === 'names') return { active: true, source: 'names', label: (m.names || []).join(', '), places: [...m.here], refs: [], key: 'names:' + (m.names || []).join(',') };
    return { active: false, source: null, label: '', places: [], refs: [], key: 'none' };
  }

  function chip() {
    let c = $('#map-filter-chip'); const panel = $('#map-panel'); if (!panel) return;
    if (!c) { c = document.createElement('div'); c.id = 'map-filter-chip'; c.setAttribute('role', 'status');
      c.style.cssText = 'position:absolute;z-index:650;left:50%;transform:translateX(-50%);top:var(--space-2);max-width:92%;background:var(--map-filter-bg);color:var(--fg);border:1px solid var(--map-filter-border);border-radius:var(--radius-lg);padding:var(--space-05) var(--space-3);font-size:var(--fs-small);box-shadow:var(--map-overlay-shadow);white-space:normal;text-align:center';
      const host = $('#map-leaflet') || panel; if (getComputedStyle(host).position === 'static') host.style.position = 'relative'; host.appendChild(c);
      c.onclick = e => { const a = e.target.closest('a'); if (!a) return; e.preventDefault(); if (a.dataset.a === 'all') showAll(); else resume(); };
    }
    const cur = F.cur;
    if (!cur.active) { c.hidden = true; return; }
    c.hidden = false;
    const n = cur.shown;
    if (F.showAllKey === cur.key) { c.innerHTML = 'Filter off: showing all places (filter: ' + esc(cur.label) + ') — <a href="#" data-a="resume">apply filter</a>'; return; }
    if (!n && cur.journeyShown) { c.innerHTML = 'No places are named in ' + esc(cur.label) + '; showing the stops of ' + esc((cur.journeyLabels || []).join(', ')) + ' (' + cur.journeyShown + ') — <a href="#" data-a="all">show all</a>'; return; }
    if (!n) { c.innerHTML = 'No places are named in ' + esc(cur.label) + ' — <a href="#" data-a="all">show all</a>'; return; }
    c.innerHTML = 'Showing ' + n + ' place' + (n === 1 ? '' : 's') + ' in ' + esc(cur.label) + ' — <a href="#" data-a="all">show all</a>';
  }
  const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[ch]));

  function emptyNote() {
    let e = $('#map-filter-empty'); const host = $('#map-leaflet'); if (!host) return;
    if (!e) { e = document.createElement('div'); e.id = 'map-filter-empty';
      e.style.cssText = 'position:absolute;z-index:640;left:50%;top:45%;transform:translate(-50%,-50%);background:var(--map-overlay-bg);color:var(--fg);border:1px solid var(--map-overlay-border);border-radius:var(--radius-md);padding:var(--space-2) var(--space-4);font-size:var(--fs);pointer-events:none'; host.appendChild(e); }
    const cur = F.cur; e.hidden = !(cur.active && F.showAllKey !== cur.key && !cur.shown && !cur.journeyShown);
    e.textContent = cur.source === 'timeline' ? 'No located places for the events in this time period.' : 'No located places match this filter.';
  }

  let seq = 0;
  async function apply(fitAfter) {
    const m = M(); if (!m || !m.map) { const c = await detect().catch(() => null); if (c) { F.cur = c; } return F.cur; }
    const my = ++seq;
    let cur; try { cur = await detect(); } catch (e) { cur = { active: false, source: null, label: '', places: [], refs: [], key: 'none' }; }
    if (my !== seq) return F.cur;
    F.cur = cur;
    const on = cur.active && F.showAllKey !== cur.key;
    const prev = m.restrict;
    if (on && m.journeys && m.journeys.size) {   // a journey the user picked is shown even when the filter names no places (journey playback)
      if (!m.jdata && m.jload) { try { await m.jload; } catch (e) {} }
      if (my !== seq) return F.cur;
      const jp = new Set(); for (const id of m.journeys) { const j = (m.jdata || {})[id]; if (j) for (const st of j.stops || []) if (st.place && st.lat != null) jp.add(st.place); }
      cur.journeyPlaces = [...jp]; cur.journeyLabels = [...m.journeys].map(id => ((m.jdata || {})[id] || {}).label || id);
    }
    if (on) {
      const set = new Set(cur.places); for (const id of cur.journeyPlaces || []) set.add(id);
      cur.shown = m.all.filter(p => set.has(p.id) && p.lat != null).length;
      const jp = new Set(cur.journeyPlaces || []); cur.journeyShown = m.all.filter(p => jp.has(p.id) && p.lat != null).length;
      const fp = new Set(cur.places); cur.filterShown = m.all.filter(p => fp.has(p.id) && p.lat != null).length;
      if (jp.size) cur.shown = cur.filterShown;
      m.restrict = set; m.hideOthers = true;
      const rset = new Set(cur.refs || []);
      m.journeyKeep = j => m.journeys.has(j.id) || (j.stops || []).some(s => set.has(s.place) && (!rset.size || !s.ref || refIn(s.ref, rset)));   // journeys the user picked are always drawn   // stop place shown AND its verse inside the filter
    } else { cur.shown = null; m.restrict = null; m.hideOthers = false; m.journeyKeep = null; }
    const changed = (prev ? [...prev].sort().join() : '') !== (m.restrict ? [...m.restrict].sort().join() : '') || !!prev !== !!m.restrict;
    const ext = on && ['timeline', 'scope', 'section', 'external'].includes(cur.source);
    m.restrictList = ext ? m.all.filter(p => m.restrict.has(p.id)) : null; m.restrictTitle = ext ? 'places in ' + cur.label : null;
    BM().render(); BM().list && BM().list();
    if (m.journeys && m.journeys.size && BM().drawJourneys) BM().drawJourneys(false);
    chip(); emptyNote();
    if (on && changed && cur.shown) fitTo(m);
    window.dispatchEvent(new CustomEvent('bemapfilter', { detail: Object.assign({}, cur, { places: cur.places.slice(), applied: on }) }));
    return cur;
  }
  function fitTo(m) {
    try { const pts = m.all.filter(p => m.restrict.has(p.id) && p.lat != null).map(p => [p.lat, p.lon]);
      if (pts.length === 1) m.map.setView(pts[0], Math.max(m.map.getZoom(), 7), { animate: false });
      else if (pts.length > 1) { m.map.invalidateSize(); m.map.fitBounds(pts, { padding: [40, 40], maxZoom: 9, animate: false }); } } catch {}
  }
  function showAll() { F.showAllKey = F.cur.key; apply(); }
  function resume() { F.showAllKey = null; apply(); }

  // heading click -> section filter; click again -> clear
  document.addEventListener('click', e => {
    const h = e.target.closest && e.target.closest('#reader-body tr.ehead'); if (!h) return;
    const nx = h.nextElementSibling; if (!nx || !nx.dataset || !nx.dataset.o) return;
    if (F.section && F.section.osis === nx.dataset.o) F.section = null; else F.section = { osis: nx.dataset.o, title: h.textContent.trim() };
    document.querySelectorAll('#reader-body tr.ehead').forEach(x => { x.style.outline = ''; });
    if (F.section) h.style.outline = '2px solid var(--map-filter-border)';
    apply();
  }, true);

  // poll for changes (cheap signature), so timeline/scope/reader changes reach the map without editing those files
  let lastSig = '';
  function sig() {
    const m = M(); const S0 = app() || {}; const d = $('#drawer');
    let tl = ''; try { tl = localStorage.getItem('be.timeline') || ''; } catch {}
    const sc = S0.scope ? S0.scope.mode + ':' + (S0.scope.items || []).map(i => i.spec).join(';') : '';
    return [m ? [m.mode, m.lastRef, [...m.here].join(','), m.map ? 1 : 0, $('#map-panel') && !$('#map-panel').hidden ? 1 : 0].join('|') : '', S0.ref, d ? (d.hidden ? 'h' : 'o') + (($('#drawer-title') || {}).textContent || '') : '', tl,
      $('#tl-era') ? [$('#tl-era').value, ($('#tl-book') || {}).value, ($('#tl-person') || {}).value].join('|') : '', sc, F.section ? F.section.osis : '', F.ext.length, m ? [...m.journeys].join(',') : '', window.BEJourney ? JSON.stringify(BEJourney.state()) : ''].join('#');
  }
  setInterval(() => { const m = M(); if (!m || !m.map) return; const s = sig(); if (s !== lastSig) { lastSig = s; apply(); } }, 500);

  window.BEMapFilter = {
    current: async () => { const c = await detect(); return Object.assign({}, c, { applied: c.active && F.showAllKey !== c.key, places: c.places.slice() }); },
    state: () => Object.assign({}, F.cur, { applied: F.cur.active && F.showAllKey !== F.cur.key }),
    placeSet: () => { const m = M(); return m && m.restrict ? new Set(m.restrict) : null; },
    allows: id => { const m = M(); return !(m && m.restrict) || m.restrict.has(id); },
    set: o => { F.ext.push(Object.assign({}, o)); F.showAllKey = null; return apply(); },
    clear: source => { F.ext = source ? F.ext.filter(e => (e.source || 'external') !== source) : []; return apply(); },
    clearSection: () => { F.section = null; return apply(); },
    showAll, resume, refresh: () => apply(),
  };
})();
