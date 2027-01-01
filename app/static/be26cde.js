// BE-26c/d/e: one search across everything, interactive timeline, family graph. Reads app APIs only.
(function () {
  const LS = (k, v) => { try { if (v === undefined) return JSON.parse(localStorage.getItem('be.' + k) || 'null'); localStorage.setItem('be.' + k, JSON.stringify(v)); } catch (e) { return null; } };
  function drawer(title) { $('#drawer').hidden = false; $('#drawer').classList.add('wide'); $('#drawer-title').textContent = title; return $('#drawer-body'); }
  function goRef(osis) { $('#drawer').hidden = true; S.ref = label(osis).replace(/:\d+$/, ''); S.sel = osis; load(); }
  const REFTYPE = { nave: 'Topical', torrey: 'Topical', easton: 'Dictionary', smith: 'Dictionary', hitchcock: 'Dictionary', amtract: 'Dictionary', isbe: 'Encyclopedia', schaffd: 'Encyclopedia', cathen: 'Encyclopedia', tyndale: 'Dictionary' };
  // ---- (c) search everything
  async function searchAll(q) {
    const st = Object.assign({ q: '', bible: true, notes: true, comm: true, articles: true, Dictionary: true, Encyclopedia: true, Topical: true }, LS('searchall') || {}); if (q !== undefined) st.q = q; LS('searchall', st);
    const b = drawer('Search everything');
    const F = [['bible', 'Bible'], ['notes', 'Study notes'], ['comm', 'Commentaries'], ['articles', 'Articles'], ['Dictionary', 'Dictionaries'], ['Encyclopedia', 'Encyclopedias'], ['Topical', 'Topical indexes']];
    b.innerHTML = '<div class="sa-bar"><input type="search" id="sa-q" placeholder="Search the Bible, notes, dictionaries, encyclopedias…" value="' + esc(st.q) + '"> <button type="button" id="sa-go">Search</button> ' + F.map(([k, l]) => '<label><input type="checkbox" data-f="' + k + '"' + (st[k] ? ' checked' : '') + '> ' + l + '</label>').join(' ') + '</div><div id="sa-res"></div>';
    const run = () => searchAll($('#sa-q').value.trim());
    $('#sa-go').onclick = run; $('#sa-q').onkeydown = e => { if (e.key === 'Enter') run(); };
    b.onchange = e => { const f = e.target.dataset.f; if (f) { st[f] = e.target.checked; LS('searchall', st); searchAll(st.q); } };
    b.onclick = e => { const a = e.target.closest('a[data-o]'); if (a) { e.preventDefault(); goRef(a.dataset.o); return; } const r = e.target.closest('a[data-entry]'); if (r) { e.preventDefault(); BERef.openEntry(+r.dataset.entry); return; } const ar = e.target.closest('a[data-art]'); if (ar && window.openArticle) { e.preventDefault(); openArticle(ar.dataset.art); } };
    if (!st.q) return;
    $('#sa-res').innerHTML = '<p class="wait">Searching…</p>';
    const safe = p => p.catch(() => null); const qq = encodeURIComponent(st.q);
    const cmp = st.comm ? safe(api('commentary/search?q=' + qq)) : null;
    const [bi, nt, ar, rf] = await Promise.all([st.bible ? safe(api('search?q=' + qq)) : null, st.notes ? safe(api('notes/search?q=' + qq)) : null, st.articles ? safe(api('articles/search?q=' + qq)) : null, safe(api('ref/search?q=' + qq))]);
    const grp = (t, n, body, src) => '<section class="sa-g"><h4>' + esc(t) + ' <span class="dim">(' + n + ')</span></h4>' + (n ? body : '<p class="dim">No matches.</p>') + (src ? '<div class="dim small">' + esc(src) + '</div>' : '') + '</section>';
    let h = '';
    if (bi) { const hs = bi.hits || []; h += grp('Bible verses', hs.length, '<ul>' + hs.slice(0, 25).map(x => '<li><a href="#" data-o="' + esc(x.osis) + '">' + esc(x.ref || label(x.osis)) + '</a> ' + esc(String(x.text || x.snippet || '').replace(/[\[\]]/g, '').slice(0, 180)) + '</li>').join('') + '</ul>', 'Bible text search (ESV on this computer, otherwise KJV).'); }
    if (nt) h += grp('Study notes (interpretation)', nt.items.length, '<ul>' + nt.items.slice(0, 20).map(x => '<li><a href="#" data-o="' + esc(x.start_osis) + '">' + esc(label(x.start_osis)) + '</a> ' + esc(String(x.snip).slice(0, 220)) + '…</li>').join('') + '</ul>', 'ESV Study Bible notes (Crossway), private copy.');
    const cmr = await cmp; if (cmr) h += grp('Commentaries (each commentator\'s view)', cmr.items.length, '<ul>' + cmr.items.slice(0, 20).map(x => '<li><a href="#" data-o="' + esc(x.start_osis) + '">' + esc(label(x.start_osis)) + '</a> <span class="dim">' + esc(x.name.split(',')[0]) + '</span> ' + esc(String(x.snip).slice(0, 200)) + '</li>').join('') + '</ul>', "Matthew Henry, Gill, Jamieson-Fausset-Brown (public-domain texts).");
    if (ar) { const it = ar.items || []; h += grp('Articles', it.length, '<ul>' + it.slice(0, 15).map(x => '<li><b>' + esc(x.title) + '</b> <span class="dim">' + esc(String(x.snip || '').replace(/[\[\]]/g, '').slice(0, 160)) + '</span></li>').join('') + '</ul>', 'ESV Study Bible articles (private copy). Open them in the Articles tab.'); }
    const rs = (rf && rf.results) || [];
    ['Dictionary', 'Encyclopedia', 'Topical'].forEach(T => { if (!st[T]) return; const it = rs.filter(x => (REFTYPE[x.source] || 'Dictionary') === T); h += grp(T === 'Topical' ? 'Topical indexes' : T === 'Dictionary' ? 'Dictionaries' : 'Encyclopedias', it.length, '<ul>' + it.slice(0, 15).map(x => '<li><a href="#" data-entry="' + x.id + '">' + esc(x.title) + '</a> <span class="dim">' + esc(x.source_name) + (x.year ? ', ' + x.year : '') + '</span><br><span class="small">' + esc(x.snippet) + '</span></li>').join('') + '</ul>', 'Public-domain reference works (old; may be dated).'); });
    $('#sa-res').innerHTML = h;
  }
  // ---- (d) timeline
  let TL = null;
  const ERAS = [[-5000, -2100, 'Primeval'], [-2100, -1500, 'Patriarchs'], [-1500, -1050, 'Exodus, conquest, judges'], [-1050, -930, 'United kingdom'], [-930, -586, 'Divided kingdom'], [-586, -400, 'Exile and return'], [-400, -5, 'Between the testaments'], [-5, 35, 'Life of Jesus'], [35, 100, 'Early church']];
  const yl = y => y < 0 ? (-y) + ' BC' : 'AD ' + (y || 1);
  async function timeline() {
    const b = drawer('Timeline'); if (!TL) { b.innerHTML = '<p class="wait">Loading…</p>'; TL = await api('timeline'); }
    const st = Object.assign({ era: '', book: '', person: '', x0: -2200, x1: 100 }, LS('timeline') || {});
    const books = [...new Set(TL.items.map(i => i.book).filter(Boolean))];
    b.innerHTML = '<div class="tl-bar">Period <select id="tl-era"><option value="">All</option>' + ERAS.map(e => '<option' + (st.era === e[2] ? ' selected' : '') + '>' + e[2] + '</option>').join('') + '</select> Book <select id="tl-book"><option value="">All</option>' + books.map(k => '<option' + (st.book === k ? ' selected' : '') + '>' + k + '</option>').join('') + '</select> Person <input id="tl-person" size="14" placeholder="name" value="' + esc(st.person) + '"> <button type="button" id="tl-in">+</button><button type="button" id="tl-out">−</button> <span class="dim small">Scroll to zoom, drag to pan.</span></div><div id="tl-view"><div id="tl-in-c"></div></div><div id="tl-det" class="small"></div><p class="dim small">' + esc(TL.source) + ' Bars are ranges for openly debated dates; click one to see the views.</p>';
    const view = $('#tl-view'), c = $('#tl-in-c');
    function items() { return TL.items.filter(i => (!st.era || ERAS.some(e => e[2] === st.era && i.year >= e[0] && i.year < e[1])) && (!st.book || i.book === st.book) && (!st.person || i.people.some(p => p[1].toLowerCase().includes(st.person.toLowerCase())))); }
    function draw() {
      LS('timeline', st); const W = view.clientWidth || 1200, sx = y => (y - st.x0) / (st.x1 - st.x0) * W;
      const span = st.x1 - st.x0, step = [1, 5, 10, 25, 50, 100, 250, 500, 1000].find(s => span / s < 14) || 1000;
      let h = ERAS.map(e => '<div class="tl-era" style="left:' + sx(e[0]) + 'px;width:' + (sx(e[1]) - sx(e[0])) + 'px">' + esc(e[2]) + '</div>').join('');
      for (let y = Math.ceil(st.x0 / step) * step; y <= st.x1; y += step) h += '<div class="tl-tick" style="left:' + sx(y) + 'px">' + yl(y) + '</div>';
      const lanes = []; items().filter(i => (i.to || i.year) >= st.x0 && (i.from || i.year) <= st.x1).forEach((i, n) => {
        const x = sx(i.from || i.year), w = i.from ? Math.max(4, sx(i.to) - sx(i.from)) : 0, tw = Math.min(220, i.label.length * 6.5 + 12);
        let L = lanes.findIndex(e => e < x); if (L < 0) { L = lanes.length; lanes.push(0); } lanes[L] = x + Math.max(w, tw) + 4;
        h += '<div class="tl-it' + (i.from ? ' tl-rng' : '') + (i.debated ? ' tl-deb' : '') + '" data-i="' + TL.items.indexOf(i) + '" style="left:' + x + 'px;top:' + (40 + L * 22) + 'px" title="' + esc(i.label + ' — ' + (i.from ? yl(i.from) + ' to ' + yl(i.to) + ' (debated)' : yl(i.year) + ' (' + i.note + ')')) + '">' + (i.from ? '<span class="tl-bar" style="width:' + w + 'px"></span>' : '<span class="tl-dot"></span>') + esc(i.label) + '</div>';
      });
      c.style.height = (60 + lanes.length * 22) + 'px'; c.innerHTML = h;
    }
    function zoom(f, cx) { const W = view.clientWidth || 1200, y = st.x0 + (cx / W) * (st.x1 - st.x0), nx0 = y - (y - st.x0) * f, nx1 = y + (st.x1 - y) * f; if (nx1 - nx0 < 4 || nx1 - nx0 > 7000) return; st.x0 = Math.round(nx0); st.x1 = Math.round(nx1); draw(); }
    view.onwheel = e => { e.preventDefault(); zoom(e.deltaY > 0 ? 1.25 : 0.8, e.offsetX); };
    let drag = null; view.onmousedown = e => { if (e.target.closest('.tl-it')) return; drag = { x: e.clientX, a: st.x0, b: st.x1 }; };
    window.addEventListener('mouseup', () => drag = null);
    view.onmousemove = e => { if (!drag) return; const W = view.clientWidth || 1200, d = (e.clientX - drag.x) / W * (drag.b - drag.a); st.x0 = Math.round(drag.a - d); st.x1 = Math.round(drag.b - d); draw(); };
    $('#tl-in').onclick = () => zoom(0.7, (view.clientWidth || 1200) / 2); $('#tl-out').onclick = () => zoom(1.4, (view.clientWidth || 1200) / 2);
    $('#tl-era').onchange = e => { st.era = e.target.value; const E = ERAS.find(x => x[2] === st.era); if (E) { st.x0 = E[0] - 20; st.x1 = E[1] + 20; } draw(); };
    $('#tl-book').onchange = e => { st.book = e.target.value; draw(); };
    $('#tl-person').oninput = e => { st.person = e.target.value.trim(); draw(); };
    c.onclick = e => { const it = e.target.closest('.tl-it'); if (!it) return; const i = TL.items[+it.dataset.i];
      $('#tl-det').innerHTML = '<b>' + esc(i.label) + '</b> — ' + (i.from ? 'debated: ' + yl(i.from) + ' to ' + yl(i.to) : yl(i.year)) + ' · <span class="dim">' + esc(i.note) + '</span>' + (i.views ? '<ul>' + i.views.map(v => '<li><b>' + esc(v.date) + '</b>: ' + esc(v.view) + ' ' + v.refs.map(r => '<a href="#" data-o="' + r + '">' + esc(label(r)) + '</a>').join(' ') + '</li>').join('') + '</ul>' : '') +
        '<div>' + (i.ref ? '<a href="#" data-o="' + esc(i.ref) + '">Open passage ' + esc(label(i.ref)) + '</a> · ' : '') + '<a href="#" data-ent="' + esc(i.id) + '">Event details</a>' + (i.people.length ? ' · People: ' + i.people.map(p => '<a href="#" data-ent="' + esc(p[0]) + '">' + esc(p[1]) + '</a>').join(', ') : '') + '</div>'; };
    $('#tl-det').onclick = e => { const a = e.target.closest('a[data-o]'); if (a) { e.preventDefault(); goRef(a.dataset.o); return; } const en = e.target.closest('a[data-ent]'); if (en) { e.preventDefault(); api('ontology/object?id=' + encodeURIComponent(en.dataset.ent)).then(showEntity); } };
    draw();
  }
  // ---- (e) family graph
  async function family(id) {
    id = id || LS('family') || 'person:abraham'; LS('family', id);
    const b = drawer('Family and relationships'); const f = await api('family?id=' + encodeURIComponent(id));
    if (f.error) { b.innerHTML = '<p class="dim">' + esc(f.error) + '</p>'; return; }
    const node = (p, cls) => '<a href="#" class="fg-n ' + (cls || '') + ((p.confidence !== undefined && p.confidence < 1) || p.uncertain ? ' fg-unc' : '') + '" data-id="' + esc(p.id) + '" title="' + esc(p.label + (p.uncertain ? ' — identification uncertain in the source' : '') + (p.confidence !== undefined && p.confidence < 1 ? ' — link confidence ' + p.confidence : '') + (p.note ? ' — ' + p.note : '') + (p.source ? ' — source: ' + p.source : '')) + '">' + esc(p.label) + ((p.confidence !== undefined && p.confidence < 1) || p.uncertain ? ' ?' : '') + '</a>';
    const row = (t, a) => '<div class="fg-row"><div class="fg-lab">' + t + '</div>' + (a.length ? a.map(p => node(p)).join('') : '<span class="dim">none recorded</span>') + '</div>';
    b.innerHTML = '<div class="fg-bar">Person <input id="fg-q" list="fg-dl" placeholder="type a name" size="22"><datalist id="fg-dl"></datalist> <span class="dim small">Click any name to centre on them.</span></div><div class="fg">' + row('Parents', f.parents) + '<div class="fg-row fg-mid"><div class="fg-lab">Person, spouses, siblings</div>' + node(f.person, 'fg-me') + (f.spouses.length ? '<span class="fg-sep">married to</span>' + f.spouses.map(p => node(p, 'fg-sp')).join('') : '') + (f.siblings.length ? '<span class="fg-sep">siblings</span>' + f.siblings.map(p => node(p, 'fg-sib')).join('') : '') + '</div>' + row('Children', f.children) + '</div>' +
      '<p><a href="#" data-ent="' + esc(f.person.id) + '">Open ' + esc(f.person.label) + ' details</a></p><p class="dim small">' + esc(f.source) + ' A "?" marks a link or identification the source gives as uncertain. Same-name people are kept apart (e.g. several Josephs).</p>';
    b.onclick = e => { const n = e.target.closest('a.fg-n'); if (n) { e.preventDefault(); family(n.dataset.id); return; } const en = e.target.closest('a[data-ent]'); if (en) { e.preventDefault(); api('ontology/object?id=' + encodeURIComponent(en.dataset.ent)).then(showEntity); } };
    const q = $('#fg-q'); let T; q.oninput = () => { clearTimeout(T); T = setTimeout(async () => { const r = await api('persons?q=' + encodeURIComponent(q.value.trim())); $('#fg-dl').innerHTML = r.items.map(x => '<option value="' + esc(x.label) + '" data-id="' + esc(x.id) + '">').join(''); q._items = r.items; }, 200); };
    q.onchange = () => { const m = (q._items || []).find(x => x.label === q.value); if (m) family(m.id); };
  }
  const _load = load;
  load = async function () { await _load(); if (!$('#sa-btn') && $('#hist-sel')) { $('#hist-sel').insertAdjacentHTML('beforebegin', '<button type="button" id="sa-btn" title="One search across the Bible, study notes, articles, dictionaries, encyclopedias and topical indexes">Search all</button><button type="button" id="tl-btn" title="Interactive timeline of events">Timeline</button><button type="button" id="fg-btn" title="Family and relationship graph">Family</button>'); $('#sa-btn').onclick = () => searchAll(); $('#tl-btn').onclick = timeline; $('#fg-btn').onclick = () => family(); } };
  window.BEExplore = { searchAll, timeline, family };
window.BETimelineOpen = async function (evId) { await timeline(); if (!evId || !TL) return; const hit = (TL.items || []).find(x => x.id === evId); if (hit) { const el = document.querySelector('#tl-body [data-id="' + evId + '"]') || document.querySelector('.tl-e[data-id="' + evId + '"]'); if (el) { el.click(); el.scrollIntoView({ block: 'center' }); } } };
})();
