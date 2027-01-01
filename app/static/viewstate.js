/* BE-22: remember the last view and restore it on the next launch.
   Saved: book/chapter/verse, translations and divine names, side tab, panel sizes, reader and Ask scroll positions, search text and search results,
   open Ask conversation. The chosen AI model and theme are already remembered in localStorage.
   Storage: localStorage in the browser profile (on the drive) plus a small copy on the server (data-private/view-state.json, on the drive).
   A URL hash with ref= wins over the saved view. Bad or stale state is ignored quietly. */
(function () {
  'use strict';
  const KEY = 'bible_view_state', SIZE_KEYS = ['bible_ask_h', 'bible_books_w', 'bible_side_w', 'bible_words_h', 'bible_font'];
  const TABS = ['xref-panel', 'notes-panel', 'media-panel', 'ents-panel', 'art-panel'];
  let timer = null, ready = false, last = '', savedOnce = false;
  const lsGet = k => { try { return localStorage.getItem(k); } catch (e) { return null; } };
  const lsSet = (k, v) => { try { localStorage.setItem(k, v); } catch (e) {} };

  function collect() {
    const st = { v: 1, at: Date.now(), ref: S.ref, sel: S.sel || null, tr: S.tr, names: !!S.names, tab: S.tab || 'xref-panel',
      readerScroll: ($('#reader-body') || {}).scrollTop || 0, askScroll: ($('#ask-out') || {}).scrollTop || 0,
      search: ($('#search-input') || {}).value || '', searchShown: !!(S.viewSearch), conv: S.conv || null, sizes: {},
      askMode: ($('#ask-mode') || {}).value || '', askDeep: !!($('#ask-deep') || {}).checked, artQ: ($('#art-q') || {}).value || '', alt: S.alt || 'orig', models: { ask: lsGet('bible_model_ask'), help: lsGet('bible_model_help'), entity: lsGet('bible_model_entity') } };
    for (const k of SIZE_KEYS) { const v = lsGet(k); if (v !== null) st.sizes[k] = v; }
    return st;
  }
  function save(sync) {
    if (!ready) return;
    if (savedOnce && lsGet(KEY) === null) return;   // saved state was cleared from outside (profile reset): keep the server copy
    let st; try { st = collect(); } catch (e) { return; }
    const js = JSON.stringify(st);
    if (js === last && !sync) return;
    last = js; lsSet(KEY, js); savedOnce = true;
    try {
      fetch('api/view-state', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: js, credentials: 'same-origin', keepalive: true }).catch(() => {});
    } catch (e) {}
  }
  function schedule() { if (!ready) return; clearTimeout(timer); timer = setTimeout(() => save(false), 800); }

  function norm(r) { return String(r || '').trim().toLowerCase().replace(/\s+/g, ' '); }
  function valid(st) {
    if (!st || typeof st !== 'object' || st.v !== 1) return null;
    if (typeof st.ref !== 'string' || !st.ref.trim() || st.ref.length > 60) return null;
    return st;
  }
  async function readSaved() {
    let a = null, b = null;
    try { a = valid(JSON.parse(lsGet(KEY) || 'null')); } catch (e) {}
    try { const r = await fetch('api/view-state', { credentials: 'same-origin' }); if (r.ok) b = valid(await r.json()); } catch (e) {}
    if (a && b) return (b.at || 0) > (a.at || 0) ? b : a;
    return a || b;
  }

  // called at the start of init(): returns the saved state (or null) and applies sizes + location before the first load
  async function beforeInit() {
    const h = new URLSearchParams(location.hash.slice(1));
    // The app writes its own ref into the URL hash as you move around, so a hash alone is not an explicit link.
    // A hash counts as a link only if it names a different passage than the saved view; then the link wins.
    const saved0 = h.get('ref') ? await readSaved() : null;
    if (h.get('ref') && !(saved0 && norm(saved0.ref) === norm(h.get('ref')))) return null;
    const st = await readSaved();
    if (!st) return null;
    S.ref = st.ref; S.sel = typeof st.sel === 'string' ? st.sel : null;
    if (Array.isArray(st.tr) && st.tr.length && !h.get('tr')) { lsSet('bible_tr', st.tr.filter(t => typeof t === 'string').join(',')); }
    if (typeof st.names === 'boolean' && !h.has('names')) lsSet('bible_names', st.names ? '1' : '0');
    if (TABS.includes(st.tab) && !h.get('tab')) S.tab = st.tab;
    if (st.models && typeof st.models === 'object') for (const sf of ['ask', 'help', 'entity']) { const v = st.models[sf]; if (typeof v === 'string' && v && v.length < 120 && !lsGet('bible_model_' + sf)) lsSet('bible_model_' + sf, v); }
    if (['orig', 'alt', 'lat'].includes(st.alt)) { lsSet('bible_alt_lang', st.alt); S.alt = st.alt; }   // BE-13p2: Alternate language choice
    if (st.sizes && typeof st.sizes === 'object') for (const k of SIZE_KEYS) { const v = st.sizes[k]; if (typeof v === 'string' && /^\d+(\.\d+)?$/.test(v)) lsSet(k, v); }
    try { window.dispatchEvent(new Event('resize')); } catch (e) {}   // re-apply panel sizes restored from the saved view
    return st;
  }

  // called at the end of init(), after the first load()
  async function afterInit(st) {
    try {
      if (st) {
        // the passage must exist; otherwise keep the default quietly
        if (!S.passage || S.passage.error || $('#reader-body .err')) { S.ref = 'John 3'; S.sel = null; S.passage = null; await load(); }
        if (st.searchShown && typeof st.search === 'string' && st.search.trim()) {
          $('#search-input').value = st.search;
          try { await search(st.search); S.viewSearch = true; } catch (e) {}
        } else if (typeof st.search === 'string') $('#search-input').value = st.search;
        try {
          const am = $('#ask-mode'); if (am && typeof st.askMode === 'string' && [...am.options].some(o => o.value === st.askMode)) am.value = st.askMode;
          const ad = $('#ask-deep'); if (ad && typeof st.askDeep === 'boolean') ad.checked = st.askDeep;
          const aq = $('#art-q'); if (aq && typeof st.artQ === 'string' && st.artQ) { aq.value = st.artQ; if (st.tab === 'art-panel' && aq.form) { try { aq.form.requestSubmit(); } catch (e) {} } }
        } catch (e) {}
        if (st.conv && typeof st.conv === 'string') {
          try { const c = await api('conversation?id=' + encodeURIComponent(st.conv)); if (c && !c.error) await openConv(st.conv); } catch (e) { /* missing conversation: leave the chat empty */ }
        }
        await new Promise(r => setTimeout(r, 150));
        if (Number.isFinite(st.readerScroll)) $('#reader-body').scrollTop = st.readerScroll;
        if (Number.isFinite(st.askScroll)) $('#ask-out').scrollTop = st.askScroll;
      }
    } catch (e) { /* fall back quietly */ }
    ready = true;
    const rb = $('#reader-body'); if (rb) rb.addEventListener('scroll', schedule, { passive: true });
    const ao = $('#ask-out'); if (ao) ao.addEventListener('scroll', schedule, { passive: true });
    document.addEventListener('input', schedule, true); document.addEventListener('change', schedule, true); document.addEventListener('click', () => setTimeout(schedule, 50), true);
    window.addEventListener('pagehide', () => save(true));
    document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden') save(true); });
    setInterval(() => save(false), 5000);
    save(false);
  }
  // search(): remember that the reader shows search results
  window.BEView = { beforeInit, afterInit, schedule, save };
})();
