// BE-28: extra panels side by side. Panels: the Map (#map-panel), the right drawer (#drawer: passage guide, timeline, help, ...) and the Reference panel (#ref-panel).
// When a second panel opens, the panels already open are shoved left so both are visible; the reader may be covered. At most two panels are shown:
// a third closes the one opened first. Drag the divider between two panels to change the split (remembered). Escape in the map closes only the map.
(function () {
  const $ = s => document.querySelector(s);
  const PANELS = { map: '#map-panel', drawer: '#drawer', ref: '#ref-panel' };
  let order = [];            // open panels, oldest first
  const was = { map: false, drawer: false, ref: false };
  const lsGet = k => { try { return parseFloat(localStorage.getItem(k)); } catch (e) { return NaN; } };
  const lsSet = (k, v) => { try { localStorage.setItem(k, String(v)); } catch (e) {} };
  const isOpen = k => { const e = $(PANELS[k]); return !!(e && !e.hidden && e.isConnected); };
  function closePanel(k) {
    if (k === 'map') { const b = $('#map-close'); if (b) b.click(); else { const m = $('#map-panel'); if (m) m.hidden = true; } }
    else if (k === 'ref') { if (window.BERef && BERef.close) BERef.close(); else { const r = $('#ref-panel'); if (r) r.hidden = true; } }
    else { const d = $('#drawer'); if (d) { d.hidden = true; d.classList.remove('wide'); } }
  }
  function divider() {
    let dv = $('#be28-split');
    if (!dv) {
      dv = document.createElement('div'); dv.id = 'be28-split'; dv.title = 'Drag to change how the two panels share the width (double-click to reset)'; dv.setAttribute('role', 'separator');
      document.body.appendChild(dv);
      let drag = false;
      dv.addEventListener('pointerdown', ev => { drag = true; dv.setPointerCapture(ev.pointerId); ev.preventDefault(); document.body.classList.add('be28-dragging'); });
      dv.addEventListener('pointermove', ev => { if (!drag) return; const f = Math.min(0.8, Math.max(0.2, ev.clientX / window.innerWidth)); lsSet('be.panels.split', f.toFixed(3)); layout(); });
      const end = () => { drag = false; document.body.classList.remove('be28-dragging'); };
      dv.addEventListener('pointerup', end); dv.addEventListener('pointercancel', end);
      dv.addEventListener('dblclick', () => { try { localStorage.removeItem('be.panels.split'); } catch (e) {} layout(); });
    }
    return dv;
  }
  function place(k, left, right) {
    const e = $(PANELS[k]); if (!e) return;
    e.style.setProperty('left', left + 'px', 'important'); e.style.setProperty('right', right + 'px', 'important'); e.style.setProperty('width', 'auto', 'important');
  }
  function unplace(k) { const e = $(PANELS[k]); if (!e) return; ['left', 'right', 'width'].forEach(p => e.style.removeProperty(p)); }
  function refreshMap() { try { const m = window.BEMap; if (m && m.map) setTimeout(() => { try { m.map.invalidateSize({ animate: false }); } catch (e) {} }, 30); } catch (e) {} }
  let busy = false;
  function layout() {
    if (busy) return; busy = true;
    try {
      // track open/close transitions
      Object.keys(PANELS).forEach(k => { const o = isOpen(k); if (o && !was[k]) { order = order.filter(x => x !== k); order.push(k); } if (!o) order = order.filter(x => x !== k); was[k] = o; });
      order = order.filter(isOpen);
      if (order.length > 2) { const oldest = order[0]; closePanel(oldest); order = order.filter(x => x !== oldest && isOpen(x)); }
      const dv = divider(); const W = window.innerWidth;
      if (order.length === 2) {
        let f = lsGet('be.panels.split'); if (!(f > 0)) f = 0.5;
        let lw = Math.round(W * f); const minW = Math.min(300, Math.floor(W * 0.3));
        lw = Math.max(minW, Math.min(W - minW, lw));
        document.body.classList.add('be28-two');
        place(order[0], 0, W - lw);          // opened first: shoved to the left
        place(order[1], lw, 0);              // opened last: on the right
        Object.keys(PANELS).forEach(k => { if (!order.includes(k)) unplace(k); });
        dv.style.left = (lw - 3) + 'px'; dv.hidden = false;
      } else {
        document.body.classList.remove('be28-two'); dv.hidden = true;
        Object.keys(PANELS).forEach(unplace);
      }
      if (order.includes('map')) refreshMap();
      if (window.BELayout && BELayout.drawerSync && order.length === 2) { /* page push is overridden by CSS below */ }
    } finally { busy = false; }
  }
  function watch(e) { if (e && !e.dataset.be28) { e.dataset.be28 = '1'; new MutationObserver(layout).observe(e, { attributes: true, attributeFilter: ['hidden', 'class'] }); } }
  function start() {
    Object.values(PANELS).forEach(q => watch($(q)));
    new MutationObserver(() => { Object.values(PANELS).forEach(q => watch($(q))); layout(); }).observe(document.body, { childList: true });
    window.addEventListener('resize', layout);
    layout();
  }
  if (document.readyState === 'complete') start(); else window.addEventListener('load', start);
  window.BEPanels = { layout, order: () => order.slice() };
})();
