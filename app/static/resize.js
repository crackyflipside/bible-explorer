// BE-8: shared drag-resize helper for panels (Ask panel, Map panel). Plain JS, no dependencies.
// BEResize.attach({handle, axis:'y'|'x', sign:+1|-1, getSize, apply(size, save), bounds()->{min,max}, key, defaultSize, onDrag, onEnd, bodyClass})
// - pointer events (mouse, pen, touch); double-click resets to defaultSize; size remembered in localStorage under key
// - window resize re-clamps the saved size; arrow keys on the focused handle nudge it
// sign: +1 when dragging toward increasing coordinate grows the panel (e.g. left edge of a right-hand panel dragged left), -1 otherwise.
'use strict';
window.BEResize = (() => {
  const lsGet = k => { try { return localStorage.getItem(k); } catch (e) { return null; } };
  const lsSet = (k, v) => { try { localStorage.setItem(k, v); } catch (e) {} };
  const lsDel = k => { try { localStorage.removeItem(k); } catch (e) {} };
  function attach(o) {
    const hd = typeof o.handle === 'string' ? document.querySelector(o.handle) : o.handle;
    if (!hd) return null;
    const clamp = v => { const b = o.bounds(); return Math.round(Math.min(b.max, Math.max(b.min, v))); };
    const key = () => typeof o.key === 'function' ? o.key() : o.key;
    const savedSize = () => { const s = parseFloat(lsGet(key())); return isNaN(s) ? null : s; };
    const apply = (v, save) => { const c = clamp(v); o.apply(c, save); if (save) lsSet(key(), String(c)); return c; };
    const restore = () => { const s = savedSize(); if (s === null && o.onNoSaved) { o.onNoSaved(); return; } apply(s === null ? o.defaultSize() : s, false); };   // BE-11: onNoSaved keeps a CSS default (e.g. flex split)
    restore();
    let drag = null;
    const pos = ev => o.axis === 'x' ? ev.clientX : ev.clientY;
    hd.addEventListener('pointerdown', ev => {
      if (ev.button !== 0) return; ev.preventDefault(); ev.stopPropagation();
      try { hd.setPointerCapture(ev.pointerId); } catch (e) {}
      drag = {p: pos(ev), size: o.getSize()}; document.body.classList.add(o.bodyClass || 'be-resizing');
    });
    hd.addEventListener('pointermove', ev => {
      if (!drag) return;
      apply(drag.size + (o.sign || 1) * (pos(ev) - drag.p), false);
      if (o.onDrag) o.onDrag();
    });
    const end = () => { if (!drag) return; drag = null; document.body.classList.remove(o.bodyClass || 'be-resizing'); lsSet(key(), String(clamp(o.getSize()))); if (o.onEnd) o.onEnd(); };
    hd.addEventListener('pointerup', end); hd.addEventListener('pointercancel', end); hd.addEventListener('lostpointercapture', end);
    hd.addEventListener('dblclick', ev => { ev.preventDefault(); lsDel(key()); if (o.onNoSaved) o.onNoSaved(); else apply(o.defaultSize(), false); if (o.onEnd) o.onEnd(); });
    hd.addEventListener('keydown', ev => {
      const grow = o.axis === 'x' ? 'ArrowLeft' : 'ArrowUp', shrink = o.axis === 'x' ? 'ArrowRight' : 'ArrowDown';
      const g = (o.sign || 1) === 1 ? shrink : grow, s2 = (o.sign || 1) === 1 ? grow : shrink;   // arrow toward the panel's growth direction
      if (ev.key === g) { ev.preventDefault(); apply(o.getSize() + 20, true); if (o.onEnd) o.onEnd(); }
      else if (ev.key === s2) { ev.preventDefault(); apply(o.getSize() - 20, true); if (o.onEnd) o.onEnd(); }
    });
    window.addEventListener('resize', () => { restore(); if (o.onEnd) o.onEnd(); });
    return {apply, restore, reset: () => { lsDel(key()); apply(o.defaultSize(), false); }};
  }
  return {attach};
})();
