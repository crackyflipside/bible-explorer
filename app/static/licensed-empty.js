// GitHub copy: clean empty states for the licensed private layer (Study notes, Maps & media, Articles).
// When no licensed data is loaded, the tabs stay visible and show a short notice instead of being hidden.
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
  function apply() {
    const tabs = document.querySelectorAll('#side-tabs button[data-tab="notes-panel"],#side-tabs button[data-tab="media-panel"],#side-tabs button[data-tab="art-panel"]');
    if (!tabs.length) return;
    if (!meta()) return;
    if (!loaded()) {
      tabs.forEach(b => { b.hidden = false; b.classList.add('licensed-empty-tab'); b.title = MSG; });
      notice('#notes-body'); notice('#media-body'); notice('#art-body');
    } else {
      tabs.forEach(b => b.classList.remove('licensed-empty-tab'));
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
