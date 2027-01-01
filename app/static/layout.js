// BE-27: toolbar tidy-up. Groups the reader header's many buttons into three labelled menus (Verse, Tools, View), makes the right-hand drawer
// push the page instead of covering it, and drops the right column when little room is left. Only moves existing elements, so every handler keeps working.
(function () {
  const $ = s => document.querySelector(s);
  function menu(id, label, tip) {
    const w = document.createElement('span'); w.className = 'bemenu'; w.id = id;
    w.innerHTML = '<button type="button" class="bemenu-btn" aria-haspopup="true" aria-expanded="false" title="' + tip + '">' + label + ' ▾</button><div class="bemenu-pop" hidden></div>';
    return w;
  }
  function closeAll() { document.querySelectorAll('.bemenu-pop').forEach(p => { p.hidden = true; const b = p.parentNode.querySelector('.bemenu-btn'); if (b) b.setAttribute('aria-expanded', 'false'); }); }
  function open(w) {
    const p = w.querySelector('.bemenu-pop'), b = w.querySelector('.bemenu-btn'); const was = !p.hidden; closeAll(); if (was) return;
    p.hidden = false; b.setAttribute('aria-expanded', 'true'); const r = b.getBoundingClientRect();
    p.style.top = (r.bottom + 2) + 'px'; p.style.left = Math.max(4, Math.min(r.left, window.innerWidth - p.offsetWidth - 8)) + 'px';
  }
  function add(pop, head, els) {
    const todo = els.filter(e => e && !pop.contains(e)); if (!todo.length) return;
    let sec = [...pop.children].find(c => c.dataset.h === head);
    if (!sec) { sec = document.createElement('div'); sec.className = 'bemenu-sec'; sec.dataset.h = head; if (head) sec.innerHTML = '<div class="mlab">' + head + '</div>'; pop.appendChild(sec); }
    todo.forEach(e => sec.appendChild(e));
  }
  function organize() {
    const ph = $('#reader > .ph'); if (!ph || !$('#hist-sel')) return;
    if (!$('#menu-tools')) {
      const anchor = $('#reader-title');
      const mv = menu('menu-verse', 'Verse', 'Note, highlight, bookmark and tag the selected verse'), mt = menu('menu-tools', 'Tools', 'Passage guide, speakers, topics, search, timeline, family, gallery'), mw = menu('menu-view', 'View', 'Text size, layouts, recent passages and the chapter map');
      anchor.parentNode.insertBefore(mv, $('#reader-note')); anchor.parentNode.insertBefore(mt, $('#reader-note')); anchor.parentNode.insertBefore(mw, $('#reader-note'));
      [mv, mt, mw].forEach(w => { w.querySelector('.bemenu-btn').onclick = ev => { ev.stopPropagation(); open(w); }; w.querySelector('.bemenu-pop').addEventListener('click', ev => { if (ev.target.closest('button') && !ev.target.closest('select')) setTimeout(closeAll, 60); }); w.querySelector('.bemenu-pop').addEventListener('change', ev => { if (ev.target.tagName === 'SELECT') setTimeout(closeAll, 60); }); });
      document.addEventListener('click', ev => { if (!ev.target.closest('.bemenu')) closeAll(); }); document.addEventListener('keydown', ev => { if (ev.key === 'Escape') closeAll(); });
      window.addEventListener('resize', closeAll);
    }
    const g = id => document.getElementById(id);
    add($('#menu-verse .bemenu-pop'), '', [g('study-bar')]);
    add($('#menu-tools .bemenu-pop'), 'Passage', [g('guide-btn'), g('spk-btn')]);
    add($('#menu-tools .bemenu-pop'), 'Search and browse', [g('sa-btn'), g('topics-btn'), g('gallery-btn')]);
    add($('#menu-tools .bemenu-pop'), 'People and time', [g('tl-btn'), g('fg-btn')]);
    add($('#menu-view .bemenu-pop'), 'Text size and layouts', [document.querySelector('.lay-bar')]);
    add($('#menu-view .bemenu-pop'), 'Recent and saved passages', [g('hist-sel')]);
    add($('#menu-view .bemenu-pop'), 'Map', [g('reader-map-btn')]);
    const sb = $('#study-bar'); if (sb) sb.classList.add('in-menu');
  }
  // ---- drawer pushes the page
  function drawerSync() {
    const d = $('#drawer'), rp = $('#ref-panel'); let on = !!(d && !d.hidden), ron = !!(rp && !rp.hidden);
    // BE-28: drawer and Reference panel may both be open; panels.js lays open panels side by side instead of closing one.
    drawerSync.pOn = on; drawerSync.pRon = ron;
    const rw = ron ? Math.round(rp.getBoundingClientRect().width) : 0; const dw = on ? Math.round(d.getBoundingClientRect().width) : 0;
    document.body.classList.toggle('drawer-open', on); document.body.classList.toggle('ref-open', ron);
    document.documentElement.style.setProperty('--ref-w', rw + 'px');
    document.documentElement.style.setProperty('--drawer-w', dw + 'px'); document.documentElement.style.setProperty('--push-w', Math.min(dw + rw, Math.max(0, window.innerWidth - 520)) + 'px');
    document.body.classList.toggle('pushed', on || ron); document.body.classList.toggle('no-side', (on || ron) && window.innerWidth - dw - rw < 980);
  }
  function start() {
    // BE-41: keep fixed drawers and map panels between the title bar and status bar as text and controls grow.
    const title = $('#titlebar'), status = $('#status');
    const syncChrome = () => {
      const root = document.documentElement.style;
      if (title) root.setProperty('--chrome-title-height', Math.ceil(title.getBoundingClientRect().bottom) + 'px');
      if (status) root.setProperty('--chrome-status-height', Math.ceil(status.getBoundingClientRect().height) + 'px');
    };
    syncChrome();
    if (window.ResizeObserver) {
      const chromeObserver = new ResizeObserver(syncChrome);
      if (title) chromeObserver.observe(title);
      if (status) chromeObserver.observe(status);
    }
    window.addEventListener('resize', syncChrome);
    // Re-sync on the next frame too: when one panel closes, the other re-lays out after the attribute change, so its width read at that moment is stale (left a gap after closing Settings).
    const resync = () => { drawerSync(); requestAnimationFrame(drawerSync); };
    ['#drawer', '#ref-panel'].forEach(q => { const e = $(q); if (e) { new MutationObserver(resync).observe(e, { attributes: true, attributeFilter: ['hidden', 'class', 'style'] }); if (window.ResizeObserver) new ResizeObserver(() => drawerSync()).observe(e); } });
    window.addEventListener('resize', drawerSync); drawerSync();
    const watchRef = () => { const e = $('#ref-panel'); if (e && !e.dataset.watched) { e.dataset.watched = '1'; new MutationObserver(drawerSync).observe(e, { attributes: true, attributeFilter: ['hidden', 'class'] }); drawerSync(); } };
    new MutationObserver(watchRef).observe(document.body, { childList: true }); watchRef();
    const ph = $('#reader > .ph'); if (ph) new MutationObserver(() => { if (!organize.busy) { organize.busy = true; try { organize(); } finally { organize.busy = false; } } }).observe(ph, { childList: true, subtree: true });
    organize();
  }
  const _load = load;
  load = async function () { await _load(); organize(); };
  if (document.readyState === 'complete') start(); else window.addEventListener('load', start);
  window.BELayout = { organize, drawerSync, closeAll };
})();
