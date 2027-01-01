// BE-27: GPU graphics views. One small WebGL2 renderer (thick lines, dashed lines, arcs, points) with an identical Canvas 2D fallback,
// used by: cross-reference arcs + curated quotation/fulfilment arcs, passage network, people/places/events network, family lineage graph,
// and the timeline redraw. Word / theme / topic heatmaps use Canvas 2D. GPU contexts exist only while a view is open and are released
// (WEBGL_lose_context) as soon as the drawer closes or its content changes, because the graphics card is shared with the local AI model.
// No ESV text is drawn into any canvas; verse text appears only in the normal hover previews.
(function () {
  const $ = s => document.querySelector(s);
  const E = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const J = async u => { const r = await fetch(u, { credentials: 'same-origin' }); return r.json(); };
  const LS = (k, v) => { try { if (v === undefined) return JSON.parse(localStorage.getItem('be.viz.' + k) || 'null'); localStorage.setItem('be.viz.' + k, JSON.stringify(v)); } catch (e) { return null; } };
  const dark = () => document.documentElement.dataset.theme === 'dark';
  let forced2d = false; try { forced2d = localStorage.getItem('be.viz.force2d') === '1'; } catch (e) {}
  const active = new Set();

  // ---------------- renderer ----------------
  const VS_L = '#version 300 es\nin vec4 p; in float w; in vec4 c; in float d; uniform vec2 res; out vec4 vc; out float vl; out float vd;\nvoid main(){ float t=float(gl_VertexID&1); float s=float(gl_VertexID>>1)*2.0-1.0; vec2 a=p.xy, b=p.zw; vec2 dir=b-a; float L=max(length(dir),1e-4); vec2 n=vec2(-dir.y,dir.x)/L; vec2 q=mix(a,b,t)+n*s*w*0.5; vl=t*L; vd=d; vc=c; gl_Position=vec4(q.x/res.x*2.0-1.0, 1.0-q.y/res.y*2.0, 0, 1); }';
  const FS_L = '#version 300 es\nprecision mediump float; in vec4 vc; in float vl; in float vd; out vec4 o; void main(){ if(vd>0.5 && mod(vl,9.0)>5.0) discard; o=vec4(vc.rgb*vc.a, vc.a); }';
  const VS_A = '#version 300 es\nin vec3 a; in vec4 c; uniform vec2 res; uniform float hs; out vec4 vc;\nvoid main(){ float t=float(gl_VertexID)/32.0; float cx=(a.x+a.y)*0.5; float r=abs(a.y-a.x)*0.5; float an=3.14159265*t; vec2 q=vec2(cx - r*cos(an), a.z - r*sin(an)*hs); vc=c; gl_Position=vec4(q.x/res.x*2.0-1.0, 1.0-q.y/res.y*2.0, 0, 1); }';
  const FS_A = '#version 300 es\nprecision mediump float; in vec4 vc; out vec4 o; void main(){ o=vec4(vc.rgb*vc.a, vc.a); }';
  const VS_P = '#version 300 es\nin vec3 p; in vec4 c; uniform vec2 res; out vec4 vc; out vec2 uv;\nvoid main(){ vec2 k=vec2(float(gl_VertexID&1), float(gl_VertexID>>1))*2.0-1.0; uv=k; vc=c; vec2 q=p.xy+k*(p.z+1.0); gl_Position=vec4(q.x/res.x*2.0-1.0, 1.0-q.y/res.y*2.0, 0, 1); }';
  const FS_P = '#version 300 es\nprecision mediump float; in vec4 vc; in vec2 uv; out vec4 o; void main(){ float r=length(uv); if(r>1.0) discard; float e=1.0-smoothstep(0.8,1.0,r); o=vec4(vc.rgb*vc.a*e, vc.a*e); }';
  function prog(gl, vs, fs) {
    const mk = (t, s) => { const h = gl.createShader(t); gl.shaderSource(h, s); gl.compileShader(h); if (!gl.getShaderParameter(h, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(h)); return h; };
    const p = gl.createProgram(); gl.attachShader(p, mk(gl.VERTEX_SHADER, vs)); gl.attachShader(p, mk(gl.FRAGMENT_SHADER, fs)); gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p)); return p;
  }
  function surface(host, opts) {
    opts = opts || {};
    host.classList.add('vz-host'); host.innerHTML = '';
    const cv = document.createElement('canvas'); cv.className = 'vz-gl'; const lab = document.createElement('canvas'); lab.className = 'vz-lab';
    host.appendChild(cv); host.appendChild(lab);
    let gl = null, P = null, mode = '2d', ctx = null, buf = null, vao = null;
    if (!forced2d && !opts.no_gl) {
      try { gl = cv.getContext('webgl2', { antialias: true, premultipliedAlpha: true, alpha: true, powerPreference: 'default', preserveDrawingBuffer: false }); } catch (e) { gl = null; }
      if (gl) { try { P = { L: prog(gl, VS_L, FS_L), A: prog(gl, VS_A, FS_A), P: prog(gl, VS_P, FS_P) }; buf = gl.createBuffer(); vao = gl.createVertexArray(); mode = 'webgl2'; } catch (e) { console.warn('viz: WebGL2 failed, using 2D', e); gl = null; } }
    }
    if (!gl) ctx = cv.getContext('2d');
    const lctx = lab.getContext('2d');
    const S = { host, mode, W: 0, H: 0, dpr: 1, lab: lctx, released: false, ondraw: null };
    function size() {
      const r = host.getBoundingClientRect(); S.W = Math.max(50, Math.round(r.width)); S.H = Math.max(50, Math.round(r.height)); S.dpr = Math.min(2, window.devicePixelRatio || 1);
      for (const c of [cv, lab]) { c.width = S.W * S.dpr; c.height = S.H * S.dpr; c.style.width = S.W + 'px'; c.style.height = S.H + 'px'; }
      lctx.setTransform(S.dpr, 0, 0, S.dpr, 0, 0); if (ctx) ctx.setTransform(S.dpr, 0, 0, S.dpr, 0, 0);
    }
    function attr(p, name, size, stride, off, div) { const l = gl.getAttribLocation(p, name); if (l < 0) return; gl.enableVertexAttribArray(l); gl.vertexAttribPointer(l, size, gl.FLOAT, false, stride, off); gl.vertexAttribDivisor(l, div); }
    S.draw = function (scene) {
      if (S.released) return; const W = S.W, H = S.H;
      lctx.clearRect(0, 0, W, H);
      if (gl) {
        gl.viewport(0, 0, cv.width, cv.height); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT); gl.enable(gl.BLEND);
        gl.bindVertexArray(vao); gl.bindBuffer(gl.ARRAY_BUFFER, buf);
        const L = scene.lines || []; if (L.length) {   // x0,y0,x1,y1,w,r,g,b,a,dash
          const f = new Float32Array(L.length * 10); L.forEach((l, i) => { f.set([l[0], l[1], l[2], l[3], l[4], l[5][0], l[5][1], l[5][2], l[5][3], l[6] ? 1 : 0], i * 10); });
          gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA); gl.useProgram(P.L); gl.uniform2f(gl.getUniformLocation(P.L, 'res'), W, H); gl.bufferData(gl.ARRAY_BUFFER, f, gl.STREAM_DRAW);
          attr(P.L, 'p', 4, 40, 0, 1); attr(P.L, 'w', 1, 40, 16, 1); attr(P.L, 'c', 4, 40, 20, 1); attr(P.L, 'd', 1, 40, 36, 1); gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, L.length);
        }
        const A = scene.arcs; if (A && A.n) {   // Float32Array [x0,x1,base, r,g,b,a]*n
          gl.blendFunc(gl.ONE, scene.additive ? gl.ONE : gl.ONE_MINUS_SRC_ALPHA); gl.useProgram(P.A); gl.uniform2f(gl.getUniformLocation(P.A, 'res'), W, H); gl.uniform1f(gl.getUniformLocation(P.A, 'hs'), scene.hs || 1);
          gl.bufferData(gl.ARRAY_BUFFER, A.data.subarray(0, A.n * 7), gl.STREAM_DRAW); attr(P.A, 'a', 3, 28, 0, 1); attr(P.A, 'c', 4, 28, 12, 1); gl.drawArraysInstanced(gl.LINE_STRIP, 0, 33, A.n);
        }
        const Pt = scene.points || []; if (Pt.length) {   // x,y,r,[rgba]
          const f = new Float32Array(Pt.length * 7); Pt.forEach((p, i) => f.set([p[0], p[1], p[2], p[3][0], p[3][1], p[3][2], p[3][3]], i * 7));
          gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA); gl.useProgram(P.P); gl.uniform2f(gl.getUniformLocation(P.P, 'res'), W, H); gl.bufferData(gl.ARRAY_BUFFER, f, gl.STREAM_DRAW);
          attr(P.P, 'p', 3, 28, 0, 1); attr(P.P, 'c', 4, 28, 12, 1); gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, Pt.length);
        }
        gl.bindVertexArray(null);
      } else {
        ctx.clearRect(0, 0, W, H); const col = c => 'rgba(' + Math.round(c[0] * 255) + ',' + Math.round(c[1] * 255) + ',' + Math.round(c[2] * 255) + ',' + c[3] + ')';
        for (const l of scene.lines || []) { ctx.beginPath(); ctx.setLineDash(l[6] ? [5, 4] : []); ctx.strokeStyle = col(l[5]); ctx.lineWidth = l[4]; ctx.moveTo(l[0], l[1]); ctx.lineTo(l[2], l[3]); ctx.stroke(); }
        ctx.setLineDash([]);
        const A = scene.arcs; if (A && A.n) { const d = A.data, hs = scene.hs || 1, lim = Math.min(A.n, 25000); ctx.globalCompositeOperation = scene.additive ? 'lighter' : 'source-over'; ctx.lineWidth = 1;
          for (let i = 0; i < lim; i++) { const o = i * 7, cx = (d[o] + d[o + 1]) / 2, r = Math.abs(d[o + 1] - d[o]) / 2; if (r < 0.3) continue; ctx.strokeStyle = col([d[o + 3], d[o + 4], d[o + 5], d[o + 6]]); ctx.beginPath(); ctx.ellipse(cx, d[o + 2], r, r * hs, 0, Math.PI, 2 * Math.PI); ctx.stroke(); }
          ctx.globalCompositeOperation = 'source-over'; }
        for (const p of scene.points || []) { ctx.beginPath(); ctx.fillStyle = col(p[3]); ctx.arc(p[0], p[1], p[2], 0, 2 * Math.PI); ctx.fill(); }
      }
      if (S.ondraw) S.ondraw(lctx);
    };
    S.release = function () {
      if (S.released) return; S.released = true; active.delete(S); try { ro.disconnect(); } catch (e) {}
      if (gl) { try { const x = gl.getExtension('WEBGL_lose_context'); if (x) x.loseContext(); } catch (e) {} }
      gl = null; cv.width = cv.height = 0; lab.width = lab.height = 0;
    };
    const ro = new ResizeObserver(() => { if (S.released) return; if (!host.isConnected) { S.release(); return; } size(); if (S.redraw) S.redraw(); });
    size(); ro.observe(host); active.add(S);
    return S;
  }
  // release GPU contexts as soon as their view is gone or the drawer is closed
  function sweep() { for (const s of [...active]) { const d = $('#drawer'); if (!s.host.isConnected || (d && d.contains(s.host) && d.hidden)) s.release(); } }
  function startWatch() { const d = $('#drawer'); if (d) { new MutationObserver(sweep).observe(d, { attributes: true, attributeFilter: ['hidden'], childList: true, subtree: true }); } }
  if (document.readyState === 'complete') startWatch(); else window.addEventListener('load', startWatch);

  // ---------------- helpers ----------------
  const hex = h => { const n = parseInt(h.slice(1), 16); return [(n >> 16 & 255) / 255, (n >> 8 & 255) / 255, (n & 255) / 255]; };
  const C = (h, a) => hex(h).concat([a]);
  const txt = () => getComputedStyle(document.documentElement).getPropertyValue('--fg').trim(); const dim = () => getComputedStyle(document.documentElement).getPropertyValue('--fg-dim').trim();
  function drawer(title) { const d = $('#drawer'); d.hidden = false; d.classList.add('wide'); $('#drawer-title').textContent = title; const b = $('#drawer-body'); b.onclick = null; b.onchange = null; return b; }
  function goRef(osis) { if (window.beGoto) beGoto(osis); }
  function goChapter(book, ch) { if (window.beGoto) beGoto(book + '.' + ch + '.1'); }
  function tip(host) { let t = host.querySelector('.vz-tip'); if (!t) { t = document.createElement('div'); t.className = 'vz-tip'; t.hidden = true; host.appendChild(t); } return t; }
  function showTip(t, x, y, html) { if (!html) { t.hidden = true; return; } t.innerHTML = html; t.hidden = false; const pw = t.parentNode.clientWidth; t.style.left = Math.min(pw - t.offsetWidth - 4, x + 12) + 'px'; t.style.top = (y + 14) + 'px'; }
  function modeNote(S) { return '<span class="vz-mode" title="Drawn with ' + (S.mode === 'webgl2' ? 'the graphics card (WebGL2); released when you close this view' : 'Canvas 2D (WebGL2 is not available here, or 2D was chosen)') + '">' + (S.mode === 'webgl2' ? 'GPU' : '2D') + '</span>'; }
  function panZoom(S, view, redraw, opt) {
    opt = opt || {}; const el = S.host; let drag = null;
    el.addEventListener('wheel', e => { e.preventDefault(); const r = el.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top, f = e.deltaY > 0 ? 0.85 : 1.18;
      const k2 = Math.max(opt.min || 0.2, Math.min(opt.max || 40, view.k * f)), g = k2 / view.k; view.tx = mx - (mx - view.tx) * g; if (!opt.xonly) view.ty = my - (my - view.ty) * g; view.k = k2; redraw(); }, { passive: false });
    el.addEventListener('pointerdown', e => { if (e.button !== 0) return; drag = { x: e.clientX, y: e.clientY, tx: view.tx, ty: view.ty, moved: false }; });
    window.addEventListener('pointermove', e => { if (!drag || S.released) return; const dx = e.clientX - drag.x, dy = e.clientY - drag.y; if (Math.abs(dx) + Math.abs(dy) > 3) drag.moved = true; view.tx = drag.tx + dx; if (!opt.xonly) view.ty = drag.ty + dy; if (drag.moved) redraw(); });
    window.addEventListener('pointerup', () => { if (drag) { S.lastDragMoved = drag.moved; } drag = null; });
  }

  // ---------------- books axis (shared) ----------------
  let BOOKS = null; async function books() { if (!BOOKS) BOOKS = await J('api/viz/books'); return BOOKS; }
  function bookAt(ord) { for (const b of BOOKS.books) if (ord >= b.start && ord <= b.end) return b; return null; }
  function chapAt(ord) { const cs = BOOKS.chapters; let lo = 0, hi = cs.length - 1; while (lo < hi) { const m = (lo + hi + 1) >> 1; if (cs[m][2] <= ord) lo = m; else hi = m - 1; } return cs[lo]; }
  function ordLabel(ord) { const c = chapAt(ord), b = bookAt(ord); return (b ? b.name : c[0]) + ' ' + c[1]; }

  // ---------------- (1)+(11) arc diagram ----------------
  async function arcs(opts) {
    opts = opts || {}; const st = Object.assign({ src: 'xref', votes: 20, book: '', rels: 'quotes,fulfills,parallel_to,alludes_to' }, LS('arcs') || {}, opts); LS('arcs', st);
    const b = drawer(st.src === 'xref' ? 'Cross-reference arcs' : 'Quotations, fulfilments and parallels'); await books();
    b.innerHTML = '<div class="vz-bar">' + (window.BEBridges ? BEBridges.sourceChipHtml(st.src === 'xref' ? 'src:openbible-xref' : 'src:grok-extract', st.src === 'xref' ? 'voted' : 'curated') + ' ' : '') + '<select id="vz-src"><option value="xref"' + (st.src === 'xref' ? ' selected' : '') + '>Cross references (OpenBible.info)</option><option value="links"' + (st.src === 'links' ? ' selected' : '') + '>Quotations, fulfilments, parallels (curated)</option></select> ' +
      (st.src === 'xref' ? '<label title="Only cross references with at least this many OpenBible.info helpfulness votes">min votes <input id="vz-votes" type="number" min="0" value="' + st.votes + '" style="width:52px"></label> <label>Book <select id="vz-book"><option value="">all books (by chapter)</option>' + BOOKS.books.map(x => '<option value="' + x.osis + '"' + (x.osis === st.book ? ' selected' : '') + '>' + E(x.name) + '</option>').join('') + '</select></label>'
        : ['quotes', 'fulfills', 'parallel_to', 'alludes_to'].map(r => '<label><input type="checkbox" data-rel="' + r + '"' + (st.rels.includes(r) ? ' checked' : '') + '> <span class="vz-sw vz-' + r + '"></span>' + { quotes: 'quotes', fulfills: 'fulfilment (interpretation)', parallel_to: 'parallel', alludes_to: 'allusion' }[r] + '</label>').join(' ')) +
      ' <span class="dim small">Scroll to zoom, drag to pan, click an arc.</span> <span id="vz-mode"></span></div><div id="vz-cv" class="vz-cv"></div><div id="vz-det" class="small vz-det"></div><p class="dim small" id="vz-src-note"></p>';
    const S = surface($('#vz-cv')); $('#vz-mode').innerHTML = modeNote(S);
    let data, n = 0, raw = [], links = [];
    if (st.src === 'xref') { data = await J('api/viz/xref-arcs?min_votes=' + st.votes + (st.book ? '&book=' + st.book : '')); raw = data.arcs || []; $('#vz-src-note').textContent = data.source + ' Showing ' + (data.shown || 0).toLocaleString() + ' of ' + (data.total || 0).toLocaleString() + (data.level === 'chapter' ? ' chapter pairs.' : ' cross references.'); }
    else { data = await J('api/viz/links?rels=' + st.rels); links = data.links || []; $('#vz-src-note').textContent = data.source; }
    if (S.released) return;
    const view = { k: 1, tx: 0, ty: 0 }; const TOT = BOOKS.total;
    const REL = { quotes: '#2a7fd4', fulfills: '#b04ad0', parallel_to: '#2c9a5a', alludes_to: '#d08a1c' };
    let maxN = 1; if (st.src === 'xref') for (let i = 2; i < raw.length; i += 3) maxN = Math.max(maxN, raw[i]);
    const count = st.src === 'xref' ? raw.length / 3 : links.length; const buf = new Float32Array(Math.max(1, count) * 7);
    let sel = -1, hover = -1; const slot = new Int32Array(Math.max(1, count));
    function X(ord) { return 10 + (ord / TOT) * (S.W - 20) * view.k + view.tx; }
    function redraw() {
      const base = S.H - 34, hs = Math.min(1, (base - 8) / Math.max(1, (S.W - 20) * view.k / 2)); n = 0;
      for (let q = 0; q < count; q++) { const i = count - 1 - q;   // weakest first, so the strongest links are drawn on top
        let a, z, col;
        if (st.src === 'xref') { a = raw[i * 3]; z = raw[i * 3 + 1]; const c = raw[i * 3 + 2]; const nt = TOT * 0.744;
          const h = a < nt && z < nt ? '#3d7fd8' : a >= nt && z >= nt ? '#e0812b' : '#9b4fd1'; const dens = Math.min(1, 4000 / Math.max(1, count)); const al = Math.min(0.85, (0.02 + 0.75 * Math.pow(c / maxN, 0.6)) * (0.35 + 0.65 * dens) + 0.04 * dens); col = C(h, al); }
        else { const l = links[i]; a = l.a; z = l.z; col = C(REL[l.rel] || '#888', l.confidence < 0.7 ? 0.45 : 0.8); }
        if (i === sel || i === hover) col = C(dark() ? '#ffffff' : '#000000', 1);
        const o = n * 7; buf[o] = X(a); buf[o + 1] = X(z); buf[o + 2] = base; buf.set(col, o + 3); slot[n] = i; n++;
      }
      const lines = [], dk = dark();
      BOOKS.books.forEach((bk, i) => { const x0 = X(bk.start), x1 = X(bk.end + 1); if (x1 < 0 || x0 > S.W) return; lines.push([x0, base + 9, x1 - 1, base + 9, 10, C(bk.testament === 'NT' ? '#e0812b' : '#3d7fd8', i % 2 ? 0.55 : 0.85)]); });
      S.ondraw = g => { g.font = '12px sans-serif'; g.fillStyle = txt(); g.textBaseline = 'top';
        let lastR = -1e9; BOOKS.books.forEach(bk => { const x0 = X(bk.start), x1 = X(bk.end + 1), w = g.measureText(bk.name).width; const lab = (x1 - x0) > w + 4 ? bk.name : (x1 - x0) > g.measureText(bk.osis).width + 2 ? bk.osis : ''; if (!lab) return; const cx = (x0 + x1) / 2 - g.measureText(lab).width / 2; if (cx < lastR + 3 || cx < 0 || cx > S.W) return; g.fillText(lab, cx, base + 16); lastR = cx + g.measureText(lab).width; });
        g.fillStyle = dim(); g.fillText(st.src === 'xref' ? 'blue: within the OT · orange: within the NT · purple: OT ↔ NT' : 'colour = link type; faint = lower confidence', 6, 4); };
      S.draw({ lines, arcs: { data: buf, n }, hs, additive: st.src === 'xref' && !dk ? false : st.src === 'xref' });
      S.hs = hs; S.base = base;
    }
    S.redraw = redraw; panZoom(S, view, redraw, { xonly: true, min: 1, max: 60 });
    function hit(mx, my) { let best = -1, bd = 5; for (let i = 0; i < n; i++) { const o = i * 7, cx = (buf[o] + buf[o + 1]) / 2, r = Math.abs(buf[o + 1] - buf[o]) / 2; if (r < 1 || my > S.base) continue; const dy = (S.base - my) / (S.hs || 1); const d = Math.abs(Math.hypot(mx - cx, dy) - r) * Math.min(1, S.hs * 1.5 + 0.3); if (d < bd) { bd = d; best = slot[i]; } } return best; }
    const T = tip(S.host);
    function info(i) { if (i < 0) return '';
      if (st.src === 'xref') { const a = raw[i * 3], z = raw[i * 3 + 1], c = raw[i * 3 + 2]; return data.level === 'chapter' ? '<b>' + E(ordLabel(a)) + ' ↔ ' + E(ordLabel(z)) + '</b><br>' + c + ' cross reference' + (c === 1 ? '' : 's') + ' with ≥ ' + st.votes + ' votes' : '<b>' + E(vref(a)) + ' → ' + E(vref(z)) + '</b><br>' + c + ' votes'; }
      const l = links[i]; return '<b>' + E(l.from) + ' → ' + E(l.to) + '</b><br>' + E(l.rel.replace('_', ' ')) + (l.note ? ' · ' + E(l.note) : '') + '<br><span class="dim">source ' + (window.BEBridges ? BEBridges.sourceChipHtml(l.source, l.method) : E(l.source)) + ', ' + E(l.method) + ', confidence ' + l.confidence + (l.attribution ? ' · ' + E(l.attribution) : '') + '</span>'; }
    function vref(ord) { const c = chapAt(ord), b = bookAt(ord); return (b ? b.name : c[0]) + ' ' + c[1] + ':' + (ord - c[2] + 1); }
    function vosis(ord) { const c = chapAt(ord); return c[0] + '.' + c[1] + '.' + (ord - c[2] + 1); }
    S.host.addEventListener('mousemove', e => { const r = S.host.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top; const h = hit(mx, my); if (h !== hover) { hover = h; redraw(); } showTip(T, mx, my, info(h)); });
    S.host.addEventListener('mouseleave', () => { hover = -1; T.hidden = true; redraw(); });
    S.host.addEventListener('click', e => { if (S.lastDragMoved) { S.lastDragMoved = false; return; } const r = S.host.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top; sel = hit(mx, my); redraw(); const d = $('#vz-det');
      if (sel < 0) { d.innerHTML = ''; if (my > S.base) { const ord = ((mx - view.tx - 10) / ((S.W - 20) * view.k)) * TOT; const bk = bookAt(Math.round(ord)); if (bk && st.src === 'xref') arcs({ book: bk.osis === st.book ? '' : bk.osis }); } return; }
      let a, z; if (st.src === 'xref') { a = raw[sel * 3]; z = raw[sel * 3 + 1]; } else { a = links[sel].a; z = links[sel].z; }
      const lv = st.src === 'links' || data.level === 'verse';
      d.innerHTML = info(sel) + '<div>' + (lv ? '<a href="#" data-o="' + vosis(a) + '">Open ' + E(vref(a)) + '</a> · <a href="#" data-o="' + vosis(z) + '">Open ' + E(vref(z)) + '</a>' : '<a href="#" data-o="' + chapAt(a)[0] + '.' + chapAt(a)[1] + '.1">Open ' + E(ordLabel(a)) + '</a> · <a href="#" data-o="' + chapAt(z)[0] + '.' + chapAt(z)[1] + '.1">Open ' + E(ordLabel(z)) + '</a>') + '</div>'; });
    $('#vz-det').onclick = e => { const a = e.target.closest('a[data-o]'); if (a) { e.preventDefault(); goRef(a.dataset.o); } };
    b.onchange = e => { const t = e.target; if (t.id === 'vz-src') arcs({ src: t.value }); else if (t.id === 'vz-votes') arcs({ votes: Math.max(0, +t.value || 0) }); else if (t.id === 'vz-book') arcs({ book: t.value }); else if (t.dataset.rel) { const r = [...b.querySelectorAll('[data-rel]')].filter(x => x.checked).map(x => x.dataset.rel).join(','); arcs({ rels: r || 'quotes' }); } };
    redraw();
  }

  // ---------------- force layout (networks) ----------------
  function force(nodes, edges, W, H, it) {
    const N = nodes.length, idx = new Map(nodes.map((n, i) => [n.id, i])); it = it || 260;
    nodes.forEach((n, i) => { if (n.x == null) { const a = i * 2.399, r = 20 + 14 * Math.sqrt(i); n.x = Math.cos(a) * r; n.y = Math.sin(a) * r; } });
    const E2 = edges.map(e => [idx.get(e[0]), idx.get(e[1]), e[2] || 1]).filter(e => e[0] != null && e[1] != null);
    const k = Math.sqrt((W * H) / Math.max(1, N)) * 0.55; let t = Math.min(W, H) / 8;
    const dx = new Float32Array(N), dy = new Float32Array(N);
    for (let s = 0; s < it; s++) {
      dx.fill(0); dy.fill(0);
      for (let i = 0; i < N; i++) for (let j = i + 1; j < N; j++) { let x = nodes[i].x - nodes[j].x, y = nodes[i].y - nodes[j].y, d2 = x * x + y * y + 0.01; const f = k * k / d2; dx[i] += x * f; dy[i] += y * f; dx[j] -= x * f; dy[j] -= y * f; }
      for (const [a, b] of E2) { const x = nodes[a].x - nodes[b].x, y = nodes[a].y - nodes[b].y, d = Math.sqrt(x * x + y * y) + 0.01, f = d / k; dx[a] -= x * f; dy[a] -= y * f; dx[b] += x * f; dy[b] += y * f; }
      for (let i = 0; i < N; i++) { if (nodes[i].fixed) continue; dx[i] -= nodes[i].x * 0.02; dy[i] -= nodes[i].y * 0.02; const d = Math.sqrt(dx[i] * dx[i] + dy[i] * dy[i]) + 0.01; nodes[i].x += dx[i] / d * Math.min(d, t); nodes[i].y += dy[i] / d * Math.min(d, t); }
      t *= 0.985;
    }
  }
  function netView(host, nodes, edges, style) {
    const S = surface(host), view = { k: 1, tx: 0, ty: 0 }; let hover = null;
    function fit() { const xs = nodes.map(n => n.x), ys = nodes.map(n => n.y); const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys); const k = Math.min((S.W - 80) / Math.max(1, x1 - x0), (S.H - 60) / Math.max(1, y1 - y0), 3); view.k = k; view.tx = S.W / 2 - (x0 + x1) / 2 * k; view.ty = S.H / 2 - (y0 + y1) / 2 * k; }
    const P = n => [n.x * view.k + view.tx, n.y * view.k + view.ty]; const byId = new Map(nodes.map(n => [n.id, n]));
    function redraw() {
      const lines = [], pts = [];
      for (const e of edges) { const a = byId.get(e[0]), b = byId.get(e[1]); if (!a || !b) continue; const [x0, y0] = P(a), [x1, y1] = P(b); const hl = hover && (hover === a || hover === b); lines.push([x0, y0, x1, y1, style.ew(e, hl), style.ec(e, hl), style.dash ? style.dash(e) : false]); }
      for (const n of nodes) { const [x, y] = P(n); pts.push([x, y, style.r(n) * (n === hover ? 1.4 : 1), style.nc(n)]); }
      S.ondraw = g => { g.font = '12px sans-serif'; g.textBaseline = 'middle'; for (const n of nodes) { if (!style.showLabel(n, view.k, n === hover || (hover && edges.some(e => (e[0] === hover.id && e[1] === n.id) || (e[1] === hover.id && e[0] === n.id))))) continue; const [x, y] = P(n); const s = style.label(n); g.lineWidth = 3; g.strokeStyle = dark() ? 'rgba(20,20,24,.85)' : 'rgba(255,255,255,.9)'; g.strokeText(s, x + style.r(n) + 3, y); g.fillStyle = txt(); g.fillText(s, x + style.r(n) + 3, y); } };
      S.draw({ lines, points: pts });
    }
    S.redraw = () => { if (!S.fitted) { fit(); S.fitted = true; } redraw(); };
    panZoom(S, view, redraw, { min: 0.1, max: 12 });
    const T = tip(host);
    function hit(mx, my) { let best = null, bd = 9; for (const n of nodes) { const [x, y] = P(n); const d = Math.hypot(mx - x, my - y) - style.r(n); if (d < bd) { bd = d; best = n; } } return best; }
    host.addEventListener('mousemove', e => { const r = host.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top; const h = hit(mx, my); if (h !== hover) { hover = h; redraw(); } showTip(T, mx, my, h ? style.tip(h) : ''); });
    host.addEventListener('mouseleave', () => { hover = null; T.hidden = true; redraw(); });
    host.addEventListener('click', e => { if (S.lastDragMoved) { S.lastDragMoved = false; return; } const r = host.getBoundingClientRect(); const h = hit(e.clientX - r.left, e.clientY - r.top); if (h && style.click) style.click(h, e); });
    S.redraw(); return S;
  }

  // ---------------- (7) passage network ----------------
  const BOOKCOL = b => { const i = BOOKS ? BOOKS.books.findIndex(x => x.osis === b) : 0; const nt = i >= 39; const h = ((i * 47) % 360) / 360; const s = nt ? 0.55 : 0.5, l = nt ? 0.5 : 0.45;
    const f = (n, k = (n + h * 12) % 12) => l - s * Math.min(l, 1 - l) * Math.max(-1, Math.min(k - 3, 9 - k, 1)); return [f(0), f(8), f(4)]; };
  async function network(osis, opts) {
    await books(); opts = Object.assign({ hops: 2, votes: 10 }, LS('net') || {}, opts || {}); LS('net', { hops: opts.hops, votes: opts.votes });
    osis = osis || (window.S && S.sel) || 'John.3.16';
    const b = drawer('Passage network: cross references around ' + osis.replace(/\./g, ' ').replace(/ (\d+) (\d+)$/, ' $1:$2'));
    b.innerHTML = '<div class="vz-bar">Verse <input id="vz-nv" size="14" value="' + E(osis) + '" title="OSIS id, e.g. John.3.16 (or select a verse in the reader and reopen)"> <label>steps <select id="vz-hops">' + [1, 2, 3].map(h => '<option' + (h === opts.hops ? ' selected' : '') + '>' + h + '</option>').join('') + '</select></label> <label title="Only cross references with at least this many OpenBible.info votes">min votes <input id="vz-nvotes" type="number" min="0" value="' + opts.votes + '" style="width:52px"></label> <button type="button" id="vz-ngo">Show</button> <span class="dim small">Click a verse to centre on it; shift-click to open it in the reader.</span> <span id="vz-mode"></span></div><div id="vz-cv" class="vz-cv"></div><p class="dim small" id="vz-src-note"></p>';
    const d = await J('api/viz/xref-net?osis=' + encodeURIComponent(osis) + '&hops=' + opts.hops + '&min_votes=' + opts.votes);
    $('#vz-ngo').onclick = () => network($('#vz-nv').value.trim(), { hops: +$('#vz-hops').value, votes: +$('#vz-nvotes').value || 0 });
    if (d.error) { $('#vz-cv').innerHTML = '<p class="err">' + E(d.error) + ' (use an id like John.3.16)</p>'; return; }
    const host = $('#vz-cv'); const r = host.getBoundingClientRect();
    const nodes = d.nodes.map(n => Object.assign({}, n, n.id === osis ? { x: 0, y: 0, fixed: true } : {})); force(nodes, d.edges, r.width || 600, r.height || 400);
    const mx = Math.max(1, ...d.edges.map(e => e[2]));
    const lab = id => { const p = id.split('.'); const bk = BOOKS.books.find(x => x.osis === p[0]); return (bk ? bk.name : p[0]) + ' ' + p[1] + ':' + p[2]; };
    const S = netView(host, nodes, d.edges, {
      r: n => n.hop === 0 ? 8 : n.hop === 1 ? 5.5 : 3.8, nc: n => BOOKCOL(n.book).concat([n.hop === 0 ? 1 : 0.92]),
      ew: (e, hl) => (hl ? 1.5 : 0.6) + 2.4 * Math.sqrt(e[2] / mx), ec: (e, hl) => hl ? C(dark() ? '#ffffff' : '#000000', 0.85) : C(dark() ? '#8899aa' : '#556677', 0.25 + 0.4 * Math.sqrt(e[2] / mx)),
      showLabel: (n, k, hl) => hl || n.hop === 0 || (n.hop === 1 && k > 0.6) || k > 1.8, label: n => lab(n.id),
      tip: n => '<b>' + E(lab(n.id)) + '</b><br>' + (n.hop === 0 ? 'centre' : n.hop + ' step' + (n.hop > 1 ? 's' : '') + ' away') + '<div class="vz-vt" data-o="' + E(n.id) + '"></div>',
      click: (n, e) => { if (e.shiftKey) goRef(n.id); else network(n.id); } });
    $('#vz-mode').innerHTML = modeNote(S); $('#vz-src-note').textContent = d.source + ' ' + d.nodes.length + ' verses, ' + d.edges.length + ' links. Colour = book.';
    previewHook(S.host);
  }
  function previewHook(host) { // verse text in the tooltip, via the app's own preview endpoint (ESV rules applied there)
    const cache = {}; new MutationObserver(() => { const v = host.querySelector('.vz-tip:not([hidden]) .vz-vt'); if (!v || v.dataset.done) return; v.dataset.done = '1'; const o = v.dataset.o;
      const put = t => { v.textContent = t; }; if (cache[o]) return put(cache[o]); J('api/vtext?osis=' + encodeURIComponent(o)).then(r => { const it = (r.items || [])[0]; cache[o] = it ? (it.text || '').replace(/¶\s*/g, '').slice(0, 220) + ' (' + it.translation + ')' : ''; put(cache[o]); }).catch(() => {}); }).observe(host, { childList: true, subtree: true });
  }

  // ---------------- (10) people, places, events network ----------------
  const TYPECOL = { Person: '#3d7fd8', Place: '#2c9a5a', Event: '#d0602c', Group: '#9b4fd1' };
  async function people(id) {
    id = id || LS('people') || 'person:abraham'; LS('people', id);
    const b = drawer('People, places and events');
    b.innerHTML = '<div class="vz-bar">Person, place or event <input id="vz-pq" list="vz-pdl" size="22" placeholder="type a name"><datalist id="vz-pdl"></datalist> ' + Object.entries(TYPECOL).map(([t, c]) => '<span class="vz-key"><i style="background:' + c + '"></i>' + t + '</span>').join(' ') + ' <span class="dim small">Click to centre; shift-click for details. Dashed = confidence below 1.</span> <span id="vz-mode"></span></div><div id="vz-cv" class="vz-cv"></div><p class="dim small" id="vz-src-note"></p>';
    const q = $('#vz-pq'); let T0; q.oninput = () => { clearTimeout(T0); T0 = setTimeout(async () => { const r = await J('api/viz/entities?q=' + encodeURIComponent(q.value.trim())); $('#vz-pdl').innerHTML = r.items.map(x => '<option value="' + E(x.label + ' (' + x.type + ')') + '">').join(''); q._items = r.items; }, 200); };
    q.onchange = () => { const m = (q._items || []).find(x => x.label + ' (' + x.type + ')' === q.value); if (m) people(m.id); };
    const d = await J('api/viz/entity-net?id=' + encodeURIComponent(id)); if (d.error) { $('#vz-cv').innerHTML = '<p class="err">' + E(d.error) + '</p>'; return; }
    const host = $('#vz-cv'), r = host.getBoundingClientRect();
    const nodes = d.nodes.map(n => Object.assign({}, n, n.id === id ? { x: 0, y: 0, fixed: true } : {})); const edges = d.edges.map(e => [e.a, e.z, 1, e]);
    force(nodes, edges, r.width || 600, r.height || 400);
    const S = netView(host, nodes, edges, {
      r: n => n.id === id ? 9 : n.ring === 1 ? 6 : 4.5, nc: n => C(TYPECOL[n.type] || '#888', n.ring === 2 ? 0.75 : 1),
      ew: (e, hl) => hl ? 2 : 1.1, ec: (e, hl) => hl ? C(dark() ? '#ffffff' : '#000000', 0.85) : C(dark() ? '#8899aa' : '#667788', 0.45), dash: e => e[3].confidence != null && e[3].confidence < 1,
      showLabel: (n, k, hl) => hl || n.ring <= 1 || k > 1.6, label: n => n.label + (n.uncertain ? ' ?' : ''),
      tip: n => '<b>' + E(n.label) + '</b> <span class="dim">' + n.type + '</span><br>' + edges.filter(e => e[0] === n.id || e[1] === n.id).slice(0, 6).map(e => E(e[3].rel.replace(/_/g, ' ')) + ' <span class="dim">(' + E(e[3].source) + ', conf ' + e[3].confidence + ')</span>').join('<br>'),
      click: (n, e) => { if (e.shiftKey) J('api/ontology/object?id=' + encodeURIComponent(n.id)).then(o => window.showEntity && showEntity(o)); else people(n.id); } });
    $('#vz-mode').innerHTML = modeNote(S); $('#vz-src-note').textContent = d.source;
  }

  // ---------------- (2) family lineage graph ----------------
  async function family(id, opts) {
    id = id || LS('family') || 'person:abraham'; LS('family', id); opts = Object.assign({ up: 2, down: 3, path: '' }, LS('famopts') || {}, opts || {}); LS('famopts', { up: opts.up, down: opts.down });
    const b = drawer('Family tree');
    b.innerHTML = '<div class="vz-bar">Person <input id="vz-fq" list="vz-fdl" size="18" placeholder="type a name"><datalist id="vz-fdl"></datalist> <label>generations up <select id="vz-up">' + [0, 1, 2, 3, 5, 8].map(v => '<option' + (v === opts.up ? ' selected' : '') + '>' + v + '</option>').join('') + '</select></label> <label>down <select id="vz-down">' + [0, 1, 2, 3, 5, 8, 12].map(v => '<option' + (v === opts.down ? ' selected' : '') + '>' + v + '</option>').join('') + '</select></label> <label title="Show the line of descent from this person to another">line to <input id="vz-fz" list="vz-fdl" size="14" placeholder="e.g. David" value="' + E(opts.pathLabel || '') + '"></label> <button type="button" id="vz-flist" title="The simple list view (parents, spouses, siblings, children)">List view</button> <span id="vz-mode"></span></div><div id="vz-cv" class="vz-cv vz-tall"></div><p class="dim small" id="vz-src-note"></p>';
    const look = inp => { let T0; inp.oninput = () => { clearTimeout(T0); T0 = setTimeout(async () => { const r = await J('api/persons?q=' + encodeURIComponent(inp.value.trim())); $('#vz-fdl').innerHTML = r.items.map(x => '<option value="' + E(x.label) + '">').join(''); inp._items = r.items; }, 200); }; };
    const fq = $('#vz-fq'), fz = $('#vz-fz'); look(fq); look(fz);
    fq.onchange = () => { const m = (fq._items || []).find(x => x.label === fq.value); if (m) family(m.id, { path: '' }); };
    fz.onchange = () => { const m = (fz._items || []).find(x => x.label === fz.value); if (m) family(id, { path: m.id, pathLabel: m.label }); };
    $('#vz-up').onchange = e => family(id, { up: +e.target.value }); $('#vz-down').onchange = e => family(id, { down: +e.target.value });
    $('#vz-flist').onclick = () => window.BEExplore && BEExplore.family(id);
    let d;
    if (opts.path) {
      const pth = await J('api/viz/lineage-path?a=' + encodeURIComponent(id) + '&z=' + encodeURIComponent(opts.path));
      if (!pth.path || !pth.path.length) { $('#vz-cv').innerHTML = '<p class="dim">No parent–child line was found between these two people in the data.</p>'; return; }
      const parts = await Promise.all(pth.path.map(p => J('api/viz/lineage?id=' + encodeURIComponent(p) + '&up=0&down=0')));
      const people = [], links = [], seen = new Set();
      parts.forEach((L, i) => { (L.people || []).forEach(p => { if (!seen.has(p.id)) { seen.add(p.id); people.push(Object.assign(p, { gen: i, onPath: pth.path.includes(p.id) })); } }); (L.links || []).forEach(l => links.push(l)); });
      for (let i = 1; i < pth.path.length; i++) if (!links.some(l => l.rel === 'parent_of' && ((l.a === pth.path[i - 1] && l.z === pth.path[i]) || (l.z === pth.path[i - 1] && l.a === pth.path[i])))) links.push({ a: pth.path[i - 1], z: pth.path[i], rel: 'parent_of', confidence: 1 });
      d = { people, links, source: 'Line of descent found by following parent links in Theographic Bible Metadata (CC BY-SA 4.0). Spouses shown beside each person. ' + (pth.path.length) + ' generations.' };
    } else d = await J('api/viz/lineage?id=' + encodeURIComponent(id) + '&up=' + opts.up + '&down=' + opts.down);
    if (d.error) { $('#vz-cv').innerHTML = '<p class="err">' + E(d.error) + '</p>'; return; }
    // layout: rows by generation; order by parents' mean position, spouses next to partner
    const byId = new Map(d.people.map(p => [p.id, p])); const gens = [...new Set(d.people.map(p => p.gen))].sort((a, b) => a - b);
    const parentsOf = new Map(), spouseOf = new Map();
    d.links.forEach(l => { if (l.rel === 'parent_of') { if (!parentsOf.has(l.z)) parentsOf.set(l.z, []); parentsOf.get(l.z).push(l.a); } else if (l.rel === 'spouse_of') { [l.a, l.z].forEach((x, i) => { if (!spouseOf.has(x)) spouseOf.set(x, []); spouseOf.get(x).push(i ? l.a : l.z); }); } });
    const cv0 = document.createElement('canvas').getContext('2d'); cv0.font = '12px sans-serif';
    const gap = 22, rowH = 92; const pos = new Map();
    gens.forEach(g => {
      let row = d.people.filter(p => p.gen === g);
      row.forEach(p => { const ps = (parentsOf.get(p.id) || []).filter(x => pos.has(x)); p._k = ps.length ? ps.reduce((s, x) => s + pos.get(x).x, 0) / ps.length : (p.id === id ? 0 : 1e6 + row.indexOf(p)); });
      row.sort((a, b) => a._k - b._k);
      const out = []; const placed = new Set();
      row.forEach(p => { if (placed.has(p.id)) return; out.push(p); placed.add(p.id); (spouseOf.get(p.id) || []).forEach(s => { const sp = byId.get(s); if (sp && sp.gen === g && !placed.has(s)) { out.push(sp); placed.add(s); } }); });
      let x = 0; out.forEach(p => { const w = Math.min(180, cv0.measureText(p.label).width + 16); pos.set(p.id, { x: x + w / 2, y: g * rowH, w }); x += w + gap; });
      const off = x / 2; out.forEach(p => { pos.get(p.id).x -= off; });
    });
    // centre rows on their parents again (one pass) for a tidier tree
    const host = $('#vz-cv'); const S = surface(host), view = { k: 1, tx: 0, ty: 0 }; let hover = null;
    const P = p => { const q = pos.get(p.id); return [q.x * view.k + view.tx, q.y * view.k + view.ty]; };
    function fit() { const xs = [...pos.values()]; const x0 = Math.min(...xs.map(q => q.x - q.w / 2)), x1 = Math.max(...xs.map(q => q.x + q.w / 2)), y0 = Math.min(...xs.map(q => q.y)), y1 = Math.max(...xs.map(q => q.y)); view.k = Math.max(0.8, Math.min(1.2, (S.W - 40) / Math.max(1, x1 - x0), (S.H - 70) / Math.max(1, y1 - y0 + 40))); const c = byId.get(id) && pos.get(id); view.tx = S.W / 2 - ((c && !opts.path && view.k * (x1 - x0) > S.W) ? c.x : (x0 + x1) / 2) * view.k; view.ty = 40 - y0 * view.k; }
    const unc = l => (l.confidence != null && l.confidence < 1);
    function redraw() {
      const lines = [], pts = [], k = view.k, dk = dark(); const lc = C(dk ? '#9fb0c0' : '#5a6b7c', 0.8), sc = C('#c9a227', 0.95);
      d.links.forEach(l => { const a = byId.get(l.a), z = byId.get(l.z); if (!a || !z || !pos.has(a.id) || !pos.has(z.id)) return; const [x0, y0] = P(a), [x1, y1] = P(z); const dash = unc(l) || a.uncertain || z.uncertain;
        const hl = hover && (hover === a || hover === z); const col = hl ? C(dk ? '#ffffff' : '#000000', 0.9) : (l.rel === 'spouse_of' ? sc : lc);
        if (l.rel === 'spouse_of') lines.push([x0, y0, x1, y1, 2.5 * Math.min(1, k + 0.3), col, dash]);
        else { const my = (y0 + y1) / 2; lines.push([x0, y0 + 12 * k, x0, my, 1.5, col, dash], [x0, my, x1, my, 1.5, col, dash], [x1, my, x1, y1 - 12 * k, 1.5, col, dash]); } });
      d.people.forEach(p => { if (!pos.has(p.id)) return; const [x, y] = P(p); pts.push([x, y, (p.id === id ? 9 : 6) * Math.min(1.2, k + 0.2), C(p.id === id ? '#c0392b' : p.onPath ? '#8e44ad' : (p.gender === 'Female' ? '#d0587e' : '#3d7fd8'), p === hover ? 1 : 0.9)]); });
      S.ondraw = g => { g.font = Math.round(Math.max(12, Math.min(13, 12 * k))) + 'px sans-serif'; g.textAlign = 'center'; g.textBaseline = 'top';
        d.people.forEach(p => { if (!pos.has(p.id)) return; const [x, y] = P(p); if (x < -100 || x > S.W + 100 || y < -30 || y > S.H + 30) return; const s = p.label + (p.uncertain ? ' ?' : ''); g.lineWidth = 3; g.strokeStyle = dk ? 'rgba(20,20,24,.9)' : 'rgba(255,255,255,.95)'; g.strokeText(s, x, y + 10 * Math.min(1.2, k + 0.2)); g.fillStyle = p.id === id ? (dk ? '#ff8a7a' : '#a52a1a') : txt(); g.fillText(s, x, y + 10 * Math.min(1.2, k + 0.2)); });
        g.textAlign = 'left'; g.textBaseline = 'alphabetic'; g.font = '12px sans-serif'; g.fillStyle = dim(); g.fillText('gold = married · dashed or "?" = uncertain in the source · click a name to centre, shift-click for details', 8, S.H - 8); };
      S.draw({ lines, points: pts });
    }
    S.redraw = () => { if (!S.fitted) { fit(); S.fitted = true; } redraw(); };
    panZoom(S, view, redraw, { min: 0.1, max: 4 }); const T = tip(host);
    function hit(mx, my) { let best = null, bd = 14; d.people.forEach(p => { if (!pos.has(p.id)) return; const [x, y] = P(p); const dd = Math.hypot(mx - x, (my - y - 10) * 0.6); if (dd < bd) { bd = dd; best = p; } }); return best; }
    host.addEventListener('mousemove', e => { const r = host.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top; const h = hit(mx, my); if (h !== hover) { hover = h; redraw(); }
      showTip(T, mx, my, h ? '<b>' + E(h.label) + '</b>' + (h.birth || h.death ? ' <span class="dim">' + E([h.birth, h.death].filter(Boolean).join(' – ')) + ' (Theographic, one reconstruction)</span>' : '') + (h.uncertain ? '<br>identification uncertain in the source' : '') + '<br>' + d.links.filter(l => (l.a === h.id || l.z === h.id) && unc(l)).map(l => 'link confidence ' + l.confidence + (l.note ? ' — ' + E(l.note) : '')).slice(0, 3).join('<br>') : ''); });
    host.addEventListener('mouseleave', () => { hover = null; T.hidden = true; redraw(); });
    host.addEventListener('click', e => { if (S.lastDragMoved) { S.lastDragMoved = false; return; } const r = host.getBoundingClientRect(); const h = hit(e.clientX - r.left, e.clientY - r.top); if (!h) return; if (e.shiftKey) J('api/ontology/object?id=' + encodeURIComponent(h.id)).then(o => window.showEntity && showEntity(o)); else family(h.id, { path: '' }); });
    S.redraw(); $('#vz-mode').innerHTML = modeNote(S); $('#vz-src-note').textContent = d.source + (d.truncated ? ' (Large family: the first 400 people are shown; lower the generations.)' : '');
  }

  // ---------------- (3) timeline redraw ----------------
  let TL = null;
  const ERAS = [[-5000, -2100, 'Primeval'], [-2100, -1500, 'Patriarchs'], [-1500, -1050, 'Exodus, conquest, judges'], [-1050, -930, 'United kingdom'], [-930, -586, 'Divided kingdom'], [-586, -400, 'Exile and return'], [-400, -5, 'Between the testaments'], [-5, 35, 'Life of Jesus'], [35, 100, 'Early church']];
  const ERACOL = ['#8d6e63', '#c9a227', '#d0602c', '#2c9a5a', '#3d7fd8', '#7f8c8d', '#9b4fd1', '#c0392b', '#16a085'];
  const yl = y => y < 0 ? (-y) + ' BC' : 'AD ' + (y || 1);
  async function timeline() {
    const b = drawer('Timeline'); if (!TL) { b.innerHTML = '<p class="wait">Loading…</p>'; TL = await J('api/timeline'); }
    let saved = null; try { saved = JSON.parse(localStorage.getItem('be.timeline') || 'null'); } catch (e) {}   // shared with the classic view and the map filter (BE-29)
    const st = Object.assign({ era: '', book: '', person: '', x0: -2200, x1: 100 }, saved || {});
    const saveSt = () => { try { localStorage.setItem('be.timeline', JSON.stringify({ era: st.era, book: st.book, person: st.person, x0: Math.round(st.x0), x1: Math.round(st.x1) })); } catch (e) {} };
    const bks = [...new Set(TL.items.map(i => i.book).filter(Boolean))];
    b.innerHTML = '<div class="vz-bar">Period <select id="tl2-era"><option value="">All</option>' + ERAS.map(e => '<option' + (st.era === e[2] ? ' selected' : '') + '>' + e[2] + '</option>').join('') + '</select> Book <select id="tl2-book"><option value="">All</option>' + bks.map(k => '<option' + (st.book === k ? ' selected' : '') + '>' + k + '</option>').join('') + '</select> Person <input id="tl2-person" size="12" placeholder="name" value="' + E(st.person) + '"> <button type="button" id="tl2-in" title="Zoom in">+</button><button type="button" id="tl2-out" title="Zoom out">−</button> <button type="button" id="tl2-classic" title="The previous list-style timeline">Classic view</button> <span class="dim small">Scroll to zoom, drag to pan, click an event.</span> <span id="vz-mode"></span></div><div id="tl-view" class="vz-cv vz-tl"></div><div id="tl2-det" class="small vz-det"></div><p class="dim small">' + E(TL.source) + ' Bars are ranges for openly debated dates. Events that do not fit are counted in the strip at the bottom; zoom in to see them.</p>';
    const S = surface($('#tl-view')); $('#vz-mode').innerHTML = modeNote(S);
    let rects = [], hover = null, anim = 0;
    const items = () => TL.items.filter(i => (!st.era || ERAS.some(e => e[2] === st.era && i.year >= e[0] && i.year < e[1])) && (!st.book || i.book === st.book) && (!st.person || i.people.some(p => p[1].toLowerCase().includes(st.person.toLowerCase()))));
    function redraw() {
      saveSt(); const W = S.W, H = S.H, sx = y => (y - st.x0) / (st.x1 - st.x0) * W; const top = 44, laneH = 17, maxL = Math.max(3, Math.floor((H - top - 34) / laneH));
      const lines = [], pts = [], labels = []; rects = []; const dk = dark();
      ERAS.forEach((e, i) => { const a = Math.max(0, sx(e[0])), z = Math.min(W, sx(e[1])); if (z > a) lines.push([a, 9, z, 9, 14, C(ERACOL[i], dk ? 0.55 : 0.35)]); });
      const span = st.x1 - st.x0, step = [1, 5, 10, 25, 50, 100, 250, 500, 1000].find(s => span / s < Math.max(6, W / 110)) || 1000; const ticks = [];
      for (let y = Math.ceil(st.x0 / step) * step; y <= st.x1; y += step) { const x = sx(y); lines.push([x, 20, x, H - 22, 1, C(dk ? '#ffffff' : '#000000', 0.07)]); ticks.push([x, yl(y)]); }
      const g = S.lab; g.font = '12px sans-serif'; const lanes = new Array(maxL).fill(-1e9); const hist = new Float32Array(Math.ceil(W / 4) + 1); let hidden = 0;
      items().filter(i => (i.to || i.year) >= st.x0 && (i.from || i.year) <= st.x1).forEach(i => {
        const x = sx(i.from || i.year), w = i.from ? Math.max(4, sx(i.to) - sx(i.from)) : 0, tw = g.measureText(i.label).width + 12; const hc = Math.max(0, Math.min(hist.length - 1, Math.floor(x / 4))); hist[hc]++;
        const L = lanes.findIndex(e => e < x), full = true; if (L < 0) { hidden++; return; } lanes[L] = x + Math.max(w, tw) + 4;
        const y = top + L * laneH; const col = i.debated ? C('#b04ad0', 0.95) : C(ERACOL[Math.max(0, ERAS.findIndex(e => i.year >= e[0] && i.year < e[1]))] || '#3d7fd8', 0.95);
        if (i.from) lines.push([x, y, x + w, y, 6, C('#c9a227', 0.85)]); else pts.push([x, y, i === hover ? 5.5 : 4, col]);
        if (full) labels.push([x + (i.from ? 2 : 7), y, i.label, i]);
        rects.push([x - 5, y - 8, (full ? Math.max(w, tw) : Math.max(w, 10)) + 5, 16, i]);
      });
      const hmax = Math.max(1, ...hist); for (let k = 0; k < hist.length; k++) if (hist[k]) lines.push([k * 4 + 2, H - 4, k * 4 + 2, H - 4 - 14 * hist[k] / hmax, 3, C(dk ? '#9fb0c0' : '#5a6b7c', 0.6)]);
      S.ondraw = g => { g.font = '12px sans-serif'; g.textBaseline = 'middle'; g.fillStyle = txt();
        ERAS.forEach(e => { const a = Math.max(0, sx(e[0])), z = Math.min(W, sx(e[1])); const t = e[2]; if (z - a > g.measureText(t).width + 6) g.fillText(t, a + 3, 9); });
        g.fillStyle = dim(); ticks.forEach(([x, t]) => g.fillText(t, x + 2, 28)); g.fillStyle = txt();
        labels.forEach(([x, y, t, i]) => { g.fillStyle = i === hover ? (dk ? '#fff' : '#000') : txt(); g.fillText(t.length > 40 ? t.slice(0, 38) + '…' : t, x, y); });
        g.fillStyle = dim(); g.fillText('density' + (hidden ? ' · ' + hidden + ' more events here, zoom in' : ''), 4, H - 26); };
      S.draw({ lines, points: pts });
    }
    S.redraw = redraw;
    function zoomTo(nx0, nx1) { if (nx1 - nx0 < 4 || nx1 - nx0 > 7000) return; const a0 = st.x0, a1 = st.x1, t0 = performance.now(); cancelAnimationFrame(anim);
      const stepf = t => { const p = Math.min(1, (t - t0) / 180), e = 1 - Math.pow(1 - p, 3); st.x0 = a0 + (nx0 - a0) * e; st.x1 = a1 + (nx1 - a1) * e; redraw(); if (p < 1 && !S.released) anim = requestAnimationFrame(stepf); else { st.x0 = Math.round(nx0); st.x1 = Math.round(nx1); redraw(); } }; anim = requestAnimationFrame(stepf); }
    function zoom(f, cx) { const y = st.x0 + (cx / S.W) * (st.x1 - st.x0); zoomTo(y - (y - st.x0) * f, y + (st.x1 - y) * f); }
    const host = S.host; host.addEventListener('wheel', e => { e.preventDefault(); const r = host.getBoundingClientRect(); const y = st.x0 + ((e.clientX - r.left) / S.W) * (st.x1 - st.x0), f = e.deltaY > 0 ? 1.25 : 0.8; const n0 = y - (y - st.x0) * f, n1 = y + (st.x1 - y) * f; if (n1 - n0 < 4 || n1 - n0 > 7000) return; st.x0 = n0; st.x1 = n1; redraw(); }, { passive: false });
    let drag = null; host.addEventListener('pointerdown', e => { drag = { x: e.clientX, a: st.x0, b: st.x1, moved: false }; });
    window.addEventListener('pointermove', e => { if (!drag || S.released) return; const dd = (e.clientX - drag.x) / S.W * (drag.b - drag.a); if (Math.abs(e.clientX - drag.x) > 3) drag.moved = true; st.x0 = drag.a - dd; st.x1 = drag.b - dd; redraw(); });
    window.addEventListener('pointerup', () => { if (drag) S.lastDragMoved = drag.moved; drag = null; });
    const T = tip(host); const hit = (mx, my) => { const r = rects.find(q => mx >= q[0] && mx <= q[0] + q[2] && my >= q[1] && my <= q[1] + q[3]); return r ? r[4] : null; };
    host.addEventListener('mousemove', e => { const r = host.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top; const h = hit(mx, my); if (h !== hover) { hover = h; redraw(); } showTip(T, mx, my, h ? '<b>' + E(h.label) + '</b><br>' + (h.from ? 'debated: ' + yl(h.from) + ' to ' + yl(h.to) : yl(h.year)) + '<br><span class="dim">' + E(h.note) + '</span>' : ''); });
    host.addEventListener('mouseleave', () => { hover = null; T.hidden = true; redraw(); });
    host.addEventListener('click', e => { if (S.lastDragMoved) { S.lastDragMoved = false; return; } const r = host.getBoundingClientRect(); const i = hit(e.clientX - r.left, e.clientY - r.top); if (!i) return;
      $('#tl2-det').innerHTML = '<b>' + E(i.label) + '</b> — ' + (i.from ? 'debated: ' + yl(i.from) + ' to ' + yl(i.to) : yl(i.year)) + ' · <span class="dim">' + E(i.note) + '</span>' + (i.views ? '<ul>' + i.views.map(v => '<li><b>' + E(v.date) + '</b>: ' + E(v.view) + ' ' + v.refs.map(rr => '<a href="#" data-o="' + rr + '">' + E(rr) + '</a>').join(' ') + '</li>').join('') + '</ul>' : '') +
        '<div>' + (i.ref ? '<a href="#" data-o="' + E(i.ref) + '">Open passage ' + E(i.ref) + '</a> · ' : '') + '<a href="#" data-ent="' + E(i.id) + '">Event details</a>' + (i.people.length ? ' · People: ' + i.people.map(p => '<a href="#" data-ent="' + E(p[0]) + '">' + E(p[1]) + '</a>').join(', ') : '') + (window.BEMapFilter ? '' : '') + '</div>'; });
    $('#tl2-det').onclick = e => { const a = e.target.closest('a[data-o]'); if (a) { e.preventDefault(); goRef(a.dataset.o); return; } const en = e.target.closest('a[data-ent]'); if (en) { e.preventDefault(); J('api/ontology/object?id=' + encodeURIComponent(en.dataset.ent)).then(o => window.showEntity && showEntity(o)); } };
    $('#tl2-in').onclick = () => zoom(0.7, S.W / 2); $('#tl2-out').onclick = () => zoom(1.4, S.W / 2);
    $('#tl2-era').onchange = e => { st.era = e.target.value; const Er = ERAS.find(x => x[2] === st.era); if (Er) zoomTo(Er[0] - 20, Er[1] + 20); else redraw(); };
    $('#tl2-book').onchange = e => { st.book = e.target.value; redraw(); }; $('#tl2-person').oninput = e => { st.person = e.target.value.trim(); redraw(); };
    $('#tl2-classic').onclick = () => window.BEExplore && BEExplore.timeline();
    redraw();
  }

  // ---------------- (5)+(12) heatmaps ----------------
  async function heatmap(opts) {
    await books(); const st = Object.assign({ kind: 'word', q: 'G26', q2: '', theme: 'theme:covenant', topic: '', topicLabel: '' }, LS('heat') || {}, opts || {}); LS('heat', st);
    const b = drawer('Heatmap across the Bible');
    b.innerHTML = '<div class="vz-bar"><select id="hm-kind"><option value="word"' + (st.kind === 'word' ? ' selected' : '') + '>Hebrew/Greek word</option><option value="theme"' + (st.kind === 'theme' ? ' selected' : '') + '>Theme</option><option value="topic"' + (st.kind === 'topic' ? ' selected' : '') + '>Nave / Torrey topic</option></select> <span id="hm-in"></span> <span class="dim small">Each cell is a chapter; click to open it.</span></div><div id="hm-out"></div><p class="dim small" id="hm-src"></p>';
    const inp = $('#hm-in');
    if (st.kind === 'word') inp.innerHTML = '<input id="hm-q" size="14" value="' + E(st.q) + '" title="Strong\'s number (G26, H2617), a Hebrew/Greek lemma, or an English gloss"> compare with <input id="hm-q2" size="12" value="' + E(st.q2) + '" placeholder="optional, e.g. G5368"> <button type="button" id="hm-go">Show</button>';
    else if (st.kind === 'theme') { const t = await J('api/viz/themes'); inp.innerHTML = '<select id="hm-theme">' + t.items.map(x => '<option value="' + x.id + '"' + (x.id === st.theme ? ' selected' : '') + '>' + E(x.label) + '</option>').join('') + '</select>'; }
    else inp.innerHTML = '<input id="hm-tq" list="hm-tdl" size="22" placeholder="topic, e.g. Faith" value="' + E(st.topicLabel) + '"><datalist id="hm-tdl"></datalist>';
    b.onchange = e => { const t = e.target; if (t.id === 'hm-kind') heatmap({ kind: t.value }); else if (t.id === 'hm-theme') heatmap({ theme: t.value }); else if (t.id === 'hm-tq') { const m = (t._items || []).find(x => x.title + ' (' + x.source_id + ')' === t.value); if (m) heatmap({ topic: m.id, topicLabel: t.value }); } };
    const go = $('#hm-go'); if (go) { go.onclick = () => heatmap({ q: $('#hm-q').value.trim(), q2: $('#hm-q2').value.trim() }); [$('#hm-q'), $('#hm-q2')].forEach(x => x.onkeydown = e => { if (e.key === 'Enter') go.click(); }); }
    const tq = $('#hm-tq'); if (tq) { let T0; tq.oninput = () => { clearTimeout(T0); T0 = setTimeout(async () => { const r = await J('api/viz/topics?q=' + encodeURIComponent(tq.value.trim())); $('#hm-tdl').innerHTML = r.items.map(x => '<option value="' + E(x.title + ' (' + x.source_id + ')') + '">').join(''); tq._items = r.items; }, 200); }; }
    let sets = [];
    if (st.kind === 'word') { if (st.q) sets.push(await J('api/viz/word-heat?q=' + encodeURIComponent(st.q))); if (st.q2) sets.push(await J('api/viz/word-heat?q=' + encodeURIComponent(st.q2))); }
    else if (st.kind === 'theme') sets.push(await J('api/viz/theme-heat?id=' + encodeURIComponent(st.theme)));
    else if (st.topic) sets.push(await J('api/viz/topic-heat?id=' + encodeURIComponent(st.topic)));
    const out = $('#hm-out'); if (!out) return; out.innerHTML = '';
    if (!sets.length) { out.innerHTML = '<p class="dim">Choose a topic.</p>'; return; }
    sets.forEach((d, si) => {
      const box = document.createElement('div'); box.className = 'hm-box'; out.appendChild(box);
      if (d.error) { box.innerHTML = '<p class="err">' + E(d.error) + '</p>'; return; }
      const title = st.kind === 'word' ? (d.strong + (d.lemma ? ' ' + d.lemma.lemma + ' (' + d.lemma.translit + ', “' + d.lemma.gloss + '”)' : '') + ' · ' + d.occurrences + ' occurrences') : st.kind === 'theme' ? (d.label + ' · ' + d.verses + ' tagged verses') : (d.title + ' · ' + d.refs + ' verse references');
      box.innerHTML = '<div class="hm-title"><b>' + E(title) + '</b></div><canvas class="hm-cv"></canvas>'; const cv = box.querySelector('canvas');
      const cnt = new Map(d.cells.map(([i, c]) => [i, c])); const mx = Math.max(1, ...d.cells.map(c => c[1])); const hue = si ? '#c0392b' : '#2a6fc9';
      function draw() { const W = Math.max(300, box.clientWidth - 4); const labW = 120, maxCh = 150, cw = Math.max(2, (W - labW - 4) / maxCh), ch = 16, H = BOOKS.books.length * ch + 4, dpr = Math.min(2, devicePixelRatio || 1);
        cv.width = W * dpr; cv.height = H * dpr; cv.style.width = W + 'px'; cv.style.height = H + 'px'; const g = cv.getContext('2d'); g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, W, H); g.font = '12px sans-serif'; g.textBaseline = 'middle';
        const dk = dark(), [r, gg, bb] = hex(hue).map(v => Math.round(v * 255));
        BOOKS.books.forEach((bk, bi) => { const y = bi * ch + 2; g.fillStyle = dk ? '#bbb' : '#444'; g.fillText(bk.name, 2, y + ch / 2);
        });
        let bi = -1, last = ''; BOOKS.chapters.forEach((c, i) => { if (c[0] !== last) { bi++; last = c[0]; } const y = bi * ch + 2, x = labW + (c[1] - 1) * cw; const v = cnt.get(i) || 0;
          g.fillStyle = v ? 'rgba(' + r + ',' + gg + ',' + bb + ',' + (0.3 + 0.7 * Math.sqrt(v / mx)).toFixed(3) + ')' : (dk ? 'rgba(255,255,255,.05)' : 'rgba(0,0,0,.05)'); g.fillRect(x, y, Math.max(1, cw - 0.6), ch - 1.5); });
        cv._geo = { labW, cw, ch }; }
      draw(); new ResizeObserver(() => { if (cv.isConnected) draw(); }).observe(box);
      const T = tip(box);
      const at = e => { const r = cv.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top, G = cv._geo; const bi = Math.floor((y - 2) / G.ch), chn = Math.floor((x - G.labW) / G.cw) + 1; const bk = BOOKS.books[bi]; if (!bk || chn < 1 || chn > bk.chapters) return null; const i = BOOKS.chapters.findIndex(c => c[0] === bk.osis && c[1] === chn); return { bk, chn, i, x, y }; };
      cv.addEventListener('mousemove', e => { const h = at(e); showTip(T, h ? h.x : 0, h ? h.y + 22 : 0, h ? '<b>' + E(h.bk.name + ' ' + h.chn) + '</b>: ' + (cnt.get(h.i) || 0) : ''); });
      cv.addEventListener('mouseleave', () => T.hidden = true);
      cv.addEventListener('click', e => { const h = at(e); if (h) goChapter(h.bk.osis, h.chn); });
      $('#hm-src').textContent = d.source;
    });
  }

  // ---------------- menu entries ----------------
  function addMenu() {
    const pop = $('#menu-tools .bemenu-pop'); if (!pop || $('#vz-sec')) return false;
    const sec = document.createElement('div'); sec.className = 'bemenu-sec'; sec.id = 'vz-sec'; sec.dataset.h = 'Graphs';
    sec.innerHTML = '<div class="mlab">Graphs</div><button type="button" id="vz-arcs-btn" title="Arc diagram of all cross references across the Bible (graphics card)">Cross-reference arcs</button><button type="button" id="vz-links-btn" title="Old Testament quotations, fulfilments and parallels as arcs">Quotations &amp; fulfilments</button><button type="button" id="vz-net-btn" title="Network of cross references around the selected verse">Passage network</button><button type="button" id="vz-ppl-btn" title="People, places and events linked to a person, place or event">People &amp; places</button><button type="button" id="vz-heat-btn" title="Where a word, theme or topic appears, chapter by chapter">Heatmaps</button>';
    pop.appendChild(sec);
    $('#vz-arcs-btn').onclick = () => arcs({ src: 'xref' }); $('#vz-links-btn').onclick = () => arcs({ src: 'links' }); $('#vz-net-btn').onclick = () => network(window.S && S.sel); $('#vz-ppl-btn').onclick = () => people(); $('#vz-heat-btn').onclick = () => heatmap();
    return true;
  }
  function wire() {
    addMenu();
    const tl = $('#tl-btn'); if (tl && !tl.dataset.vz) { tl.dataset.vz = '1'; tl.onclick = () => timeline(); tl.title = 'Timeline of events (graphics card; Classic view inside)'; }
    const fg = $('#fg-btn'); if (fg && !fg.dataset.vz) { fg.dataset.vz = '1'; fg.onclick = () => family(); fg.title = 'Family tree graph (List view inside)'; }
    // concordance: heatmap button
    const conc = document.querySelector('#words-body .conc'); if (conc && !conc.querySelector('.vz-heat-c')) { const s = conc.querySelector('b'); if (s) { const bt = document.createElement('button'); bt.type = 'button'; bt.className = 'vz-heat-c'; bt.textContent = 'Heatmap'; bt.title = 'Show where this word occurs, chapter by chapter'; bt.onclick = () => heatmap({ kind: 'word', q: s.textContent.trim(), q2: '' }); s.after(' ', bt); } }
  }
  const _load = load; load = async function () { await _load(); wire(); };
  function start() { wire(); const wb = $('#words-body'); if (wb) new MutationObserver(() => wire()).observe(wb, { childList: true, subtree: false }); setTimeout(wire, 1500); }
  if (document.readyState === 'complete') start(); else window.addEventListener('load', start);
  window.BEViz = { arcs, network, people, family, timeline, heatmap, surface, active: () => [...active].map(s => s.mode), sweep, set force2d(v) { forced2d = !!v; } };
})();
