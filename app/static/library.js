/* Content Library, document ingest and user relationships (GitHub copy). Separable front-end module.
   Talks only to /api/library/* and /api/relations/*. Governing rule: every chunk and user link resolves to the
   canonical Bible structure (book / chapter / verse); otherwise it is shown as "unanchored". */
(function () {
  'use strict';
  const E = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const $ = s => document.querySelector(s);
  async function J(url, body) {
    const opt = { credentials: 'same-origin' };
    if (body !== undefined) { opt.method = 'POST'; opt.headers = { 'Content-Type': 'application/json' }; opt.body = JSON.stringify(body); }
    const r = await fetch(url, opt); const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.error || ('HTTP ' + r.status));
    return j;
  }
  const state = { doc: null, page: null, markersOn: false, tab: 'docs' };

  function refLabel(o) { if (!o) return ''; const p = o.split('.'); const bk = (window.BEApp && BEApp.state.books || []).find(b => b.osis === p[0]); return (bk ? bk.name : p[0]) + (p[1] ? ' ' + p[1] : '') + (p[2] ? ':' + p[2] : ''); }
  function goVerse(osis) { if (!osis) return; const p = osis.split('.'); const bk = (window.BEApp && BEApp.state.books || []).find(b => b.osis === p[0]); const ref = (bk ? bk.name : p[0]) + ' ' + (p[1] || 1) + (p[2] ? ':' + p[2] : ''); if (window.BEApp) BEApp.go(ref); }
  function currentVerse() { const S = window.BEApp && BEApp.state; if (!S) return null; if (S.sel) return S.sel; const tr = document.querySelector('#reader-body tr[data-o]'); return tr ? tr.dataset.o : null; }

  // ---------- drawer ----------
  function drawer() { return $('#drawer'); }
  function openDrawer(title) {
    const d = drawer(); d.hidden = false; d.classList.add('wide');
    $('#drawer-title').textContent = title;
    return $('#drawer-body');
  }

  function shell(body) {
    body.innerHTML = '<div id="lib-root" class="lib">' +
      '<div class="lib-tabs" role="tablist">' +
      '<button type="button" data-lt="docs" id="lib-tab-docs">Documents</button>' +
      '<button type="button" data-lt="import" id="lib-tab-import">Import PDF</button>' +
      '<button type="button" data-lt="search" id="lib-tab-search">Search library</button>' +
      '<button type="button" data-lt="coverage" id="lib-tab-coverage">Anchor coverage</button>' +
      '<button type="button" data-lt="rels" id="lib-tab-rels">My relationships</button>' +
      '<button type="button" data-lt="verse" id="lib-tab-verse">This verse</button>' +
      '</div><div id="lib-msg" class="dim" role="status"></div><div id="lib-view"></div></div>';
    body.querySelectorAll('.lib-tabs button').forEach(b => b.onclick = () => show(b.dataset.lt));
  }
  function msg(t, err) { const m = $('#lib-msg'); if (m) { m.textContent = t || ''; m.className = err ? 'err' : 'dim'; } }

  async function open(tab) {
    const body = openDrawer('Content Library');
    shell(body);
    await show(tab || 'docs');
  }

  async function show(tab) {
    state.tab = tab;
    document.querySelectorAll('.lib-tabs button').forEach(b => b.classList.toggle('on', b.dataset.lt === tab));
    msg('');
    try {
      if (tab === 'docs') await viewDocs();
      else if (tab === 'import') viewImport();
      else if (tab === 'search') viewSearch();
      else if (tab === 'coverage') await viewCoverage();
      else if (tab === 'rels') await viewRels();
      else if (tab === 'verse') await viewVerse();
    } catch (e) { msg(e.message, true); }
  }

  // BE-50: i18n helper and first-run welcome for an empty library
  function T(key, vars) { try { if (window.BEI18N && BEI18N.t) return BEI18N.t(key, vars); } catch (e) {} let s = key; if (vars) for (const k in vars) s = s.split('{' + k + '}').join(String(vars[k])); return s; }
  function welcome() {
    return '<section class="lib-welcome" id="lib-empty">' +
      '<h3>' + E(T('Your Content Library')) + '</h3>' +
      '<p>' + E(T('Keep your own study material here: PDFs you own, such as a study Bible, commentary, articles or a book. Everything stays on this computer, in your private layer, and is never shared.')) + '</p>' +
      '<p><button type="button" class="lib-primary" id="lib-welcome-add">' + E(T('Add document')) + '</button> ' +
      '<button type="button" id="lib-welcome-sample">' + E(T('Add a public-domain sample')) + '</button></p>' +
      '<h4>' + E(T('How anchoring to verses works')) + '</h4>' +
      '<ol><li>' + E(T('Each document is split into short passages (chunks).')) + '</li>' +
      '<li>' + E(T('A passage that names a verse, such as "John 3:16", is anchored to that verse, and the next passages without a reference follow it.')) + '</li>' +
      '<li>' + E(T('Anchored passages appear beside that verse when "My material" is on, and in the This verse tab.')) + '</li>' +
      '<li>' + E(T('Passages with no verse are marked unanchored. Open the document to anchor one by picking a verse or range, or to confirm a suggestion from the local AI.')) + '</li></ol>' +
      '<p class="dim">' + E(T('The sample is a short excerpt from the Easton Bible Dictionary (1897, public domain) about Bethlehem. Remove it at any time from its document page.')) + '</p>' +
      '</section>';
  }
  function wireWelcome() {
    const a = $('#lib-welcome-add'); if (a) a.onclick = () => show('import');
    const b = $('#lib-welcome-sample'); if (b) b.onclick = async () => { try { const r = await J('api/library/sample', {}); await viewDocs(); if (r.document) await openDoc(r.document.id); } catch (e) { msg(e.message, true); } };
  }

  // ---------- documents ----------
  async function viewDocs(filters) {
    const f = filters || {};
    const qs = new URLSearchParams();
    for (const k of ['q', 'type', 'tag', 'collection', 'sort', 'dir']) if (f[k]) qs.set(k, f[k]);
    const d = await J('api/library/documents?' + qs.toString());
    const v = $('#lib-view');
    let h = '<form id="lib-filter" class="row lib-row">' +
      '<input id="lib-q" placeholder="Filter by title or text" value="' + E(f.q || '') + '" size="20">' +
      '<select id="lib-type"><option value="">All types</option>' + d.types.map(t => '<option' + (f.type === t ? ' selected' : '') + '>' + E(t) + '</option>').join('') + '</select>' +
      '<select id="lib-tag"><option value="">All tags</option>' + d.tags.map(t => '<option' + (f.tag === t.name ? ' selected' : '') + '>' + E(t.name) + '</option>').join('') + '</select>' +
      '<select id="lib-coll"><option value="">All collections</option>' + d.collections.map(c => '<option value="' + E(c.id) + '"' + (f.collection === c.id ? ' selected' : '') + '>' + E(c.name) + ' (' + c.docs + ')</option>').join('') + '</select>' +
      '<select id="lib-sort">' + [['created', 'Ingest date'], ['title', 'Title'], ['type', 'Type'], ['pages', 'Pages'], ['chunks', 'Chunks']].map(s => '<option value="' + s[0] + '"' + (f.sort === s[0] ? ' selected' : '') + '>' + s[1] + '</option>').join('') + '</select>' +
      '<select id="lib-dir"><option value="desc"' + (f.dir !== 'asc' ? ' selected' : '') + '>Descending</option><option value="asc"' + (f.dir === 'asc' ? ' selected' : '') + '>Ascending</option></select>' +
      '<button id="lib-filter-btn">Apply</button></form>';
    h += '<div class="row lib-row"><input id="lib-new-coll" placeholder="New collection or folder" size="22"><button id="lib-add-coll">Create collection</button>' +
      d.collections.map(c => ' <span class="lib-chip">' + E(c.name) + ' <button type="button" class="lib-del-coll" data-id="' + E(c.id) + '" title="Delete collection">✕</button></span>').join('') + '</div>';
    if (!d.documents.length) {
      const filtered = !!(f.q || f.type || f.tag || f.collection);
      h += filtered ? '<p class="dim lib-empty" id="lib-empty">' + E(T('No documents match these filters.')) + '</p>' : welcome();   // BE-50: first-run welcome
    } else {
      h += '<table class="lib-table" id="lib-docs"><thead><tr><th>Title</th><th>Type</th><th>License</th><th>Pages</th><th>Ingested</th><th>Chunks</th><th>Anchored</th><th>Status</th><th>Tags</th></tr></thead><tbody>' +
        d.documents.map(x => '<tr data-id="' + E(x.id) + '"><td><a href="#" class="lib-open" data-id="' + E(x.id) + '">' + E(x.title) + '</a></td><td>' + E(x.doc_type) + '</td><td>' + E(x.license) + '</td><td>' + E(x.page_count) + '</td><td>' + E((x.created || '').slice(0, 16).replace('T', ' ')) + '</td><td>' + E(x.chunk_count) + '</td><td>' + E(x.anchor_count) + ' (' + E(x.anchored_pct) + '%)' + (x.unanchored ? ' <span class="lib-unanchored">' + x.unanchored + ' unanchored</span>' : '') + '</td><td>' + E(x.status) + '</td><td>' + x.tags.map(t => '<span class="lib-chip">' + E(t) + '</span>').join(' ') + '</td></tr>').join('') +
        '</tbody></table>';
    }
    h += '<p class="dim">Library: ' + d.summary.documents + ' documents · ' + d.summary.chunks + ' chunks · ' + d.summary.unanchored_chunks + ' unanchored chunks · ' + d.summary.links + ' of your links. Stored privately in your private layer; never committed.</p>';
    v.innerHTML = h;
    $('#lib-filter').onsubmit = ev => { ev.preventDefault(); viewDocs({ q: $('#lib-q').value, type: $('#lib-type').value, tag: $('#lib-tag').value, collection: $('#lib-coll').value, sort: $('#lib-sort').value, dir: $('#lib-dir').value }).catch(e => msg(e.message, true)); };
    $('#lib-add-coll').onclick = async () => { try { await J('api/library/collection', { action: 'create', name: $('#lib-new-coll').value }); await viewDocs(f); } catch (e) { msg(e.message, true); } };
    v.querySelectorAll('.lib-del-coll').forEach(b => b.onclick = async () => { if (!confirm('Delete this collection? Documents stay in the library.')) return; try { await J('api/library/collection', { action: 'delete', id: b.dataset.id, confirm: true }); await viewDocs(f); } catch (e) { msg(e.message, true); } });
    v.querySelectorAll('.lib-open').forEach(a => a.onclick = ev => { ev.preventDefault(); openDoc(a.dataset.id).catch(e => msg(e.message, true)); });
    wireWelcome();
  }

  async function openDoc(id, page) {
    const qs = new URLSearchParams({ id }); if (page) qs.set('page', page);
    const d = await J('api/library/document?' + qs.toString());
    state.doc = id; state.page = page || null;
    const doc = d.document; const v = $('#lib-view');
    const cols = (await J('api/library/documents')).collections;
    let h = '<p><a href="#" id="lib-back">‹ All documents</a></p>';
    h += '<div class="lib-doc-head"><h3 id="lib-doc-title">' + E(doc.title) + '</h3>' +
      '<div class="row lib-row"><label>Title <input id="lib-edit-title" value="' + E(doc.title) + '"></label>' +
      '<label>Type <select id="lib-edit-type">' + ['study Bible', 'commentary', 'article', 'book', 'other'].map(t => '<option' + (doc.doc_type === t ? ' selected' : '') + '>' + t + '</option>').join('') + '</select></label>' +
      '<label>License <input id="lib-edit-license" value="' + E(doc.license) + '"></label>' +
      '<button id="lib-save-doc">Save</button></div>' +
      '<div class="row lib-row">Tags: ' + (doc.tags.map(t => '<span class="lib-chip">' + E(t) + ' <button type="button" class="lib-untag" data-t="' + E(t) + '">✕</button></span>').join(' ') || '<span class="dim">none</span>') +
      ' <input id="lib-new-tag" placeholder="Add tag" size="12"><button id="lib-add-tag">Add tag</button></div>' +
      '<div class="row lib-row">Collections: ' + (cols.map(c => '<label class="lib-chip"><input type="checkbox" class="lib-coll-box" data-id="' + E(c.id) + '"' + (doc.collections.includes(c.id) ? ' checked' : '') + '> ' + E(c.name) + '</label>').join(' ') || '<span class="dim">none</span>') + '</div>' +
      '<div class="row lib-row"><button id="lib-reingest">Re-run ingest</button> <button id="lib-delete-doc" class="lib-danger">Remove document…</button>' +
      ' <span class="dim">' + E(doc.page_count) + ' pages · ' + E(doc.chunk_count) + ' chunks · ' + E(doc.anchor_count) + ' anchored · file ' + E(doc.file_name) + ' · classifier ' + E(doc.ingest_backend || 'none') + '</span></div></div>';
    const cov = (d.coverage || [])[0];
    if (cov) h += '<p class="lib-cov" id="lib-doc-coverage">Anchor coverage: ' + cov.anchored + ' of ' + cov.chunks + ' chunks anchored (' + cov.anchored_pct + '%). Touches: ' + (Object.keys(cov.books).map(b => E(b) + ' ' + cov.books[b].join(', ')).join(' · ') || '<span class="dim">no books yet</span>') + '</p>';
    h += '<div class="row lib-row lib-pages" id="lib-pages"><span>Pages:</span> <button type="button" data-p=""' + (!page ? ' class="on"' : '') + '>All</button>' +
      d.pages.map(p => '<button type="button" data-p="' + E(p) + '"' + (String(page) === String(p) ? ' class="on"' : '') + '>' + E(p) + '</button>').join(' ') + '</div>';
    h += '<div id="lib-chunks">' + d.chunks.map(chunkHtml).join('') + '</div>';
    v.innerHTML = h;
    $('#lib-back').onclick = ev => { ev.preventDefault(); show('docs'); };
    $('#lib-save-doc').onclick = async () => { try { await J('api/library/update', { id, title: $('#lib-edit-title').value, doc_type: $('#lib-edit-type').value, license: $('#lib-edit-license').value }); await openDoc(id, page); msg('Saved.'); } catch (e) { msg(e.message, true); } };
    $('#lib-add-tag').onclick = async () => { try { await J('api/library/tag', { id, tag: $('#lib-new-tag').value, on: true }); await openDoc(id, page); } catch (e) { msg(e.message, true); } };
    v.querySelectorAll('.lib-untag').forEach(b => b.onclick = async () => { try { await J('api/library/tag', { id, tag: b.dataset.t, on: false }); await openDoc(id, page); } catch (e) { msg(e.message, true); } });
    v.querySelectorAll('.lib-coll-box').forEach(b => b.onchange = async () => { try { await J('api/library/collection', { action: b.checked ? 'add' : 'remove', id: b.dataset.id, doc_id: id }); } catch (e) { msg(e.message, true); } });
    $('#lib-reingest').onclick = async () => { try { msg('Re-running ingest…'); await J('api/library/reingest', { id }); await openDoc(id); msg('Ingest re-run.'); } catch (e) { msg(e.message, true); } };
    $('#lib-delete-doc').onclick = async () => {
      if (!confirm('Remove "' + doc.title + '" from your library? This deletes its chunks, links and entity mentions. This cannot be undone.')) return;
      if (!confirm('Confirm again: permanently remove this document and everything derived from it?')) return;
      try { const r = await J('api/library/delete', { id, confirm: true }); await show('docs'); msg('Removed document, ' + r.chunks + ' chunks and ' + r.links + ' links.'); } catch (e) { msg(e.message, true); }
    };
    v.querySelectorAll('#lib-pages button').forEach(b => b.onclick = () => openDoc(id, b.dataset.p || null).catch(e => msg(e.message, true)));
    wireChunks(v, () => openDoc(id, page));
  }

  function chunkHtml(c) {
    const anchored = c.anchor_status === 'anchored';
    const prov = c.provenance || {};
    let h = '<div class="lib-chunk' + (anchored ? '' : ' is-unanchored') + '" data-id="' + E(c.id) + '" id="chunk-' + E(c.id.replace(/[^A-Za-z0-9]/g, '-')) + '">';
    h += '<div class="lib-chunk-head"><span class="dim">p. ' + E(c.page) + ' · #' + E(c.seq) + ' · ' + E(c.kind || 'note') + '</span> ';
    if (anchored) h += '<a href="#" class="lib-jump" data-o="' + E(c.start_osis) + '" title="Open this verse in the Reader">' + E(refLabel(c.start_osis)) + (c.end_osis && c.end_osis !== c.start_osis ? '–' + E(refLabel(c.end_osis)) : '') + '</a> <span class="dim">(' + E(c.anchor_method || '') + ')</span>';
    else h += '<span class="lib-unanchored">unanchored</span>';
    h += '</div><div class="lib-chunk-text">' + E(c.text) + '</div>';
    h += '<div class="row lib-row lib-anchor-form"><input class="lib-anchor-ref" placeholder="Anchor to verse or range, e.g. John 3:16-18" size="26"> <button type="button" class="lib-anchor-btn">Anchor</button> <button type="button" class="lib-suggest-btn">Suggest with local AI</button>' + (anchored ? ' <button type="button" class="lib-unanchor-btn">Clear anchor</button>' : '') +
      ' <button type="button" class="lib-link-btn" data-kind="chunk" data-id="' + E(c.id) + '">Link…</button> <span class="lib-sugg"></span></div>';
    if ((c.entities || []).length) h += '<div class="dim">Entities: ' + c.entities.map(e => E(e.label || e.name)).join(', ') + '</div>';
    h += '<div class="dim lib-prov">Source: ' + E(prov.file || '') + ', page ' + E(prov.page || c.page) + ' · ' + E(prov.license || 'personal use') + '</div></div>';
    return h;
  }

  function wireChunks(v, refresh) {
    v.querySelectorAll('.lib-jump').forEach(a => a.onclick = ev => { ev.preventDefault(); goVerse(a.dataset.o); });
    v.querySelectorAll('.lib-chunk').forEach(el => {
      const id = el.dataset.id;
      el.querySelector('.lib-anchor-btn').onclick = async () => {
        try { const r = await toOsis(el.querySelector('.lib-anchor-ref').value); await J('api/library/anchor', { id, start: r[0], end: r[1] }); await refresh(); msg('Anchored.'); } catch (e) { msg(e.message, true); }
      };
      const ub = el.querySelector('.lib-unanchor-btn'); if (ub) ub.onclick = async () => { try { await J('api/library/anchor', { id, clear: true }); await refresh(); } catch (e) { msg(e.message, true); } };
      el.querySelector('.lib-suggest-btn').onclick = async () => {
        const s = el.querySelector('.lib-sugg'); s.textContent = 'Asking the local AI…';
        try {
          const r = await J('api/library/suggest', { id, classifier: 'ollama' });
          if (!r.suggestion) { s.textContent = r.error || 'No suggestion.'; return; }
          s.innerHTML = 'Suggestion: ' + E(refLabel(r.suggestion.start)) + ' <button type="button" class="lib-accept">Accept</button>';
          s.querySelector('.lib-accept').onclick = async () => { try { await J('api/library/anchor', { id, start: r.suggestion.start, end: r.suggestion.end, suggestion: true }); await refresh(); } catch (e) { msg(e.message, true); } };
        } catch (e) { s.textContent = e.message; }
      };
      el.querySelector('.lib-link-btn').onclick = () => linkDialog('chunk', id);
    });
  }

  async function toOsis(text) {
    text = (text || '').trim();
    if (!text) throw new Error('Type a verse or range.');
    const r = await J('api/ai/scope/resolve?refs=' + encodeURIComponent(text));
    const pick = (r.picks || r.items || r.refs || [])[0];
    if (pick && pick.osis) return [pick.osis, pick.end_osis || pick.osis];
    if (pick && pick.ids && pick.ids.length) return [pick.ids[0], pick.ids[pick.ids.length - 1]];
    // fall back: ask the passage endpoint which verses the reference covers
    const p = await J('api/passage?ref=' + encodeURIComponent(text) + '&tr=KJV');
    if (p.verses && p.verses.length) return [p.verses[0].osis, p.verses[p.verses.length - 1].osis];
    throw new Error('Could not read that reference.');
  }

  // ---------- import ----------
  function viewImport() {
    const v = $('#lib-view');
    v.innerHTML = '<div class="lib-import" id="lib-import"><p>Import a PDF you own (a study Bible, commentary, articles or a book). It is read on this computer only, stored in your private layer, and never committed or shared. Personal use only; respect the document\'s copyright.</p>' +
      '<div class="row lib-row"><input type="file" id="lib-file" accept="application/pdf,.pdf"> <input id="lib-imp-title" placeholder="Title (optional)"> ' +
      '<select id="lib-imp-type">' + ['study Bible', 'commentary', 'article', 'book', 'other'].map(t => '<option>' + t + '</option>').join('') + '</select> ' +
      '<input id="lib-imp-license" placeholder="License" value="personal use"> ' +
      '<select id="lib-imp-cls" title="Classifier"><option value="none">Anchor by references only</option><option value="ollama">Also classify with local AI (Ollama)</option><option value="grok_cli">Also classify with Grok CLI (only if selected)</option></select> ' +
      '<button id="lib-imp-btn">Import</button></div>' +
      '<div class="row lib-row"><span class="dim">Or import a PDF already placed in data-private/library-inbox/:</span> <input id="lib-inbox-name" placeholder="file.pdf" size="20"> <button id="lib-inbox-btn">Import from inbox</button></div></div>';
    $('#lib-imp-btn').onclick = async () => {
      const f = $('#lib-file').files[0]; if (!f) return msg('Choose a PDF first.', true);
      try {
        msg('Importing…');
        const r = await fetch('api/library/ingest', { method: 'POST', credentials: 'same-origin', body: f, headers: { 'Content-Type': 'application/pdf', 'X-File-Name': encodeURIComponent(f.name), 'X-Doc-Title': encodeURIComponent($('#lib-imp-title').value), 'X-Doc-Type': encodeURIComponent($('#lib-imp-type').value), 'X-Doc-License': encodeURIComponent($('#lib-imp-license').value || 'personal use'), 'X-Classifier': $('#lib-imp-cls').value } });
        const j = await r.json(); if (!r.ok) throw new Error(j.error || r.status);
        await openDoc(j.document.id); msg('Imported ' + j.document.chunk_count + ' chunks.');
      } catch (e) { msg(e.message, true); }
    };
    $('#lib-inbox-btn').onclick = async () => { try { const j = await J('api/library/import-inbox', { file: $('#lib-inbox-name').value, doc_type: $('#lib-imp-type').value, license: $('#lib-imp-license').value }); await openDoc(j.document.id); } catch (e) { msg(e.message, true); } };
  }

  // ---------- search ----------
  function viewSearch() {
    const v = $('#lib-view');
    v.innerHTML = '<form id="lib-search-form" class="row lib-row"><input id="lib-search-q" placeholder="Search across library text" size="30"><button>Search</button></form><div id="lib-search-results"></div>';
    $('#lib-search-form').onsubmit = async ev => {
      ev.preventDefault();
      try {
        const r = await J('api/library/search?q=' + encodeURIComponent($('#lib-search-q').value));
        $('#lib-search-results').innerHTML = r.items.length ? r.items.map(c => '<div class="lib-chunk"><div class="lib-chunk-head"><a href="#" class="lib-open-doc" data-id="' + E(c.doc_id) + '">' + E(c.doc_title) + '</a> · p. ' + E(c.page) + ' · ' + (c.anchor_status === 'anchored' ? '<a href="#" class="lib-jump" data-o="' + E(c.start_osis) + '">' + E(refLabel(c.start_osis)) + '</a>' : '<span class="lib-unanchored">unanchored</span>') + '</div><div>' + E(c.text) + '</div></div>').join('') : '<p class="dim">No matches.</p>';
        $('#lib-search-results').querySelectorAll('.lib-jump').forEach(a => a.onclick = ev2 => { ev2.preventDefault(); goVerse(a.dataset.o); });
        $('#lib-search-results').querySelectorAll('.lib-open-doc').forEach(a => a.onclick = ev2 => { ev2.preventDefault(); openDoc(a.dataset.id); });
      } catch (e) { msg(e.message, true); }
    };
  }

  // ---------- coverage ----------
  async function viewCoverage() {
    const r = await J('api/library/coverage');
    const v = $('#lib-view');
    if (!r.coverage.length) { v.innerHTML = '<p class="dim lib-empty">No documents yet, so there is no anchor coverage to show.</p>'; return; }
    v.innerHTML = '<table class="lib-table" id="lib-coverage"><thead><tr><th>Document</th><th>Chunks</th><th>Anchored</th><th>Unanchored</th><th>Coverage</th><th>Books and chapters touched</th></tr></thead><tbody>' +
      r.coverage.map(c => '<tr><td>' + E(c.title) + '</td><td>' + c.chunks + '</td><td>' + c.anchored + '</td><td>' + c.unanchored + '</td><td>' + c.anchored_pct + '%</td><td>' + (Object.keys(c.books).map(b => E(b) + ' ' + c.books[b].join(', ')).join(' · ') || '<span class="dim">none</span>') + '</td></tr>').join('') + '</tbody></table>';
  }

  // ---------- this verse (Reader -> library) ----------
  async function viewVerse(osis) {
    osis = osis || currentVerse();
    const v = $('#lib-view');
    if (!osis) { v.innerHTML = '<p class="dim">Open a passage in the Reader first.</p>'; return; }
    const r = await J('api/library/verse?osis=' + encodeURIComponent(osis));
    let h = '<p id="lib-verse-title">Library chunks and your links anchored to <b>' + E(refLabel(osis)) + '</b> <button type="button" id="lib-link-verse" data-o="' + E(osis) + '">Link from this verse…</button></p>';
    h += r.chunks.length ? r.chunks.map(c => '<div class="lib-chunk"><div class="lib-chunk-head"><a href="#" class="lib-open-doc" data-id="' + E(c.doc_id) + '">' + E(c.doc_title) + '</a> · p. ' + E(c.page) + ' · ' + E(refLabel(c.start_osis)) + '</div><div>' + E(c.text) + '</div></div>').join('') : '<p class="dim">No library chunks are anchored to this verse.</p>';
    h += '<h4>Your links</h4>' + linksHtml(r.links);
    v.innerHTML = h;
    v.querySelectorAll('.lib-open-doc').forEach(a => a.onclick = ev => { ev.preventDefault(); openDoc(a.dataset.id); });
    $('#lib-link-verse').onclick = () => linkDialog('verse', osis);
    wireLinks(v, () => viewVerse(osis));
  }

  // ---------- relationships ----------
  function linksHtml(links) {
    if (!links || !links.length) return '<p class="dim">No links yet.</p>';
    return '<ul class="lib-links">' + links.map(l => '<li data-id="' + E(l.id) + '"><span class="lib-your-link">your link</span> ' + E(l.src_label) + ' <b>' + E(l.rel_name) + '</b> ' + E(l.dst_label) +
      (l.maps_to && l.rel_origin === 'user' ? ' <span class="dim">(rolls up to ' + E(l.maps_to) + ')</span>' : '') +
      (l.note ? ' <span class="dim">— ' + E(l.note) + '</span>' : '') + ' · ' + (l.anchor_status === 'anchored' ? '<a href="#" class="lib-jump" data-o="' + E(l.anchor_start) + '">' + E(refLabel(l.anchor_start)) + '</a>' : '<span class="lib-unanchored">unanchored</span>') +
      ' <button type="button" class="lib-del-link" data-id="' + E(l.id) + '">Delete</button></li>').join('') + '</ul>';
  }
  function wireLinks(v, refresh) {
    v.querySelectorAll('.lib-jump').forEach(a => a.onclick = ev => { ev.preventDefault(); goVerse(a.dataset.o); });
    v.querySelectorAll('.lib-del-link').forEach(b => b.onclick = async () => { if (!confirm('Delete this link?')) return; try { await J('api/relations/link/delete', { id: b.dataset.id, confirm: true }); await refresh(); } catch (e) { msg(e.message, true); } });
  }

  async function viewRels(filter) {
    const t = await J('api/relations/types');
    const l = await J('api/relations/links' + (filter ? '?rel=' + encodeURIComponent(filter) : ''));
    const v = $('#lib-view');
    let h = '<h4>Your relationship types</h4><div class="row lib-row"><input id="rel-name" placeholder="Name, e.g. foreshadows" size="14"> <input id="rel-inverse" placeholder="Inverse name" size="12"> <input id="rel-desc" placeholder="Description" size="18"> ' +
      '<label><input type="checkbox" id="rel-directed" checked> directed</label> <select id="rel-maps"><option value="">Roll up to built-in…</option>' + t.builtin.map(b => '<option>' + E(b.rel) + '</option>').join('') + '</select> ' +
      '<select id="rel-color"><option value="">Color</option>' + ['accent', 'link', 'ok', 'warn', 'bad', 'fg-dim'].map(c => '<option>' + c + '</option>').join('') + '</select> <button id="rel-add">Add type</button></div>';
    h += '<ul id="rel-types" class="lib-links">' + (t.user_types.length ? t.user_types.map(x => '<li>' + E(x.name) + (x.inverse_name ? ' / ' + E(x.inverse_name) : '') + ' · ' + (x.directed ? 'directed' : 'symmetric') + (x.maps_to ? ' · rolls up to ' + E(x.maps_to) : '') + ' · ' + x.in_use + ' link(s) <span class="dim">created by user ' + E((x.created || '').slice(0, 10)) + '</span> <button type="button" class="rel-del-type" data-id="' + E(x.id) + '" data-n="' + x.in_use + '">Delete</button></li>').join('') : '<li class="dim">No user relationship types yet. Built-in relations stay unchanged.</li>') + '</ul>';
    h += '<h4>Links</h4><div class="row lib-row"><select id="rel-filter"><option value="">All types</option>' + t.builtin.map(b => '<option value="builtin:' + E(b.rel) + '"' + (filter === 'builtin:' + b.rel ? ' selected' : '') + '>' + E(b.rel) + ' (built-in)</option>').join('') + t.user_types.map(x => '<option value="' + E(x.id) + '"' + (filter === x.id ? ' selected' : '') + '>' + E(x.name) + '</option>').join('') + '</select> <button type="button" id="rel-new-link">New link…</button> <button type="button" id="rel-export">Export JSON</button> <label class="lib-chip">Import JSON <input type="file" id="rel-import" accept="application/json,.json"></label></div>';
    h += '<div id="rel-links">' + linksHtml(l.links) + '</div>';
    v.innerHTML = h;
    $('#rel-add').onclick = async () => { try { await J('api/relations/type', { name: $('#rel-name').value, inverse_name: $('#rel-inverse').value, description: $('#rel-desc').value, directed: $('#rel-directed').checked, maps_to: $('#rel-maps').value, color_token: $('#rel-color').value }); await viewRels(filter); } catch (e) { msg(e.message, true); } };
    v.querySelectorAll('.rel-del-type').forEach(b => b.onclick = async () => {
      const n = +b.dataset.n;
      if (!confirm(n ? 'This type is used by ' + n + ' link(s). Delete the type and its links?' : 'Delete this relationship type?')) return;
      try { await J('api/relations/type/delete', { id: b.dataset.id, confirm: true }); await viewRels(); } catch (e) { msg(e.message, true); }
    });
    $('#rel-filter').onchange = () => viewRels($('#rel-filter').value).catch(e => msg(e.message, true));
    $('#rel-new-link').onclick = () => linkDialog(null, null);
    $('#rel-export').onclick = async () => { const data = await J('api/relations/export'); const blob = new Blob([JSON.stringify(data, null, 1)], { type: 'application/json' }); const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = 'my-relationships.json'; a.click(); };
    $('#rel-import').onchange = async ev => { const f = ev.target.files[0]; if (!f) return; try { const data = JSON.parse(await f.text()); const r = await J('api/relations/import', data); await viewRels(); msg('Imported ' + r.relation_types_added + ' types and ' + r.links_added + ' links; skipped ' + r.skipped + '.'); } catch (e) { msg(e.message, true); } };
    wireLinks(v, () => viewRels(filter));
  }

  async function linkDialog(srcKind, srcId) {
    const t = await J('api/relations/types');
    const box = document.createElement('div');
    box.className = 'lib-dialog'; box.id = 'lib-link-dialog';
    const kinds = t.endpoint_kinds;
    const opts = kinds.map(k => '<option>' + k + '</option>').join('');
    box.innerHTML = '<h4>New link <span class="lib-your-link">your link</span></h4><div class="row lib-row">From <select id="ld-sk">' + opts + '</select> <input id="ld-si" size="22" placeholder="id or verse, e.g. John 3:16"> ' +
      '<select id="ld-rel">' + t.builtin.map(b => '<option value="builtin:' + E(b.rel) + '">' + E(b.rel) + ' (built-in)</option>').join('') + t.user_types.map(x => '<option value="' + E(x.id) + '">' + E(x.name) + '</option>').join('') + '</select> ' +
      'To <select id="ld-dk">' + opts + '</select> <input id="ld-di" size="22" placeholder="id or verse"> <input id="ld-note" placeholder="Note (optional)" size="16"> <button id="ld-save">Save link</button> <button id="ld-cancel">Cancel</button></div>';
    const host = $('#lib-view') || $('#drawer-body');
    host.prepend(box);
    if (srcKind) { $('#ld-sk').value = srcKind; $('#ld-si').value = srcId; }
    $('#ld-dk').value = 'verse';
    $('#ld-cancel').onclick = () => box.remove();
    $('#ld-save').onclick = async () => {
      try {
        await J('api/relations/link', { rel_id: $('#ld-rel').value, src: { kind: $('#ld-sk').value, id: $('#ld-si').value }, dst: { kind: $('#ld-dk').value, id: $('#ld-di').value }, note: $('#ld-note').value });
        box.remove(); msg('Link saved.');
        if (state.tab === 'rels') viewRels();
        decorateReader();
      } catch (e) { msg(e.message, true); alert(e.message); }
    };
  }

  // ---------- Reader markers (toggle, subtle) ----------
  async function decorateReader() {
    const rows = [...document.querySelectorAll('#reader-body tr[data-o]')];
    document.querySelectorAll('.lib-marker').forEach(m => m.remove());
    const roll = $('#lib-rollup'); if (roll) roll.remove();
    if (!state.markersOn || !rows.length) return;
    const ids = rows.map(r => r.dataset.o);
    const p = ids[0].split('.');
    try {
      const r = await J('api/library/markers?osis=' + encodeURIComponent(ids.join(',')) + '&book=' + encodeURIComponent(p[0]) + '&chapter=' + encodeURIComponent(p[1]));
      rows.forEach(row => {
        const m = r.markers[row.dataset.o]; if (!m) return;
        const vn = row.querySelector('td.vn'); if (!vn) return;
        const s = document.createElement('button');
        s.type = 'button'; s.className = 'lib-marker'; s.dataset.o = row.dataset.o;
        s.title = 'Your material here: ' + m.chunks + ' library chunk(s), ' + m.links + ' of your link(s)';
        s.textContent = '◦' + m.total;
        s.onclick = async ev => { ev.stopPropagation(); await open('verse'); await viewVerse(row.dataset.o); };
        vn.appendChild(s);
      });
      if (r.rollup && (r.rollup.chunks || r.rollup.links)) {
        const d = document.createElement('div'); d.id = 'lib-rollup'; d.className = 'lib-rollup dim';
        const mapped = Object.keys(r.rollup.by_mapped_relation || {}).map(k => k + ': ' + r.rollup.by_mapped_relation[k]).join(', ');
        d.textContent = 'Your material in this chapter: ' + r.rollup.chunks + ' library chunks, ' + r.rollup.links + ' of your links' + (mapped ? ' (' + mapped + ')' : '');
        const rb = $('#reader-body'); rb.parentNode.insertBefore(d, rb);
      }
    } catch (e) { /* library optional */ }
  }

  function addButtons() {
    const tb = $('#titlebar');
    if (tb && !$('#library-btn')) {
      const b = document.createElement('button'); b.id = 'library-btn'; b.type = 'button'; b.textContent = 'Content Library';
      b.title = 'Browse and organize documents you imported, and your relationships';
      b.onclick = () => open('docs');
      tb.insertBefore(b, $('#help-btn'));
    }
    const tools = $('#reader-title') ? $('#reader-title').parentNode : null;
    if (!$('#lib-marker-toggle')) {
      const t = document.createElement('button'); t.type = 'button'; t.id = 'lib-marker-toggle'; t.className = 'lib-toggle';
      t.textContent = 'My material: off'; t.title = 'Show subtle markers where your library chunks and links attach to verses';
      t.setAttribute('aria-pressed', 'false');
      t.onclick = () => { state.markersOn = !state.markersOn; t.textContent = 'My material: ' + (state.markersOn ? 'on' : 'off'); t.setAttribute('aria-pressed', String(state.markersOn)); try { localStorage.setItem('lib_markers', state.markersOn ? '1' : '0'); } catch (e) {} decorateReader(); };
      try { if (localStorage.getItem('lib_markers') === '1') { state.markersOn = true; t.textContent = 'My material: on'; t.setAttribute('aria-pressed', 'true'); } } catch (e) {}
      const anchor = $('#side-tabs');
      if (anchor) anchor.parentNode.insertBefore(t, anchor);
      else if (tools) tools.appendChild(t);
    }
    if (!$('#lib-verse-btn') && $('#side-tabs')) {
      const b = document.createElement('button'); b.type = 'button'; b.id = 'lib-verse-btn'; b.dataset.lib = 'verse'; b.textContent = 'My library';
      b.title = 'Library chunks and your links anchored to the current verse';
      b.onclick = async () => { await open('verse'); };
      $('#side-tabs').appendChild(b);
    }
  }

  // entity cards and relationship drawers: show "your link" entries
  async function decorateEntity() {
    const body = $('#drawer-body');
    if (!body || $('#library-btn') == null) return;
    const idEl = body.querySelector('[data-entity-id], [data-oid]');
    const oid = body.dataset.libEntity || (idEl ? (idEl.dataset.entityId || idEl.dataset.oid) : null);
    if (!oid || body.querySelector('.lib-entity-links')) return;
    try {
      const r = await J('api/relations/links?kind=entity&id=' + encodeURIComponent(oid));
      if (!r.links.length) return;
      const d = document.createElement('div'); d.className = 'lib-entity-links';
      d.innerHTML = '<h4>Your links</h4>' + linksHtml(r.links);
      body.appendChild(d); wireLinks(d, () => { d.remove(); decorateEntity(); });
    } catch (e) {}
  }

  // cross-reference tab and Passage network drawer: list your links anchored to that verse, labelled "your link"
  async function decorateVerseViews() {
    const xb = $('#xref-body');
    const sel = currentVerse();
    if (xb && sel && /^[1-3A-Za-z]+\.\d+\.\d+$/.test(sel)) {
      try {
        const r = await J('api/library/verse?osis=' + encodeURIComponent(sel));
        let box = xb.querySelector('.lib-xref-links');
        if (!r.links.length) { if (box) box.remove(); }
        else {
          if (!box || box.dataset.o !== sel) { if (box) box.remove(); box = document.createElement('div'); box.className = 'lib-xref-links lib-entity-links'; box.dataset.o = sel; xb.appendChild(box); }
          box.innerHTML = '<h4>Your links for ' + E(refLabel(sel)) + '</h4>' + linksHtml(r.links);
          wireLinks(box, () => { box.remove(); decorateVerseViews(); });
        }
      } catch (e) {}
    }
    const title = $('#drawer-title'), db = $('#drawer-body');
    if (title && db && /^Passage network/.test(title.textContent || '')) {
      const inp = db.querySelector('#vz-nv'); const osis = inp && inp.value.trim();
      if (osis) {
        try {
          const r = await J('api/library/verse?osis=' + encodeURIComponent(osis));
          let box = db.querySelector('.lib-net-links');
          if (!r.links.length) { if (box) box.remove(); }
          else {
            if (!box || box.dataset.o !== osis) { if (box) box.remove(); box = document.createElement('div'); box.className = 'lib-net-links lib-entity-links'; box.dataset.o = osis; db.appendChild(box); }
            box.innerHTML = '<h4>Your links for ' + E(refLabel(osis)) + '</h4>' + linksHtml(r.links);
            wireLinks(box, () => { box.remove(); decorateVerseViews(); });
          }
        } catch (e) {}
      }
    }
  }

  window.BELibrary = { open, openDoc, viewVerse, decorateReader, linkDialog, state };
  window.addEventListener('DOMContentLoaded', () => {
    addButtons();
    // remember which entity the drawer card shows, so "your link" entries can be added to it
    if (window.BEApp && typeof BEApp.showEntity === 'function' && !BEApp.showEntity._libWrapped) {
      const orig = BEApp.showEntity;
      const wrapped = function (o) { const r = orig.apply(this, arguments); const db = $('#drawer-body'); if (db) { const id = o && o.object && o.object.id; if (id) db.dataset.libEntity = id; else delete db.dataset.libEntity; } return r; };
      wrapped._libWrapped = true; BEApp.showEntity = wrapped;
    }
    const db0 = $('#drawer-body');
    if (db0) new MutationObserver(() => { if (!db0.querySelector('.lib-entity-links') && db0.dataset.libEntity && !db0.textContent.includes('Ontology entry')) delete db0.dataset.libEntity; }).observe(db0, { childList: true });
    const rb = $('#reader-body');
    if (rb) new MutationObserver(() => { clearTimeout(rb._libT); rb._libT = setTimeout(decorateReader, 120); }).observe(rb, { childList: true });
    const db = $('#drawer-body');
    if (db) new MutationObserver(() => setTimeout(decorateEntity, 150)).observe(db, { childList: true });
    const xb = $('#xref-body');
    if (xb) new MutationObserver(() => { clearTimeout(xb._libT); xb._libT = setTimeout(decorateVerseViews, 150); }).observe(xb, { childList: true });
    if (db) new MutationObserver(() => { clearTimeout(db._libV); db._libV = setTimeout(decorateVerseViews, 200); }).observe(db, { childList: true });
    const dt = $('#drawer-title');
    if (dt) new MutationObserver(() => setTimeout(decorateVerseViews, 250)).observe(dt, { childList: true, characterData: true, subtree: true });
  });
})();
