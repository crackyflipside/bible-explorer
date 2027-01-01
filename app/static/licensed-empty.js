// GitHub copy: licensed private layer (Study notes, Maps & media, Articles).
// BE-50: when no licensed data is loaded, these tabs are hidden everywhere (they looked broken when empty).
// If one is opened anyway (saved view, link), it shows a short notice instead of an empty panel.
(function () {
  const MSG = 'No licensed data loaded. See docs/adding-licensed-translations.md';
  function meta() { try { return (window.BEApp && window.BEApp.state && window.BEApp.state.meta) || window.S && window.S.meta || null; } catch (e) { return null; } }
  function loaded() { const m = meta(); return !!(m && m.esv_local); }
  function notice(id) {
    const body = document.querySelector(id);
    if (!body) return;
    if (!body.querySelector('.licensed-empty')) {
      const p = document.createElement('p');
      p.className = 'dim licensed-empty';
      p.textContent = MSG;
      body.prepend(p);
    }
  }
  function clearNotice(id) { const n = document.querySelector(id + ' .licensed-empty'); if (n) n.remove(); }
  // BE-50: write only when a value differs. Rewriting hidden/title with the same value still queues a mutation record,
  // which re-ran this observer forever and froze the page.
  function setHidden(el, v) { if (el && el.hidden !== v) el.hidden = v; }
  function apply() {
    const tabs = document.querySelectorAll('#side-tabs button[data-tab="notes-panel"],#side-tabs button[data-tab="media-panel"],#side-tabs button[data-tab="art-panel"]');
    if (!tabs.length) return;
    if (!meta()) return;
    if (!loaded()) {
      tabs.forEach(b => { setHidden(b, true); if (!b.classList.contains('licensed-empty-tab')) b.classList.add('licensed-empty-tab'); if (b.title !== MSG) b.title = MSG; });
      document.querySelectorAll('#gallery-btn2').forEach(b => setHidden(b, true));
      // a saved view can reopen a hidden licensed tab: fall back to Cross references
      const openLicensed = ['notes-panel', 'media-panel', 'art-panel'].map(id => document.getElementById(id)).find(p => p && !p.hidden);
      if (openLicensed) { const x = document.querySelector('#side-tabs button[data-tab="xref-panel"]'); if (x) x.click(); }
      notice('#notes-body'); notice('#media-body'); notice('#art-body');
    } else {
      tabs.forEach(b => { setHidden(b, false); if (b.classList.contains('licensed-empty-tab')) b.classList.remove('licensed-empty-tab'); });
      document.querySelectorAll('#gallery-btn2').forEach(b => setHidden(b, false));
      clearNotice('#notes-body'); clearNotice('#media-body'); clearNotice('#art-body');
    }
  }
  const mo = new MutationObserver(() => apply());
  window.addEventListener('DOMContentLoaded', () => {
    mo.observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['hidden'] });
    apply();
  });
  setInterval(apply, 1500);
})();
