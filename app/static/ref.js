/* Bible Explorer reference reader (static/ref.js). One docked panel with tabs: Wikipedia | Easton | Smith | ISBE | Hitchcock (name meaning) | Nave | Torrey.
   Public API: BERef.open({id, name, type, tab}), BERef.openWiki(title), BERef.openEntry(id), BERef.search(q), BERef.buttons(entity) -> HTML.
   Any element with data-ref-open (+ data-id / data-name / data-type / data-tab) opens it, also inside map popups (handled in the capture phase).
   Wikipedia text arrives sanitized from our own server (no scripts, links stay inside the reader). Dictionaries are public domain, 1865-1915, shown as interpretation.
   Copyrighted sites are link-outs only (open in your browser, never fetched). */
(function () {
const $ = s => document.querySelector(s), E = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const J = async u => { const r = await fetch(u); const d = await r.json().catch(() => ({ error: 'bad response' })); if (!r.ok && !d.error) d.error = 'HTTP ' + r.status; return d; };
// BE-8 (the owner): the Bible dictionaries and encyclopedias are the primary sources; Wikipedia is a separate button, not a tab.
const TABS = [['isbe', 'ISBE'], ['easton', 'Easton'], ['smith', 'Smith'], ['tyndale', 'Tyndale'], ['cathen', 'Catholic Encyclopedia'], ['schaffd', 'Schaff'], ['amtract', 'American Tract Society'], ['nave', 'Nave'], ['hitchcock', 'Hitchcock (name meaning)'], ['torrey', 'Torrey']];
const STUDY = ['studybible', 'Study Bible'];
const SUMMARY = ['summary', 'Summary'];   // BE-10: first tab: a short summary of the encyclopedias, with an "Ask local AI" box
const R = { hist: [], i: -1, src: null, asks: {} };
function build() {
  if ($('#ref-panel')) return;
  const el = document.createElement('div'); el.id = 'ref-panel'; el.hidden = true;
  el.innerHTML = `<div class="ph"><button type="button" id="ref-mapback" title="Back to the map side panel (stop list or place card)">← Back</button><span id="ref-title">Reference</span><span class="sp"></span>
    <form id="ref-sform" class="row"><input id="ref-q" placeholder="Search the dictionaries" size="20"><button>Search</button></form><button id="ref-wiki" class="wikibtn" title="Wikipedia (separate source: written by volunteers, CC BY-SA)">Wikipedia</button><button id="ref-wide" title="Wider / narrower">⇔</button><button id="ref-close" title="Close (Esc)">✕</button></div>
    <div id="ref-tabs" class="reftabs"></div><div id="ref-body" class="pb"></div><div id="ref-foot" class="src"></div>`;
  document.body.appendChild(el);
  $('#ref-close').onclick = close;
  $('#ref-wide').onclick = () => el.classList.toggle('wide');
  $('#ref-wiki').onclick = openWikiForCurrent;
  $('#ref-sform').onsubmit = ev => { ev.preventDefault(); const q = $('#ref-q').value.trim(); if (q) search(q); };
  el.addEventListener('click', onClick);
  document.addEventListener('keydown', ev => { if (ev.key === 'Escape' && !el.hidden && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName || '')) close(); });
}
function close() { const p = $('#ref-panel'); if (p) p.hidden = true; if (R.host && R.host.onClose) R.host.onClose(); }
function push(st) { R.hist = R.hist.slice(0, R.i + 1); R.hist.push(st); R.i = R.hist.length - 1; show(); }
function go(d) { const n = R.i + d; if (n < 0 || n >= R.hist.length) return; R.i = n; show(); }
async function sources() {
  if (!R.src) {
    R.src = await J('api/ref/sources');
    for (const s of (R.src.sources || [])) {     // BE-10: a newly imported encyclopedia/dictionary gets its tab with no code change
      if (['dictionary', 'encyclopedia', 'names', 'topical', 'topic'].includes(s.kind) && !TABS.some(t => t[0] === s.id)) TABS.push([s.id, String(s.name || s.id).replace(/\s*\(.*$/, '').replace(/['’]s\b.*$/, '')]);
    }
  }
  return R.src;
}
function srcName(id) { const s = (R.src && R.src.sources || []).find(x => x.id === id); return s ? s.name : id; }
/* ---------- entry points ---------- */
async function open(o) {
  build(); const p = $('#ref-panel'); p.hidden = false; $('#ref-body').innerHTML = '<p class="wait">Loading…</p>'; await sources();
  const q = new URLSearchParams(); if (o.id) q.set('id', o.id); if (o.name) q.set('name', o.name); if (o.type) q.set('type', o.type);
  const card = await J('api/ref/entity?' + q); if (card.error) { push({ kind: 'msg', title: o.name || 'Reference', msg: card.error }); return; }
  await loadStudy(card.id);
  const have = s => s === 'wikipedia' ? !!card.wikipedia : (s === 'studybible' || s === 'details' || s === 'summary') ? true : card.entries.some(e => e.source_id === s);
  const best = (TABS.find(t => have(t[0])) || TABS[0])[0];   // ISBE, then Easton, Smith, Nave, Hitchcock, Torrey
  let tab = o.tab === 'wikipedia' ? 'wikipedia' : (o.tab && o.tab !== 'dict' && have(o.tab) ? o.tab : 'summary');   // BE-10: Summary is the first, default tab (best = first dictionary with an entry, kept as the fallback)
  if (tab === 'summary' && !card.id && !card.entries.length) tab = best;
  push({ kind: 'entity', card, tab, entry: null });
}
function openWikiForCurrent() {           // BE-8: the separate Wikipedia button in the header
  const st = R.hist[R.i];
  if (st && st.kind === 'entity') { const c = st.card; push({ kind: 'wiki', title: (c.wikipedia && c.wikipedia.title) || c.label.replace(/\s*\([^)]*\)\s*$/, ''), card: c, back: c.label }); return; }
  if (st && st.kind === 'entry' && st.e) { push({ kind: 'wiki', title: st.e.title, back: st.e.title }); return; }
  const q = $('#ref-q').value.trim(); push({ kind: 'search', q: q || '' });
}
function openWiki(title) { build(); $('#ref-panel').hidden = false; push({ kind: 'wiki', title, tab: 'wikipedia' }); }
async function openEntry(id) { build(); $('#ref-panel').hidden = false; await sources(); const e = await J('api/ref/entry?id=' + id); push(e.error ? { kind: 'msg', title: 'Reference', msg: e.error } : { kind: 'entry', e, tab: e.source }); }
function search(q) { build(); $('#ref-panel').hidden = false; $('#ref-q').value = q; push({ kind: 'search', q }); }
function buttons(o, cls) {
  const a = ` data-ref-open data-id="${E(o.id || '')}" data-name="${E(o.label || o.name || '')}" data-type="${E(o.type || '')}"`;
  return `<span class="refbtns ${cls || ''}"><button class="refbtn refmain"${a} data-tab="dict" title="Bible dictionaries and encyclopedias: ISBE, Easton, Smith, Nave, Hitchcock, Torrey (public domain, 1865-1915), plus ESV Study Bible notes">Reference</button><span class="refsep" aria-hidden="true"></span><button class="refbtn wikibtn"${a} data-tab="wikipedia" title="Wikipedia article (separate source: written by volunteers, CC BY-SA)">Wikipedia</button></span>`;
}
/* ---------- rendering ---------- */
function setTabs(card, active, extra) {
  const bar = $('#ref-tabs'); if (!card) { bar.innerHTML = extra || ''; return; }
  const lead = R.host && R.details && R.details.id === card.id ? [['details', 'Details']] : [];   // BE-8: in-map drawer: place details (verses, sites, journeys)
  // BE-50: hide sources that have no entries at all in this copy (e.g. Tyndale, left out of the public version), and the Study Bible tab when no study data is loaded
  const present = id => { const ss = (R.src && R.src.sources) || []; const s = ss.find(x => x.id === id); return !!s && (s.n_entries == null || s.n_entries > 0); };
  const shownTabs = TABS.filter(t => present(t[0]) || (card.entries || []).some(e => e.source_id === t[0]));
  const studyHas = R.study && R.study.id === card.id && ((R.study.notes || []).length + (R.study.articles || []).length + (R.study.media || []).length) > 0;
  bar.innerHTML = [SUMMARY].concat(lead, shownTabs, studyHas ? [STUDY] : []).map(([id, nm]) => { const n = id === 'details' || id === 'summary' ? 1 : id === 'studybible' ? ((R.study.notes || []).length + (R.study.articles || []).length + (R.study.media || []).length) : card.entries.filter(e => e.source_id === id).length;
    return `<button data-rtab="${id}" class="${id === active ? 'on' : ''}" ${n ? '' : 'data-none="1"'} title="${n ? '' : (id === 'wikipedia' ? 'No Wikipedia article is linked (we link only when sure). You can search it.' : 'No linked entry in this work')}">${nm}${id !== 'wikipedia' && id !== 'summary' && n ? ' <i>' + n + '</i>' : ''}</button>`; }).join('');
}
async function show() {
  const st = R.hist[R.i]; if (!st) return; build();
  const body = $('#ref-body'); $('#ref-foot').innerHTML = '';
  if (st.kind === 'msg') { $('#ref-title').textContent = st.title; setTabs(null); body.innerHTML = `<p class="dim">${E(st.msg)}</p>`; return; }
  if (st.kind === 'search') return showSearch(st);
  if (st.kind === 'wiki') { $('#ref-title').textContent = 'Wikipedia: ' + st.title; setTabs(st.card || null, 'wikipedia'); return showWiki(st.title, st.card || null); }   // BE-8: dictionary tabs stay reachable; no history back button
  if (st.kind === 'entry') { $('#ref-title').textContent = st.e.title + ' · ' + srcName(st.e.source).split(' (')[0]; setTabs(null, '', '<button class="on">' + E(srcName(st.e.source).split(' (')[0]) + '</button>'); return showEntry(st.e, null); }
  const c = st.card;
  if (!c) { if (st.kind === 'verse') { $('#ref-title').textContent = st.label || st.ref; setTabs(null); return showVerse(st); } return; }
  $('#ref-title').textContent = c.label + (c.type ? ' (' + c.type + ')' : ''); setTabs(c, st.tab);
  if (st.tab === 'wikipedia') { if (c.wikipedia) $('#ref-title').textContent = 'Wikipedia: ' + c.wikipedia.title; return showWiki(c.wikipedia && c.wikipedia.title, c); }
  if (st.tab === 'summary') return showSummary(c, st);
  if (st.tab === 'studybible') return showStudy(c);
  if (st.tab === 'details' && R.host && R.details && R.details.id === c.id) { $('#ref-body').innerHTML = R.details.html; $('#ref-foot').innerHTML = R.details.foot || ''; return; }
  if (st.tab === 'verse') { $('#ref-title').textContent = st.label || st.ref; setTabs(c, 'verse'); return showVerse(st); }
  const list = c.entries.filter(e => e.source_id === st.tab);
  if (!list.length) { body.innerHTML = `<p class="dim">No entry in ${E(srcName(st.tab))} is linked to ${E(c.label)}. Links are made only when the entry clearly names this person, place or group.</p>` + linkouts(c); return; }
  const cur = st.entry && list.find(e => e.entry_id === st.entry) || list[0]; const e = await J('api/ref/entry?id=' + cur.entry_id); if (R.hist[R.i] !== st) return;
  const chips = list.length > 1 ? `<div class="chips">${list.map(x => `<a class="chip ${x.entry_id === cur.entry_id ? 'on' : ''}" data-entry="${x.entry_id}">${E(x.title)}</a>`).join('')}</div>` : '';
  showEntry(e, c, cur, chips);
}
function siteName(u) {   // BE-9: the footer link names the site the entry came from (CrossWire, Wikisource, Tyndale Open Resources, GitHub/CCEL), not always CrossWire
  try { const h = new URL(u).hostname.replace(/^www\./, ''); if (/crosswire\.org$/.test(h)) return 'CrossWire'; if (/wikisource\.org$/.test(h)) return 'Wikisource'; if (/tyndaleopenresources\.com$/.test(h)) return 'Tyndale Open Resources'; if (/github\.com$/.test(h)) return 'Source on GitHub (CCEL edition)'; return h || 'Source'; } catch (_) { return 'Source'; } }
function warn(txt) { return `<div class="lbl interp">${E(txt)}</div>`; }
async function showEntry(e, card, link, chips) {
  const body = $('#ref-body');
  const lk = link ? `<details class="why"><summary>Why this entry is linked to ${E(card.label)}: ${E(link.method)}, confidence ${(+link.confidence).toFixed(2)}</summary><div class="dim">${E(link.evidence)}</div></details>` : '';
  const tail = e.entities.length ? `<h4>Also linked to</h4><div class="chips">${e.entities.map(x => `<a class="chip ent" data-oid="${E(x.object_id)}" title="${E(x.method + ' ' + (+x.confidence).toFixed(2))}">${E(x.label)} <span class="dim">${E(x.type)}</span></a>`).join('')}</div>` : '';
  body.innerHTML = warn(e.label) + (chips || '') + `<h3 class="rt">${E(e.title)} <span class="dim">${E(e.author)}, ${E(e.year)}</span></h3>` + lk +
    `<div class="refbody" data-source="${E(e.source)}">${e.html}</div>${tail}` + (card ? linkouts(card) : '');
  $('#ref-foot').innerHTML = E(e.attribution) + ` License: ${E(e.license)}. Module version ${E(e.version || '')}. <a href="${E(e.source_url)}" target="_blank" rel="noopener noreferrer">${E(siteName(e.source_url))} ↗</a>`;
  body.scrollTop = 0;
}
/* ---------- BE-10: Summary tab + entity-scoped "Ask local AI" ---------- */
const mdLite = t => E(t).replace(/\[([^\[\]]*\d{1,3}:\d{1,3}[^\[\]]*)\]/g, (m, inner) => { let book = ''; return '[' + inner.split(/\s*;\s*/).map(part => {
    const mm = part.match(/^((?:[1-3] )?[A-Z][A-Za-z]+(?: (?:of )?[A-Z][a-z]+)*) (\d{1,3}:\d{1,3})/); if (mm) book = mm[1];
    const v = mm ? mm[1] + ' ' + mm[2] : (book && /^\d{1,3}:\d{1,3}/.test(part) ? book + ' ' + part.match(/^\d{1,3}:\d{1,3}/)[0] : null);
    return v ? `<a class="bref" data-osis="${v}">${part}</a>` : part; }).join('; ') + ']'; }).replace(/\*\*([^*\n]+)\*\*/g, '<b>$1</b>').replace(/^\s*#{1,4}\s+(.*)$/gm, '<b>$1</b>').replace(/\n/g, '<br>');
async function showSummary(c, st) {
  const body = $('#ref-body'); body.innerHTML = '<p class="wait">Loading…</p>';
  const d = c.id ? await J('api/ref/summary?id=' + encodeURIComponent(c.id)) : { available: false };
  if (R.hist[R.i] !== st) return;
  const names = (d.sources || []).find(x => x.style === 'names');
  const tagBtn = t => { const x = (d.sources || []).find(y => y.tag === t); return x ? `<a class="stag" data-src="${E(x.id)}" title="Open the ${E(t)} tab">${E(t)}</a>` : E(t); };
  const meaning = d.meaning ? `<p class="sm-meaning"><b>Name meaning</b> (${tagBtn(names ? names.tag : 'Hitchcock')}): ${E(d.meaning)}</p>` : '';
  const verses = (d.verses || []).length ? `<div class="sm-verses"><span class="dim">Key verses:</span> ${d.verses.map(v => `<a class="bref" data-osis="${E(v.osis)}">${E(v.label)}</a>`).join(' · ')}</div>` : '';
  const used = (d.used || []).length ? `<div class="sm-used dim">Drawn from: ${d.used.map(tagBtn).join(', ')}</div>` : '';
  const study = R.study && R.study.id === c.id && ((R.study.notes || []).length + (R.study.articles || []).length + (R.study.media || []).length) ? `<div class="sm-study dim">ESV Study Bible notes, articles and maps about this are in the <a href="#" data-rtab="studybible">Study Bible</a> tab (private, not summarized here).</div>` : '';
  const main = d.available ? `<div class="sm-text">${d.html}</div>` : `<p class="dim">No dictionary entry is linked to ${E(c.label)}, so there is nothing to summarize. You can still ask the local AI below; it will use the verses and the data about it.</p>`;
  const prev = R.asks[c.id || c.label];
  body.innerHTML = `${d.note ? `<div class="lbl interp sm-note">${E(d.note)}</div>` : ''}<h3 class="rt sm-h">${E(c.label)} <span class="dim">${E(c.type || '')}</span></h3>${meaning}${main}${d.caveat ? `<div class="dim sm-cav">${E(d.caveat)}</div>` : ''}${verses}${used}${study}
    <div class="sm-ask"><h4>Ask local AI about ${E(c.label)}</h4>
    <div class="dim">It reads every dictionary entry linked to this ${E((c.type || 'entry').toLowerCase())}, its key verses and the data about it${R.study && R.study.id === c.id && ((R.study.notes || []).length + (R.study.articles || []).length + (R.study.media || []).length) ? ', and the ESV Study Bible notes on this computer' : ''}, and cites what it uses.</div>
    <form id="sm-form" class="sm-form"><textarea id="sm-q" rows="2" maxlength="500" placeholder="e.g. What do the sources say about ${E(c.label)}'s family? Where do they disagree?">${prev ? E(prev.q) : ''}</textarea>
    <div class="row"><button id="sm-go">Ask local AI</button> <button type="button" id="sm-stop" hidden>Stop</button> <select id="sm-model-sel" class="model-sel" title="AI model for asking about this entry. Your choice is remembered."></select> <span class="dim" id="sm-state"></span></div></form>
    <div id="sm-out">${prev ? prev.html : ''}</div></div>`;
  $('#sm-form').onsubmit = ev => { ev.preventDefault(); askEntity(c, st); };
  if (window.BEModels) BEModels.fill($('#sm-model-sel'), 'entity');   // BE-16
  $('#sm-q').addEventListener('keydown', ev => { if (ev.key === 'Enter' && !ev.shiftKey) { ev.preventDefault(); askEntity(c, st); } });
  body.scrollTop = 0;
}
async function askEntity(c, st) {
  const qi = $('#sm-q'), out = $('#sm-out'); const q = qi.value.trim(); if (!q) return;
  const key = c.id || c.label; if (R.ask) { try { R.ask.abort(); } catch (e) {} }
  const ab = R.ask = new AbortController(); $('#sm-go').disabled = true; $('#sm-stop').hidden = false; $('#sm-stop').onclick = () => ab.abort();
  const t0 = Date.now(); const prog = window.BEProgress ? BEProgress.start($('#sm-wait'), {initial: "Gathering this entry's sources…"}) : null;   // BE-21: live progress
  out.innerHTML = '<p class="wait" id="sm-wait">Gathering this entry\'s sources…</p><div class="ans" id="sm-live"></div>'; let live = '', pack = null, fin = null, err = null;
  try {
    const entModel = window.BEModels ? BEModels.send('entity') : undefined;
    const entHeaders = { 'Content-Type': 'application/json' };
    if (window.BEGrok) Object.assign(entHeaders, await BEGrok.turnHeaders());   // BE-43: Grok CLI mode only
    const r = await fetch('api/ai/ask', { method: 'POST', headers: entHeaders, credentials: 'same-origin', signal: ab.signal,
      body: JSON.stringify({ question: q, entity: { id: c.id || '', label: c.label, type: c.type || '' }, deep: false, model: entModel, context: { enabled: false } }) });
    if (!r.ok) { let m = 'Request failed (' + r.status + ')'; try { const j = await r.json(); if (j && j.error) m = j.error; } catch (e) {} throw new Error(m); }
    const rd = r.body.getReader(), dec = new TextDecoder(); let buf = '';
    for (;;) { const { done, value } = await rd.read(); if (done) break; buf += dec.decode(value, { stream: true }); let i;
      while ((i = buf.indexOf('\n')) >= 0) { const l = buf.slice(0, i); buf = buf.slice(i + 1); if (!l.trim()) continue; const ev = JSON.parse(l);
        if (ev.t === 'pack') { pack = ev; if (prog) prog.setPrefix(`${ev.entity ? ev.entity.entries + ' dictionary entries' : 'Sources'}, ${ev.snippets.length} items`); }
        else if (ev.t === 'tok') { live += ev.s; const el = $('#sm-live'); if (el) el.textContent = live; }
        else if (ev.t === 'progress' || ev.t === 'thinking' || ev.t === 'timing') { if (prog) prog.event(ev); }
        else if (ev.t === 'error') err = ev.error; else if (ev.t === 'final') fin = ev; } }
  } catch (e) { if (e.name !== 'AbortError') err = e.message; }
  if (prog) prog.stop(); const g = $('#sm-go'); if (g) { g.disabled = false; $('#sm-stop').hidden = true; const s = $('#sm-state'); if (s) s.textContent = ''; }
  if (R.hist[R.i] !== st && !$('#sm-out')) return;
  let html;
  if (err) html = `<p class="err">${E(err)}</p>`;
  else if (!fin) html = '<p class="dim">Stopped.</p>';
  else {
    const chips = pack && pack.ref_sources && pack.ref_sources.length ? `<div class="dim refsrcs">Dictionary entries read: ${pack.ref_sources.map(x => { const sid = String(x.id).split(':')[1]; return `<a class="chip" data-askentry="${x.entry_id}" data-src="${E(sid)}">${E(x.label.replace(/^reference work: /, '').replace(/ \(interpretation\)$/, ''))}</a>`; }).join(' ')}</div>` : '';
    const dropped = (fin.dropped || []).length ? `<div class="dim">${fin.dropped.length} sentence(s) were removed because the citation check could not support them.</div>` : '';
    const flagged = (fin.flagged || []).length ? `<details class="flag-l"><summary>Not cited, check these (${fin.flagged.length})</summary><ul>${fin.flagged.map(x => `<li>${E(x.sentence)}</li>`).join('')}</ul></details>` : '';
    const study = pack && pack.entity && pack.entity.study_notes ? `<div class="dim">Used ${pack.entity.study_notes} ESV Study Bible note(s) from this computer.</div>` : '';
    html = (fin.backend_notice ? `<div class="grok-note warn backend-notice" role="status">${E(fin.backend_notice)}</div>` : '') + `<div class="lbl interp">${E(fin.label || 'AI draft (local model)')}</div>${fin.model ? `<div class="dim turnstat">model ${E(fin.model)}${fin.model_note ? ' · ' + E(fin.model_note) : ''}</div>` : ''}<div class="ans">${mdLite(fin.text || '')}</div>${dropped}${flagged}${study}${chips}`;
    R.asks[key] = { q, html };
  }
  const o2 = $('#sm-out'); if (o2) o2.innerHTML = html;
  { const sm = prog && prog.summary ? prog.summary() : ''; if (sm && fin && o2) o2.insertAdjacentHTML('beforeend', `<div class="dim turnstat timing">${E(sm)}</div>`); }
}
async function loadStudy(id) {            // BE-8: private ESV Study Bible notes / articles / maps for this person, place or group
  R.study = null; if (!id) return;
  try { const d = await J('api/geo/place-study?id=' + encodeURIComponent(id)); if (d && d.available) R.study = d; } catch (e) { R.study = null; }
}
async function showVerse(st) {            // BE-8: a verse opened from the map, shown in the drawer (ESV; KJV only where the ESV has no verse)
  const body = $('#ref-body'); body.innerHTML = '<p class="wait">Loading…</p>';
  let items = []; try { items = (await J('api/vtext?osis=' + encodeURIComponent(st.ref))).items || []; } catch (e) {}
  if (R.hist[R.i] !== st) return;
  if (!st.label && items[0] && items[0].ref) $('#ref-title').textContent = items[0].ref;
  const trs = [...new Set(items.map(x => x.translation))].join('+') || 'ESV';
  const lab = st.label || (items[0] && items[0].ref) || st.ref;
  body.innerHTML = `<div class="md-verse"><b>${E(lab)}</b> <span class="dim">(${E(trs)})</span></div>` +
    (items.length ? items.map(x => `<div class="md-verse">${items.length > 1 ? '<sup>' + E(x.ref.replace(/^.*?(\d+:\d+).*$/, '$1')) + '</sup> ' : ''}${E((x.text || '').replace(/^¶\s*/, ''))}</div>`).join('') : '<p class="dim">No verse text found.</p>') +
    `<p class="row"><a href="#" data-openreader="${E(st.ref.split('-')[0])}">Open in reader</a></p>`;
}
async function openVerse(osis, label, card) {   // BE-8: used by the in-map drawer
  build(); $('#ref-panel').hidden = false;
  if (card && card.id) await loadStudy(card.id);
  push({ kind: 'verse', ref: osis, label, card: card || null, tab: 'verse' });
}
function setDetails(d) { R.details = d || null; }
function studyHtml(d) {
  if (!d) return '<p class="dim">The ESV Study Bible is not on this computer.</p>';
  const notes = (d.notes || []).map(n => `<div class="md-note"><a class="bref" data-osis="${E(n.start_osis)}"><b>${E(n.range)}</b></a>${n.title ? ' · ' + E(n.title) : ''} <span class="dim">${E(n.kind)}</span><div class="sbtext">${E(n.text)}</div></div>`).join('');
  const arts = (d.articles || []).map(a => `<div class="md-note"><a href="#" class="sbart" data-art="${E(a.id)}" data-sec="${E(a.section_id || '')}"><b>${E(a.title)}</b></a>${a.snip ? `<div class="dim">${E(a.snip)}</div>` : ''}</div>`).join('');
  const media = (d.media || []).map(m => m.has_image
    ? `<div class="mcard" data-media="${E(m.id)}" title="${E(m.title)}"><img loading="lazy" src="media/${encodeURIComponent(m.id)}" alt=""><div class="mc-t">${E(m.title || m.id)} <span class="dim">${E(m.kind || '')}</span></div></div>`
    : `<div class="mcard sbchart" data-chart="${E(m.id)}" title="${E(m.title)}"><div class="mc-t">▦ ${E(m.title || m.id)} <span class="dim">${E(m.kind || '')}${m.table_text ? ' · chart' : ' · no image'}</span></div></div>`).join('');
  return `<div class="lbl interp">ESV Study Bible (Crossway): private, on this computer only. Notes and articles are Crossway's interpretation, not Scripture.</div>` +
    `<h4>Study notes that mention ${E(d.label)}${d.notes_total > (d.notes || []).length ? ` <span class="dim">(first ${(d.notes || []).length} of ${d.notes_total})</span>` : ''}</h4>` + (notes || '<p class="dim">No study note is linked.</p>') +
    `<h4>Articles that name “${E(d.label_searched || d.label)}”</h4>` + (arts || '<p class="dim">No article matches.</p>') +
    `<h4>Maps and images that depict ${E(d.label)}</h4>` + (media ? `<div class="mgrid">${media}</div>` : '<p class="dim">No map or image is linked.</p>');
}
async function showStudy(c) {
  const body = $('#ref-body');
  if (!R.study || R.study.id !== c.id) await loadStudy(c.id);
  body.innerHTML = studyHtml(R.study);
  $('#ref-foot').innerHTML = 'ESV Study Bible © Crossway. Private local copy: do not share or publish.';
  body.scrollTop = 0;
}
function linkouts(c) {
  const L = c.linkouts || []; if (!L.length) return '';
  return `<h4>Read more on other sites</h4><div class="lbl interp">These sites are copyrighted: links open in your browser. The app never copies or stores their text.</div>` + L.map(x => `<div class="lo"><a href="${E(x.url)}" target="_blank" rel="noopener noreferrer">${E(x.name)} ↗</a> <span class="dim">${E(x.note)}</span></div>`).join('');
}
async function showWiki(title, card) {
  const body = $('#ref-body'), st = R.hist[R.i];
  if (!title) {
    const nm = card ? card.label.replace(/\s*\([^)]*\)|\s+\d+$/g, '') : '';
    body.innerHTML = `<p class="dim">No Wikipedia article is linked to ${E(card ? card.label : 'this')} (an article is linked only when it is clearly the same person, place or thing).</p>` + (nm ? `<p><button id="wk-search" data-q="${E(nm)}">Search Wikipedia for “${E(nm)}”</button></p>` : '') + `<div id="wk-res"></div>` + (card ? linkouts(card) : '');
    return;
  }
  body.innerHTML = '<p class="wait">Fetching from Wikipedia…</p>';
  const a = await J('api/wiki/article?title=' + encodeURIComponent(title)); if (R.hist[R.i] !== st) return;
  if (a.error) { body.innerHTML = `<p class="dim">${E(a.error)}</p>` + (a.open_url ? `<p><a href="${E(a.open_url)}" target="_blank" rel="noopener noreferrer">Open on Wikipedia ↗</a></p>` : '') + (card ? linkouts(card) : ''); return; }
  const w = card && card.wikipedia && card.wikipedia.title.toLowerCase() === a.title.toLowerCase() ? card.wikipedia : null;
  const why = w ? `<details class="why"><summary>Why this article: ${E(w.method)}, confidence ${(+w.confidence).toFixed(2)}${w.qid ? ' · ' + E(w.qid) : ''}</summary><div class="dim">${E(w.evidence)}</div></details>` : '';
  body.innerHTML = warn('Wikipedia is written by volunteers and changes. It is not Scripture and not a verified study source; read it as background and check the verses.') + `<h3 class="rt">${E(a.title)}</h3>` + (a.note ? `<div class="dim">${E(a.note)}</div>` : '') + why +
    `<div class="wikibody">${a.html}</div>` + (card ? linkouts(card) : '');
  $('#ref-foot').innerHTML = `${E(a.attribution)} <a href="${E(a.url)}" target="_blank" rel="noopener noreferrer">Open on Wikipedia ↗</a> · <a href="${E(a.history_url)}" target="_blank" rel="noopener noreferrer">Authors ↗</a> · <a href="${E(a.license_url)}" target="_blank" rel="noopener noreferrer">${E(a.license)}</a>`;
  body.scrollTop = 0;
}
async function showSearch(st) {
  const body = $('#ref-body'); $('#ref-title').textContent = 'Search: ' + st.q; setTabs(null, '', '<button class="on">Search</button>'); body.innerHTML = '<p class="wait">Searching…</p>';
  const [r, f] = await Promise.all([J('api/ref/search?q=' + encodeURIComponent(st.q)), J('api/ref/find?q=' + encodeURIComponent(st.q))]); if (R.hist[R.i] !== st) return;
  const ents = (f.entities || []).map(x => `<a class="chip ent" data-oid="${E(x.id)}">${E(x.label)} <span class="dim">${E(x.type)} · ${x.mentions} verses</span></a>`).join('');
  body.innerHTML = warn('Dictionaries from 1865-1915: dated scholarship, read as interpretation.') + (ents ? `<h4>People, places and groups</h4><div class="chips">${ents}</div>` : '') +
    `<h4>Dictionary entries for “${E(st.q)}”</h4>` + (r.results && r.results.length ? r.results.map(x => `<div class="sr"><a data-entry="${x.id}" class="srt">${E(x.title)}</a> <span class="dim">${E(x.source_name.split(' (')[0])}, ${x.year}</span><div class="sn">${E(x.snippet)}</div></div>`).join('') : '<p class="dim">No entry matches.</p>') +
    `<p><button id="wk-search" data-q="${E(st.q)}">Also search Wikipedia titles for “${E(st.q)}”</button></p><div id="wk-res"></div>`;
}
/* ---------- events ---------- */
async function onClick(ev) {
  const t = ev.target;
  const tab = t.closest('[data-rtab]'); if (tab) { const st = R.hist[R.i];
    if (st && st.kind === 'entity') { st.tab = tab.dataset.rtab; st.entry = null; show(); }
    else if (st && st.card) push({ kind: 'entity', card: st.card, tab: tab.dataset.rtab, entry: null });   // BE-8: from Wikipedia / verse view back to a dictionary tab
    return; }
  if (t.closest('[data-rback]')) { go(-1); return; }
  const w = t.closest('a.wlink'); if (w) { ev.preventDefault(); const st = R.hist[R.i]; push({ kind: 'wiki', title: w.dataset.title, back: st.kind === 'entity' ? st.card.label : st.kind === 'wiki' ? st.title : undefined }); return; }
  const sg = t.closest('a.stag[data-src]'); if (sg) { ev.preventDefault(); const st = R.hist[R.i]; if (st && st.kind === 'entity') { st.tab = sg.dataset.src; st.entry = null; show(); } return; }   // BE-10: a source tag in the summary jumps to that dictionary's tab
  const ae = t.closest('a.chip[data-askentry]'); if (ae) { ev.preventDefault(); const st = R.hist[R.i]; if (st && st.kind === 'entity') { st.tab = ae.dataset.src; st.entry = +ae.dataset.askentry; show(); } return; }
  const en = t.closest('[data-entry]'); if (en) { ev.preventDefault(); const st = R.hist[R.i], id = +en.dataset.entry; if (st.kind === 'entity' && en.classList.contains('chip')) { st.entry = id; show(); } else openEntry(id); return; }
  const o = t.closest('a.ent[data-oid]'); if (o) { ev.preventDefault(); open({ id: o.dataset.oid }); return; }
  const x = t.closest('a.xref'); if (x) { ev.preventDefault(); const src = x.closest('[data-source]')?.dataset.source; const r = await J(`api/ref/key?source=${src}&q=${encodeURIComponent(x.dataset.key)}`); if (r.entries && r.entries[0]) openEntry(r.entries[0].id); else x.title = 'No entry with that name in this work'; return; }
  const b = t.closest('a.bref'); if (b) { ev.preventDefault();
    if (!/^[1-3]?[A-Za-z]+\.\d+\.\d+/.test(b.dataset.osis || '')) { const v = await J('api/vtext?osis=' + encodeURIComponent(b.dataset.osis || '')); if (v.items && v.items[0]) b.dataset.osis = v.items[0].osis; else return; }   // BE-10: "John 3:16" from an AI answer -> osis
    if (window.BEMapDrawer && BEMapDrawer.mapOpen()) { BERef_openVerseInPlace(b.dataset.osis); return; }   // BE-8: never leave the map
    if (window.beGoto) window.beGoto(b.dataset.osis); return; }
  const sa = t.closest('a.sbart'); if (sa) { ev.preventDefault(); const st = R.hist[R.i]; const a = (await J('api/article?id=' + encodeURIComponent(sa.dataset.art))).article; if (!a) return;
    const body = $('#ref-body'); body.innerHTML = `<p><a href="#" class="sbback" data-card="${st && st.card ? '1' : ''}">← Study Bible list</a></p><div class="lbl interp">ESV Study Bible article (Crossway; interpretation). Private, this computer only.</div><h3 class="rt">${E(a.title)}</h3>` +
      a.sections.map(x => `<h4 id="sec-${E(x.id)}">${E(x.title || '')}</h4><div class="sbtext">${E(x.text)}</div>`).join('');
    const sec = sa.dataset.sec && document.getElementById('sec-' + sa.dataset.sec); if (sec) sec.scrollIntoView({ block: 'start' }); else body.scrollTop = 0; return; }
  if (t.closest('a.sbback')) { ev.preventDefault(); const st = R.hist[R.i]; if (st && st.card) { st.tab = 'studybible'; show(); } return; }
  const md = t.closest('.mcard[data-media]'); if (md) { ev.preventDefault(); const body = $('#ref-body'); const img = md.querySelector('img');
    body.insertAdjacentHTML('afterbegin', `<div class="sbview"><p><a href="#" class="sbclose">✕ Close image</a></p><img src="${E(img ? img.getAttribute('src') : '')}" alt=""><div class="dim">${E(md.title)} · ESV Study Bible © Crossway, private</div></div>`); body.scrollTop = 0; return; }
  const ch = t.closest('.mcard[data-chart]'); if (ch) { ev.preventDefault(); const d = R.study || {}; const m = (d.media || []).find(x => x.id === ch.dataset.chart); const body = $('#ref-body');
    body.insertAdjacentHTML('afterbegin', `<div class="sbview"><p><a href="#" class="sbclose">✕ Close chart</a></p><h3 class="rt">${E(m ? m.title : '')}</h3><div class="sbtext">${E(m && m.table_text ? m.table_text : 'This chart has no image or text stored.')}</div><div class="dim">ESV Study Bible © Crossway, private</div></div>`); body.scrollTop = 0; return; }
  if (t.closest('a.sbclose')) { ev.preventDefault(); t.closest('.sbview').remove(); return; }
  const s = t.closest('#wk-search'); if (s) {
    const box = $('#wk-res'); box.innerHTML = '<p class="wait">Asking Wikipedia…</p>'; const r = await J('api/wiki/search?q=' + encodeURIComponent(s.dataset.q));
    box.innerHTML = r.error ? `<p class="dim">${E(r.error)}</p>` : (r.results.length ? r.results.map(x => `<div><a class="wlink" data-title="${E(x.title)}">${E(x.title)}</a></div>`).join('') : '<p class="dim">No article found.</p>'); return;
  }
}
document.addEventListener('click', ev => { const a = ev.target.closest && ev.target.closest('[data-entry-open]'); if (a) { ev.preventDefault(); openEntry(+a.dataset.entryOpen); } });
document.addEventListener('click', ev => {                       // capture phase: also works inside Leaflet popups, which stop click propagation
  const b = ev.target.closest && ev.target.closest('[data-ref-open]'); if (!b) return; ev.preventDefault(); ev.stopPropagation();
  const tab = b.dataset.tab === 'dict' ? '' : b.dataset.tab;   // BE-8: '' = the best dictionary (ISBE, Easton, Smith, Nave, Hitchcock, Torrey)
  const o = { id: b.dataset.id || '', name: b.dataset.name || '', type: b.dataset.type || '', tab };
  if (window.BEMapDrawer && BEMapDrawer.mapOpen()) BEMapDrawer.open(Object.assign({ kind: 'entity' }, o));   // BE-8: while the map is open, reference buttons open the in-map drawer
  else open(o);
}, true);
function BERef_openVerseInPlace(osis) { openVerse(osis, null, currentCard()); }
/* ---------- BE-8: hosting the reference reader inside the in-map drawer ---------- */
function hostIn(container, opts) {
  build(); const p = $('#ref-panel');
  if (container) { container.appendChild(p); p.classList.add('hosted'); p.hidden = false; R.host = opts || {}; }
  else { if (p.parentElement !== document.body) document.body.appendChild(p); p.classList.remove('hosted'); R.host = null; }
  const bb = $('#ref-mapback'); if (bb) bb.onclick = () => { if (R.host && R.host.onBack) R.host.onBack(); };
}
function currentCard() { const st = R.hist[R.i]; return st && st.card || null; }
window.BERef = { open, openWiki, openEntry, search, buttons, close, hostIn, currentCard, openVerse, setDetails, state: () => R.hist[R.i] };
document.addEventListener('DOMContentLoaded', () => { const b = $('#ref-btn'); if (b) b.onclick = () => { build(); $('#ref-panel').hidden = false; if (!R.hist.length) push({ kind: 'msg', title: 'Reference', msg: 'Search the public-domain dictionaries above, or open a person, place or group to read the dictionaries (ISBE, Easton, Smith, Nave, Hitchcock, Torrey) ' + (window.S && S.meta && S.meta.esv_local ? 'and the ESV Study Bible' : '') + '; Wikipedia has its own button.' }); else show(); }; });
})();
