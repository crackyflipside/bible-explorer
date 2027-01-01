// BE-27: journey playback on the map (9), deep zoom for study-Bible images (13). Uses the map's public BEMap API (BEMap.M) and adds
// no GPU context: the marker moves with requestAnimationFrame on Leaflet's own layers. Journey lines are reconstructions; the label says so.
(function () {
  const $ = s => document.querySelector(s);
  const E = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  // ---------------- (9) journey playback ----------------
  const P = { raf: 0, marker: null, trail: null, playing: false, i: 0, t: 0, j: null };
  function M() { return window.BEMap && BEMap.M; }
  function stop(keep) { cancelAnimationFrame(P.raf); P.playing = false; if (!keep) { try { P.marker && P.marker.remove(); P.trail && P.trail.remove(); } catch (e) {} P.marker = P.trail = null; } const b = $('#jp-play'); if (b) b.textContent = '▶ Play'; }
  function stopsOf(id) { const m = M(); const j = m && m.jdata && m.jdata[id]; return j ? { j, stops: j.stops.filter(s => s.lat != null && s.lon != null) } : null; }
  function caption(s, k, n, j) { const c = $('#jp-cap'); if (!c) return; c.innerHTML = '<b>' + (k + 1) + '/' + n + ' ' + E(s.label || s.name || '') + '</b>' + (s.ref ? ' · <a href="#" class="jp-ref" data-o="' + E(s.ref) + '">' + E(s.ref.replace(/\./g, ' ').replace(/ (\d+) (\d+)$/, ' $1:$2')) + '</a>' : '') + ' <span class="dim">· ' + E(j.label) + ' (reconstruction: straight lines between the stops the verses name, not the actual road)</span>'; }
  async function play() {
    const m = M(); if (!m || !m.map || !window.L) return; const sel = $('#map-journey'); const id = sel && sel.value; if (!id || id === 'paul-all') return;
    if (!m.jdata) { try { await m.jload; } catch (e) {} }
    const d = stopsOf(id); if (!d || d.stops.length < 2) { const c = $('#jp-cap'); if (c) c.textContent = 'This journey has fewer than two located stops.'; return; }
    if (P.playing) { stop(true); return; }
    if (P.j !== id || !P.marker) { stop(); P.j = id; P.i = 0; P.t = 0; P.marker = L.circleMarker([d.stops[0].lat, d.stops[0].lon], { radius: 9, color: '#fff', weight: 3, fillColor: d.j.color || '#c0392b', fillOpacity: 1, pane: 'places' }).addTo(m.map); P.trail = L.polyline([[d.stops[0].lat, d.stops[0].lon]], { color: d.j.color || '#c0392b', weight: 5, opacity: 0.9, pane: 'routes' }).addTo(m.map); }
    P.playing = true; $('#jp-play').textContent = '❚❚ Pause'; let last = performance.now(); caption(d.stops[P.i], P.i, d.stops.length, d.j);
    const speed = () => +(($('#jp-speed') || {}).value || 1);
    const step = now => {
      if (!P.playing || !m.map || !P.marker) return; const dt = Math.min(0.1, (now - last) / 1000); last = now;
      const a = d.stops[P.i], b = d.stops[P.i + 1]; if (!b) { stop(true); caption(a, P.i, d.stops.length, d.j); return; }
      P.t += dt * speed() * 0.6; const t = Math.min(1, P.t), lat = a.lat + (b.lat - a.lat) * t, lon = a.lon + (b.lon - a.lon) * t; P.marker.setLatLng([lat, lon]);
      const pts = d.stops.slice(0, P.i + 1).map(s => [s.lat, s.lon]); pts.push([lat, lon]); P.trail.setLatLngs(pts);
      if (t >= 1) { P.i++; P.t = 0; caption(d.stops[P.i], P.i, d.stops.length, d.j); if (!m.map.getBounds().pad(-0.1).contains([b.lat, b.lon])) m.map.panTo([b.lat, b.lon], { animate: true }); if ($('#jp-sync') && $('#jp-sync').checked && d.stops[P.i].ref && BEMap.openInReaderKeepMap) BEMap.openInReaderKeepMap(d.stops[P.i].ref); P.pause = now + 700 / speed(); }
      if (P.pause && now < P.pause) { last = now; P.raf = requestAnimationFrame(step); return; } P.pause = 0;
      P.raf = requestAnimationFrame(step); };
    P.raf = requestAnimationFrame(step);
  }
  function ui() {
    const sel = $('#map-journey'); if (!sel) { if (P.marker) stop(); return; }
    let bar = $('#jp-bar'); const id = sel.value, ok = id && id !== 'paul-all';
    if (!bar) { bar = document.createElement('span'); bar.id = 'jp-bar'; bar.className = 'jp-bar';
      bar.innerHTML = '<button type="button" id="jp-play" title="Play the journey stop by stop (a reconstruction)">▶ Play</button><button type="button" id="jp-reset" title="Back to the first stop">⏮</button><select id="jp-speed" title="Speed"><option value="0.5">slow</option><option value="1" selected>normal</option><option value="2.5">fast</option></select><label title="Open each stop\'s verse in the reader behind the map"><input type="checkbox" id="jp-sync"> follow in reader</label>';
      sel.closest('label') ? sel.closest('label').after(bar) : sel.after(bar);
      const cap = document.createElement('div'); cap.id = 'jp-cap'; cap.className = 'jp-cap small';
      const mp = $('#map-panel'); const lf = $('#map-leaflet'); if (lf && lf.parentNode) lf.parentNode.insertBefore(cap, lf);
      $('#jp-play').onclick = play; $('#jp-reset').onclick = () => { stop(); P.j = null; const c = $('#jp-cap'); if (c) c.innerHTML = ''; };
      cap.onclick = e => { const a = e.target.closest('a.jp-ref'); if (a) { e.preventDefault(); if (BEMap.openInReaderKeepMap) BEMap.openInReaderKeepMap(a.dataset.o); } };
      sel.addEventListener('change', () => { stop(); P.j = null; const c = $('#jp-cap'); if (c) c.innerHTML = ''; ui(); });
    }
    bar.hidden = !ok; const cap = $('#jp-cap'); if (cap) cap.hidden = !ok;
  }
  function startJ() { new MutationObserver(() => { const mp = $('#map-panel'); if (mp && mp.hidden && P.marker) stop(); if ($('#map-journey') && !$('#jp-bar')) ui(); }).observe(document.body, { childList: true, subtree: false, attributes: true, attributeFilter: ['hidden'] });
    setInterval(() => { if ($('#map-journey')) ui(); else if (P.marker) stop(); }, 1500); }

  // ---------------- (13) deep zoom for study-Bible images (CSS transforms, composited by the GPU) ----------------
  // BE-33: prefers the vector (SVG) or 4x upscaled version from /media-hd/ when one exists, falls back to the original.
  // Vector images are drawn at their zoomed size (width/height), not CSS-scaled, so they stay sharp at any zoom.
  const ZMAX = { original: 12, hd: 32, vector: 128 };
  function mediaId(img) { const m = /(?:^|\/)media(?:-hd)?\/([^?#]+)/.exec(img.getAttribute('src') || ''); if (!m) return null; try { return decodeURIComponent(m[1]); } catch (e) { return m[1]; } }
  function zoomable(img) {
    if (img.dataset.zoom) return; img.dataset.zoom = '1';
    const wrap = document.createElement('div'); wrap.className = 'dz-wrap'; img.parentNode.insertBefore(wrap, img); wrap.appendChild(img);
    const bar = document.createElement('div'); bar.className = 'dz-bar'; bar.innerHTML = '<button type="button" data-z="in" title="Zoom in">+</button><button type="button" data-z="out" title="Zoom out">−</button><button type="button" data-z="fit" title="Fit (double-click the image)">Fit</button><button type="button" data-z="1" title="Actual size">1:1</button><button type="button" class="dz-full" title="Open this image in a large frame (or click the image)">Full window</button><span class="dz-hd" hidden></span><span class="dim small dz-hint">click image for large view · scroll to zoom · drag to pan</span>';
    wrap.parentNode.insertBefore(bar, wrap);
    if (wrap.closest('.dz-lb')) { bar.querySelector('.dz-full').remove(); bar.querySelector('.dz-hint').textContent = 'scroll to zoom · drag to pan · Esc or × to close'; }   // BE-34
    const v = { k: 1, x: 0, y: 0, variant: 'original', baseW: 0, baseH: 0 };
    const apply = () => {
      if (v.variant === 'vector' && v.baseW) {
        if (v.k > 1.001) { img.style.maxWidth = 'none'; img.style.maxHeight = 'none'; img.style.width = (v.baseW * v.k) + 'px'; img.style.height = (v.baseH * v.k) + 'px'; }
        else { img.style.maxWidth = img.style.maxHeight = img.style.width = img.style.height = ''; }
        img.style.transform = 'translate(' + v.x + 'px,' + v.y + 'px)';
      } else img.style.transform = 'translate(' + v.x + 'px,' + v.y + 'px) scale(' + v.k + ')';
      wrap.classList.toggle('dz-on', v.k > 1.01);
    };
    const zoomAt = (f, cx, cy) => { if (v.variant === 'vector' && v.k <= 1.001) { v.baseW = img.clientWidth; v.baseH = img.clientHeight; } const k2 = Math.max(1, Math.min(ZMAX[v.variant] || 12, v.k * f)), g = k2 / v.k; v.x = cx - (cx - v.x) * g; v.y = cy - (cy - v.y) * g; v.k = k2; if (v.k === 1) { v.x = v.y = 0; } apply(); };
    const fit = () => { v.k = 1; v.x = v.y = 0; apply(); };
    wrap.addEventListener('wheel', e => { e.preventDefault(); const r = wrap.getBoundingClientRect(); zoomAt(e.deltaY > 0 ? 0.85 : 1.18, e.clientX - r.left, e.clientY - r.top); }, { passive: false });
    let dr = null; wrap.addEventListener('pointerdown', e => { if (v.k <= 1) return; dr = { x: e.clientX, y: e.clientY, ox: v.x, oy: v.y }; wrap.setPointerCapture(e.pointerId); e.preventDefault(); });
    wrap.addEventListener('pointermove', e => { if (!dr) return; v.x = dr.ox + e.clientX - dr.x; v.y = dr.oy + e.clientY - dr.y; apply(); });
    wrap.addEventListener('pointerup', e => { const wasDrag = dr && Math.hypot(e.clientX - dr.x, e.clientY - dr.y) > 5; const pd = wrap._pd; wrap._pd = null; dr = null;
      if (pd && e.button === 0 && !wasDrag && Math.hypot(e.clientX - pd.x, e.clientY - pd.y) <= 5 && !wrap.closest('.dz-lb')) { clearTimeout(wrap._lbT); wrap._lbT = setTimeout(() => { if (wrap.isConnected) lbOpen(img, wrap); }, 230); } });
    wrap.addEventListener('pointerdown', e => { wrap._pd = { x: e.clientX, y: e.clientY }; });
    wrap.addEventListener('pointercancel', () => { wrap._pd = null; });
    wrap.addEventListener('dblclick', () => { clearTimeout(wrap._lbT); fit(); });
    bar.onclick = e => { const fb = e.target.closest('button.dz-full'); if (fb) { lbOpen(img, wrap); return; } const z = e.target.dataset.z; if (!z) return; const r = wrap.getBoundingClientRect(); if (z === 'in') zoomAt(1.5, r.width / 2, r.height / 2); else if (z === 'out') zoomAt(1 / 1.5, r.width / 2, r.height / 2); else if (z === 'fit') fit(); else { const f = img.naturalWidth / Math.max(1, img.clientWidth) * (v.variant === 'vector' ? v.k : 1); v.k = 1; v.x = v.y = 0; zoomAt(Math.max(1, f), r.width / 2, r.height / 2); } };
    wrap._dz = v;
    const id = mediaId(img);
    if (id) fetch('api/media/hd?id=' + encodeURIComponent(id)).then(r => r.ok ? r.json() : null).then(st => {
      if (!st || !st.variant || st.variant === 'original' || !img.isConnected) return;
      const swap = () => { v.variant = st.variant; const b = bar.querySelector('.dz-hd'); b.hidden = false; b.textContent = st.variant === 'vector' ? 'vector' : 'HD'; b.dataset.variant = st.variant;
        b.title = st.variant === 'vector' ? 'Vector version: stays sharp at any zoom' : 'Upscaled 4x version' + (st.width ? ' (' + st.width + ' x ' + st.height + ')' : ''); fit(); };
      const probe = new Image(); probe.onload = () => { if (!img.isConnected) return; img.onload = swap; img.onerror = () => { img.onerror = null; img.src = st.original && st.original.replace(/^\//, '') || img.src; }; img.src = 'media-hd/' + encodeURIComponent(id); if (img.complete && img.naturalWidth) { img.onload = null; swap(); } };
      probe.onerror = () => {}; probe.src = 'media-hd/' + encodeURIComponent(id);
    }).catch(() => {});
  }
  // ---------------- BE-34: large image frame (lightbox) for opened study-Bible images (gallery, Maps & media, Study Bible images) ----------------
  // Open: quick click inside the docked image, or the "Full window" toolbar button. Close: the frame's x button, a click on the dimmed backdrop
  // (only if the press started on the backdrop), or Escape. Clicks and drags inside the frame only zoom/pan. The docked panel underneath is untouched.
  let LB = null, lbReturnFocus = null;
  function lbTitle(wrap) {
    const host = wrap.closest('#drawer'); if (host) { const t = host.querySelector('#drawer-title'); if (t && t.textContent.trim()) return t.textContent.trim(); }
    const sb = wrap.closest('.sbview'); if (sb) { const h = sb.querySelector('h3'); if (h) return h.textContent.trim() + ' · ESV Study Bible'; }
    return 'ESV Study Bible image';
  }
  function lbOpen(img, wrap) {
    if (LB || !img.isConnected) return;
    lbReturnFocus = document.activeElement;
    const lb = document.createElement('div'); lb.className = 'dz-lb'; lb.setAttribute('role', 'dialog'); lb.setAttribute('aria-modal', 'true'); lb.setAttribute('aria-label', lbTitle(wrap));
    const src = img.getAttribute('src') || '';
    lb.innerHTML = '<div class="dz-lb-back"></div><div class="dz-lb-frame"><div class="dz-lb-head"><span class="dz-lb-title"></span><span class="sp"></span><button type="button" class="dz-lb-x" title="Close (Esc)" aria-label="Close large image">&#10005;</button></div><div class="dz-lb-body mview"><img alt=""></div></div>';
    lb.querySelector('.dz-lb-title').textContent = lbTitle(wrap);
    lb.querySelector('.dz-lb-body img').setAttribute('src', src);
    let downOnBack = false; const back = lb.querySelector('.dz-lb-back');
    back.addEventListener('pointerdown', () => { downOnBack = true; });
    lb.addEventListener('pointerdown', e => { if (e.target !== back) downOnBack = false; });
    back.addEventListener('click', () => { if (downOnBack) lbClose(); downOnBack = false; });
    lb.querySelector('.dz-lb-x').onclick = () => lbClose();
    LB = lb; document.body.appendChild(lb); document.body.classList.add('dz-lb-open');
    lb.querySelector('.dz-lb-x').focus({ preventScroll: true });
  }
  function lbClose() {
    if (!LB) return; LB.remove(); LB = null; document.body.classList.remove('dz-lb-open');
    try { if (lbReturnFocus && lbReturnFocus.isConnected && lbReturnFocus !== document.body) lbReturnFocus.focus({ preventScroll: true }); } catch (e) {}
    lbReturnFocus = null;
  }
  document.addEventListener('keydown', e => {
    if (e.key !== 'Escape' || !LB) return;
    e.preventDefault(); e.stopPropagation(); e.stopImmediatePropagation(); lbClose();
  }, true);
  // If the docked image view goes away (panel closed, back to the gallery, another drawer view), close the frame too.
  new MutationObserver(() => { if (!LB) return; const any = [...document.querySelectorAll('.dz-wrap')].some(w => !w.closest('.dz-lb') && w.isConnected && w.getClientRects().length); if (!any) lbClose(); }).observe(document.body, { attributes: true, attributeFilter: ['hidden'], childList: true, subtree: true });

  const ZSEL = '.mview > img, .sbview > img';
  function startZ() {
    const scan = root => { if (!root || !root.querySelectorAll) return; if (root.matches && root.matches(ZSEL)) zoomable(root); root.querySelectorAll(ZSEL).forEach(zoomable); };
    new MutationObserver(ms => { for (const m of ms) for (const n of m.addedNodes) if (n.nodeType === 1) scan(n); }).observe(document.body, { childList: true, subtree: true });
    scan(document.body);
  }
  function start() { startJ(); startZ(); }
  if (document.readyState === 'complete') start(); else window.addEventListener('load', start);
  window.BEJourney = { play, stop, state: () => ({ playing: P.playing, i: P.i, j: P.j }) };
})();
