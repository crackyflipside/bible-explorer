// Bible Explorer UI (plain JS, no framework). State lives in the URL hash: #ref=John 3&sel=John.3.16&tr=KJV,WEB,ESV&ask=...
'use strict';
const $ = s => document.querySelector(s), esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const api = async (p) => { const r = await fetch('api/' + p, {credentials: 'same-origin'}); const j = await r.json(); if (!r.ok) throw new Error(j.error || r.status); return j; };
const S = { names: true, meta: null, books: [], ref: 'John 3', sel: null, tr: ['ESV'], passage: null, abort: null, loadSeq: 0 };   // BE-8: ESV alone and divine names on by default
let TR_ALL = ['KJV', 'ASV', 'WEB', 'ESV', 'AIT'];   // BE-47: AIT = AI Translation (machine, from Hebrew/Greek + KJV)
function readHash() { const h = new URLSearchParams(location.hash.slice(1)); if (h.get('ref')) S.ref = h.get('ref'); if (h.get('sel')) S.sel = h.get('sel'); if (h.get('tr')) S.tr = h.get('tr').split(',').filter(t => TR_ALL.includes(t)); if (h.has('names')) S.names = h.get('names') === '1'; return h; }
// BE-8: remembered choices (localStorage). Precedence: explicit URL hash (tr=, names=) > saved choice > default (ESV alone, divine names on).
function lsGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
function lsSet(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
function applySavedChoices(h) {
  const esv = !!(S.meta && S.meta.esv_local), def = esv ? ['ESV'] : ['KJV'];
  if (esv) TR_ALL = ['ESV', 'KJV', 'ASV', 'WEB', 'AIT'];
  else TR_ALL = TR_ALL.filter(t => t !== 'ESV');   // BE-50: no ESV on this computer (public copy): do not offer an ESV column that only says "ESV slot: off
  if (!h.get('tr')) { const saved = (lsGet('bible_tr') || '').split(',').filter(t => TR_ALL.includes(t)); S.tr = saved.length ? saved : def; }
  else S.tr = TR_ALL.filter(t => S.tr.includes(t));
  if (!S.tr.length) S.tr = def;
  if (!h.has('names')) { const n = lsGet('bible_names'); S.names = n === null ? true : n === '1'; }
}
function renderTrBoxes() {
  $('#tr-boxes').innerHTML = TR_ALL.map(t => `<label title="${esc((S.meta.translations.find(x => x.id === t) || {}).name)}"><input type="checkbox" value="${t}" ${S.tr.includes(t) ? 'checked' : ''}> ${t}</label>`).join('') +
    `<label title="Hebrew names of God in each verse, from STEPBible TAHOT Strong's tags (open data). Not the Names of God Bible text."><input type="checkbox" id="names-box" ${S.names ? 'checked' : ''}> Divine names</label>`;
}
function saveChoices() { lsSet('bible_tr', S.tr.join(',')); lsSet('bible_names', S.names ? '1' : '0'); }
function writeHash() { const h = new URLSearchParams(); h.set('ref', S.ref); if (S.sel) h.set('sel', S.sel); h.set('tr', S.tr.join(',')); h.set('names', S.names ? '1' : '0'); history.replaceState(null, '', '#' + h.toString()); }
function label(osis) { const [b, c, v] = osis.split('.'); const bk = S.books.find(x => x.osis === b); return (bk ? bk.name : b) + ' ' + c + ':' + v; }

async function init() {
  const saved = localStorage.getItem('bible_theme'); const th = (saved === 'dark' || saved === 'light') ? saved : 'light';   // BE-20: light unless the user picked a theme (ignore the browser/Windows dark preference)
  document.documentElement.dataset.theme = th;
  const h = readHash();
  [S.meta, {books: S.books}] = await Promise.all([api('meta'), api('books')]);
  const viewSt = window.BEView ? await BEView.beforeInit() : null;   // BE-22: restore the last view (unless the URL names a passage)
  applySavedChoices(h);
  renderTrBoxes();
  $('#tr-boxes').onchange = () => { S.tr = [...document.querySelectorAll('#tr-boxes input:checked')].map(i => i.value).filter(v => TR_ALL.includes(v)); if (!S.tr.length) S.tr = S.meta.esv_local ? ['ESV'] : ['KJV']; S.names = $('#names-box').checked; saveChoices(); load(); renderTrBoxes(); };
  $('#st-data').textContent = `Data schema ${S.meta.schema_version} · built ${S.meta.built_at} · ${S.meta.counts.verses.toLocaleString()} KJV verses · ${S.meta.counts.words.toLocaleString()} Hebrew/Greek words · ${S.meta.counts.xrefs.toLocaleString()} cross references`;
  if (S.meta.ontology) $('#st-data').textContent += ` · ontology db: ${Object.keys(S.meta.ontology.tables).length} tables`;
  if (S.meta.esv_local) $('#st-data').textContent += ` · ESV Study Bible (private): ${S.meta.esv_local.verses.toLocaleString()} verses, ${S.meta.esv_local.notes.toLocaleString()} notes, ${S.meta.esv_local.media} images`;
  if (!S.meta.esv_local && $('#search-input')) { $('#search-input').placeholder = (window.BEI18N && BEI18N.t) ? BEI18N.t('Search words (KJV)') : 'Search words (KJV)'; $('#search-input').dataset.i18nPlaceholder = 'Search words (KJV)'; }   // BE-50
  $('#gallery-btn').hidden = !S.meta.esv_local; $('#gallery-btn').onclick = () => openGallery(''); $('#gallery-btn2').onclick = () => openGallery('');
  document.addEventListener('click', ev => { const a = ev.target.closest('a.art-open'); if (a) { ev.preventDefault(); openArticle(a.dataset.id); } });
  $('#art-form').onsubmit = async ev => { ev.preventDefault(); const q = $('#art-q').value.trim(); if (!q) { $('#art-body').dataset.loaded = ''; S.artBook = null; return articles(S.passage.book.osis); }
    const r = await api('articles/search?q=' + encodeURIComponent(q)); $('#art-body').dataset.loaded = '';
    $('#art-body').innerHTML = r.items.length ? r.items.map(x => `<div class="note art"><a href="#" class="art-open" data-id="${esc(x.article_id)}">${esc(x.title)}</a><div class="dim">${esc(x.snip)}</div></div>`).join('') : '<p class="dim">No articles match.</p>'; };
  updateBanner(); initAskResize(); initPanelResize();
  $('#side-tabs').onclick = ev => { const b = ev.target.closest('button[data-tab]'); if (!b) return; S.tab = b.dataset.tab; showTab(); };
  if (['xref-panel', 'notes-panel', 'comm-panel', 'media-panel', 'ents-panel', 'art-panel'].includes(h.get('tab'))) S.tab = h.get('tab');
  showTab();
  if (S.meta.esv_local) { $('#esv-chip').textContent = 'ESV Study Bible (local)'; $('#esv-chip').className = 'chip ok'; $('#esv-chip').title = S.meta.esv_local.source + ', imported ' + S.meta.esv_local.imported_at + ' (private, this PC only)'; }
  else { $('#esv-chip').textContent = 'ESV: not on this computer'; $('#esv-chip').className = 'chip warn'; $('#esv-chip').title = 'The private ESV Study Bible import is not on this computer.'; }   // BE-8: no API cache counts
  buildTree(); health();
  $('#ref-form').onsubmit = ev => { ev.preventDefault(); S.ref = $('#ref-input').value.trim() || S.ref; S.sel = null; load(); };
  $('#search-form').onsubmit = ev => { ev.preventDefault(); search($('#search-input').value); };
  $('#xref-votes').onchange = () => S.sel && xrefs(S.sel);
  $('#ask-form').onsubmit = ev => { ev.preventDefault(); ask($('#ask-input').value); };
  $('#ask-new').onclick = () => openConv(null); $('#ask-convs').onchange = () => openConv($('#ask-convs').value || null);
  $('#ask-del').onclick = async () => { if (!S.conv) return; await fetch('api/conversations/delete', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({id: S.conv})}); openConv(null); };
  updateCtxChip(); loadConvs(); bindScope();
  $('#ask-stop').onclick = () => S.abort && S.abort.abort();
  $('#theme-btn').onclick = () => { const t = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark'; document.documentElement.dataset.theme = t; localStorage.setItem('bible_theme', t); };
  $('#help-btn').onclick = openHelp; $('#drawer-close').onclick = () => { $('#drawer').hidden = true; $('#drawer').classList.remove('wide'); }; $('#sources-link').onclick = ev => { ev.preventDefault(); openSources(); };
  // BE-36: a changed URL hash (typed or pasted link, browser Back/Forward) opens that passage and keeps every panel in step
  window.addEventListener('hashchange', () => { const h = new URLSearchParams(location.hash.slice(1)); const ref = h.get('ref'); if (!ref) return;
    const sel = h.get('sel') || null; if (ref === S.ref && sel === (S.sel || null) && !S.viewSearch) return;
    S.ref = ref; S.sel = sel; load(); });
  document.addEventListener('keydown', ev => { if (ev.key === 'F1') { ev.preventDefault(); openHelp(); } if (ev.key === 'Escape') $('#drawer').hidden = true; });
  await load();
  if (window.BEView) await BEView.afterInit(viewSt);   // BE-22
  if (h.get('ask')) { $('#ask-input').value = h.get('ask'); ask(h.get('ask')); }
  if (h.get('gallery') !== null && S.meta.esv_local) openGallery(h.get('gallery'));
  if (h.get('help')) { openHelp(); $('#help-q').value = h.get('help'); helpAsk(h.get('help')); }
}
function buildTree() {
  let html = '';
  for (const t of ['OT', 'NT']) { html += `<div class="tg">${t === 'OT' ? 'Old Testament' : 'New Testament'}</div>`; for (const b of S.books.filter(x => x.testament === t)) html += `<div class="bk" data-b="${b.osis}">${esc(b.name)}</div><div class="chs" data-for="${b.osis}" hidden></div>`; }
  $('#book-tree').innerHTML = html;
  $('#book-tree').onclick = ev => { const bk = ev.target.closest('.bk'); const ch = ev.target.closest('.chs a');
    if (ch) { S.ref = ch.dataset.r; S.sel = null; load(); return; }
    if (bk) { const box = document.querySelector(`.chs[data-for="${bk.dataset.b}"]`); const b = S.books.find(x => x.osis === bk.dataset.b);
      if (!box.innerHTML) box.innerHTML = Array.from({length: b.chapters}, (_, i) => `<a data-r="${esc(b.name)} ${i + 1}">${i + 1}</a>`).join(''); box.hidden = !box.hidden; } };
}
async function health() {
  await BEModels.fill($('#ask-model-sel'), 'ask');
  try { const s = await api('ai/status'); const c = $('#ai-chip');
    if (window.BEGrok) { try { await BEGrok.fetchStatus(); } catch (e) {} }   // BE-43: backend status = file check only
    if (s.reachable && s.model_installed) { c.textContent = 'Local AI: ' + s.model; c.className = 'chip ok'; c.title = `Ollama ${s.version} at ${s.ollama_url}; model ${s.model} installed`; }
    else { c.textContent = 'Local AI: ' + (s.reachable ? 'model missing' : 'offline'); c.className = 'chip bad'; c.title = s.error || ''; }
    const activeAsk = BEModels.chosen('ask') || s.model;
    $('#ask-model').textContent = activeAsk + (s.reachable ? ' (local)' : ' (offline)');
    if (window.BEGrok) BEGrok.updateAll();
  } catch (e) { $('#ai-chip').textContent = 'Local AI: error'; }
}
async function load() {
  const seq = ++S.loadSeq;   // BE-36: a slower earlier load must not overwrite a later one
  S.viewSearch = false;
  writeHash(); $('#ref-input').value = S.ref; $('#reader-body').innerHTML = '<p class="wait">Loading…</p>';
  let p; try { p = await api('passage?ref=' + encodeURIComponent(S.ref) + '&tr=' + S.tr.join(',') + (S.names ? '&names=1' : '')); } catch (e) { if (seq === S.loadSeq) $('#reader-body').innerHTML = `<p class="err">${esc(e.message)}</p>`; return; }
  if (seq !== S.loadSeq) return;
  S.passage = p; $('#reader-title').textContent = S.ref; $('#crumb').textContent = '› ' + p.book.name;
  if (window.BEBridges) { BEBridges.updateBookHeaderButtons(p.book); setTimeout(() => BEBridges.decorateReaderTimeline(p.book.osis, p.chapter || (p.verses && p.verses[0] ? p.verses[0].chapter : 1)), 60); }
  document.querySelectorAll('.bk').forEach(b => b.classList.toggle('on', b.dataset.b === p.book.osis));
  const trs = p.translations; const esvOn = trs.includes('ESV');
  let html = '<table class="rd"><thead><tr><th></th>' + trs.map(t => `<th>${t}${t === 'ESV' ? ' <span class="dim">(ESV)</span>' : ''}</th>`).join('') + (p.names ? '<th title="Hebrew divine names: STEPBible TAHOT (CC BY), by extended Strong number. Under each: its usual Greek rendering in the Septuagint (Swete, public domain) and Latin rendering in the Clementine Vulgate (public domain); NT-origin names show their Hebrew in the Delitzsch Hebrew New Testament. Hover a name for the example verse and sources.">Divine names</th>' : '') + '</tr></thead><tbody>';
  for (const v of p.verses) {
    if (p.titles && p.titles[v.osis]) html += `<tr class="ptitle"><td></td><td colspan="${trs.length + (p.names ? 1 : 0)}">${esc(p.titles[v.osis])} <span class="dim">(ESV title)</span></td></tr>`;
    html += `<tr data-o="${v.osis}" class="${v.osis === S.sel ? 'sel' : ''}"><td class="vn">${v.osis.split('.').slice(1).join(':')}${v.xrefs ? `<br><span class="xc" title="cross references">⇄${v.xrefs}</span>` : ''}</td>`;
    for (const t of trs) {
      const tx = v.text[t];
      if (t === 'ESV') html += `<td class="esv">${tx ? esc(tx) + ' <span class="dim">(ESV)</span>' : `<span class="off">${esc(p.esv.enabled ? (p.esv.error ? '—' : '—') : 'ESV slot: off')}</span>`}</td>`;
      else html += `<td>${tx ? esc(tx.replace(/^¶\s*/, '')) : '<span class="off">—</span>'}</td>`;
    }
    if (p.names) html += `<td class="dn">${(p.names[v.osis] || []).map(n => `<span class="dnc${n.origin === 'NT' ? ' nt' : ''}" title="${esc([`${n.strong} · ${n.translit} · gloss: ${n.gloss}`, n.origin === 'NT' ? 'Greek NT divine-name word layer (STEPBible TAGNT Strong\'s).' : '', n.caveat || '', dnTitle(n.eq, p.names_eq_sources)].filter(Boolean).join('\n'))}">${dnChipHead(n)}${dnEqChip(n, p.names_eq_sources)}</span>`).join(' ') || '<span class="off">—</span>'}</td>`;
    html += '</tr>';
  }
  $('#reader-body').innerHTML = html + '</tbody></table>' + (p.truncated ? '<p class="dim">Showing the first verses only.</p>' : '');
  if (window.BEBridges) { const tr0 = document.querySelector('#reader-body tr[data-o]'); if (tr0) { const ps = tr0.dataset.o.split('.'); BEBridges.decorateReaderTimeline(ps[0], parseInt(ps[1] || '1', 10)); } }
  $('#reader-note').textContent = `${p.verses.length} verses · ${trs.filter(t => t !== 'ESV').join(', ')} public domain` + (p.esv.local && esvOn ? ' · ESV from your ESV Study Bible (private)' : '');
  passageMedia(); updateCtxChip(); articles(p.book.osis); interpPassage(); altNotesMarks();
  const n = $('#esv-notice'); n.hidden = !esvOn;
  if (esvOn) n.innerHTML = p.esv.enabled ? (p.esv.error ? `<b>ESV:</b> ${esc(p.esv.error)}<br>` : '') + `${esc(p.esv.notice)} <a href="${p.esv.link}" target="_blank" rel="noopener">www.esv.org</a>`
                                         : `<b>ESV slot (off):</b> ${esc(p.esv.why_off)} When on, ESV text comes live from api.esv.org, at most ${p.esv.cache_cap} verses are kept on this PC, and each page shows the copyright notice and a link to <a href="https://www.esv.org" target="_blank" rel="noopener">www.esv.org</a>.`;
  $('#reader-body').onclick = ev => { const ib = ev.target.closest('a.ibadge'); if (ib) { ev.stopPropagation(); openInterp(ib.dataset.interp); return; } const tr = ev.target.closest('tr[data-o]'); if (tr) select(tr.dataset.o); };
  syncVersePanels();
}
// ---- BE-36: the verse the side panels describe. A selected verse counts only if it is inside the passage now shown;
// otherwise (chapter opened from the Books list, Prev/Next, Go box, history, a link that did not set the verse) the panels follow the first verse shown.
function panelVerse() {
  const vs = (S.passage && S.passage.verses) || [];
  if (!vs.length) return null;
  if (S.sel && vs.some(v => v.osis === S.sel)) return S.sel;
  return vs[0].osis;
}
function syncVersePanels() {
  const vs = (S.passage && S.passage.verses) || [];
  if (S.sel && vs.length && !vs.some(v => v.osis === S.sel)) { S.sel = null; writeHash(); }   // drop a selection left over from another passage
  const pv = panelVerse();
  if (!pv) return;
  S.panelVerse = pv;
  if (S.sel) select(S.sel, true); else { xrefs(pv); words(pv); notes(pv); updateCtxChip(); }
}
// scripture link in a study note / media caption: open its chapter and select its first verse
function citeGo(ref) {
  const r = String(ref || '').replace(/[\u2013\u2014]/g, '-').replace(/-.*$/, '').trim();
  S.ref = r.replace(/:\d+$/, '');
  const m = r.match(/^(.*) (\d+):(\d+)$/); const b = m && S.books.find(x => x.name === m[1]);
  S.sel = b ? `${b.osis}.${m[2]}.${m[3]}` : null;
  load();
}
// ---- BE-13: Greek (Septuagint, Swete) and Latin (Clementine Vulgate) equivalents beside each Hebrew divine name in the reader's Divine names column.
function dnRefLabel(r) { return r ? label(r) : ''; }
function dnTitle(e, srcs) {
  if (!e) return '';
  const S0 = (srcs && srcs.sources) || {}; const L = [];
  const one = (k, lab) => (e[k] || []).filter(x => x.text || x.note).forEach(x => {
    const ed = x.edition === 'gnt' ? S0.gnt : S0[k === 'greek' ? 'lxx' : k === 'latin' ? 'vulgate' : 'delitzsch'];
    L.push(`${lab}: ${x.text || '(none)'}${x.translit && x.translit !== x.text ? ' (' + x.translit + ')' : ''}${x.ref ? ' · ' + dnRefLabel(x.ref) + (x.edition_ref ? ' [' + x.edition_ref + ']' : '') : ''} · ${dnStatusText(x.status)}${x.note ? ' · ' + x.note : ''}${ed ? '\n   Source: ' + ed : ''}`);
  });
  one('greek', e.origin === 'NT' ? 'Greek (New Testament)' : 'Greek (Septuagint, Swete)');
  one('latin', 'Latin (Clementine Vulgate)');
  one('hebrew_nt', 'Hebrew (Delitzsch Hebrew NT)');
  if (e.note) L.push('Note: ' + e.note);
  if (srcs && srcs.psalm_numbering_note && JSON.stringify(e).includes('edition_ref')) L.push(srcs.psalm_numbering_note);
  return L.join('\n');
}
function dnStatusText(st) { return st === 'verified' ? 'checked in the edition' : st === 'unverified_vs_swete' ? 'NT Greek, not checked against Swete' : 'UNVERIFIED'; }
function dnStatusBadge(st, chip) { if (st === 'verified') return chip ? '' : '<span class="dn-ok">checked</span>'; if (st === 'unverified_vs_swete') return chip ? '' : '<span class="dn-unv" title="Greek of the New Testament (SBLGNT); the Septuagint does not include the NT">NT, not checked in Swete</span>'; return '<span class="dn-unv" title="Not verified against the chosen edition">unverified</span>'; }
function dnEqLines(e, srcs, compact, nt) {
  if (!e) return '';
  const rows = [];
  const fmt = (list, cls, tag, pair) => {
    const xs = (list || []).filter(x => x.text || x.status === 'unverified');
    if (!xs.length) return;
    const main = xs[0]; const varies = xs.length > 1;
    let h = `<span class="dn-k">${tag}</span> `;
    h += pair ? dnPair(main, cls) : (main.text ? `<span class="${cls}">${esc(main.text)}</span>` : `<span class="dn-none">no equivalent</span>`);
    if (main.status === 'unverified') h += ` <span class="dn-unv" title="Not verified against the chosen edition">unverified</span>`;
    if (varies && compact) h += ` <span class="dn-var" title="${esc('Also: ' + xs.slice(1).map(x => (x.translit && x.translit !== x.text && pair ? x.translit + ' ' : '') + x.text + (x.ref ? ' (' + dnRefLabel(x.ref) + ')' : '')).join('; '))}">varies</span>`;
    else if (varies) h += ` <span class="dn-var">varies: ${xs.slice(1).map(x => pair ? dnPair(x, cls) : `<span class="${cls}">${esc(x.text)}</span>`).join(', ')}</span>`;
    rows.push(`<span class="dn-eq">${h}</span>`);
  };
  if (nt) { fmt(e.hebrew_nt, 'heb', 'Heb', true); fmt(e.latin, 'lat', 'Lat', false); }
  else { fmt(e.greek, 'grk', 'Gk', true); fmt(e.latin, 'lat', 'Lat', false); }
  return rows.join('');
}
function dnEqChip(n, srcs) {
  if (!n.eq) return '';
  // BE-13b: OT chips: Greek then Latin under the Hebrew header. NT chips: Hebrew (Delitzsch) then Latin under the Greek header.
  return `<span class="dn-eqs">${dnEqLines(n.eq, srcs, true, n.origin === 'NT')}</span>`;
}
// BE-13b: header = bold transliteration + original script ("YHWH יְהוָה" / NT "Kyrios κύριος")
function dnChipHead(n) {
  if (n.origin === 'NT') return `<b>${esc(n.name)}</b> <span class="grk dn-hdr">${esc(n.greek || '')}</span>`;
  return `<b>${esc(n.name)}</b> <span class="heb">${esc(n.hebrew)}</span>`;
}
function dnPair(x, cls) {   // bold transliteration + script, like the Hebrew header
  if (!x.text) return '<span class="dn-none">no equivalent</span>';
  const t = x.translit && x.translit !== x.text ? `<b>${esc(x.translit)}</b> ` : '';
  return `${t}<span class="${cls}">${esc(x.text)}</span>`;
}

function dnEqCard(e) {          // BE-13: equivalents table on a Names-of-God ontology entry
  const srcs = {sources: e.sources || {}, psalm_numbering_note: e.psalm_numbering_note || ''};
  const S0 = e.sources || {};
  const ref = x => x.ref ? `<a class="cite" data-ref="${esc(dnRefLabel(x.ref))}">${esc(dnRefLabel(x.ref))}</a>${x.edition_ref ? ` <span class="dim">[${esc(x.edition_ref)}]</span>` : ''}` : '';
  const rowsOf = (list, cls, lab, srcKey) => (list || []).map((x, i) => `<tr><td class="dn-k">${i ? '' : lab}</td><td>${x.text ? (cls !== 'lat' && x.translit && x.translit !== x.text ? `<b>${esc(x.translit)}</b> ` : '') + `<span class="${cls}">${esc(x.text)}</span>` : '<span class="dn-none">no equivalent in this edition</span>'}</td><td>${ref(x)}</td><td>${dnStatusBadge(x.status)}${x.note ? ` <span class="dim">${esc(x.note)}</span>` : ''}</td></tr>`).join('');
  const used = new Set();
  let body = rowsOf(e.greek, 'grk', e.origin === 'NT' ? 'Greek (New Testament)' : 'Greek (Septuagint)', 'x');
  if (e.origin === 'NT') { body += rowsOf(e.hebrew_nt, 'heb', 'Hebrew (Delitzsch Hebrew NT)'); body += rowsOf(e.latin, 'lat', 'Latin (Clementine Vulgate)'); }   // BE-13b: NT card order Greek, Hebrew, Latin
  else body += rowsOf(e.latin, 'lat', 'Latin (Clementine Vulgate)');
  const srcLines = [];
  if ((e.greek || []).length) srcLines.push(e.origin === 'NT' ? S0.gnt : S0.lxx);
  if ((e.latin || []).length) srcLines.push(S0.vulgate);
  if ((e.hebrew_nt || []).length) srcLines.push(S0.delitzsch);
  const ps = JSON.stringify(e).includes('edition_ref') && e.psalm_numbering_note ? `<div class="dim">${esc(e.psalm_numbering_note)}</div>` : '';
  return `<div class="dn-card"><h4>Greek and Latin equivalents</h4><table class="dn-eqt"><tbody>${body}</tbody></table>` +
    (e.note ? `<div class="dim">${esc(e.note)}</div>` : '') + ps +
    `<div class="src">${srcLines.filter(Boolean).map(esc).join('<br>')}</div></div>`;
}

function select(osis, noscroll) {
  S.sel = osis; S.panelVerse = osis; writeHash(); document.querySelectorAll('table.rd tr').forEach(r => r.classList.toggle('sel', r.dataset.o === osis));
  const row = document.querySelector(`tr[data-o="${osis}"]`); if (row && !noscroll) row.scrollIntoView({block: 'nearest'});
  xrefs(osis); words(osis); notes(osis); updateCtxChip();
  if (window.BEBridges) { const parts = (osis || '').split('.'); BEBridges.loadCommentary(osis, parts[0], parseInt(parts[1] || '1', 10)); BEBridges.updateActiveVerseMedia(osis); }
}
// ---- signed-update result from the launcher (installed / rejected / failed), shown once per event
async function updateBanner() {
  let r; try { r = await api('update-status'); } catch (e) { return; }
  const st = r.status; if (!st || localStorage.getItem('bible_update_seen') === st.at) return;
  const d = document.createElement('div'); d.className = 'upd-banner ' + (st.state === 'installed' ? 'ok' : 'bad');
  d.innerHTML = `<b>${st.state === 'installed' ? 'Update installed' : 'Update not installed'}</b> ${esc(st.message)} <span class="dim">(${esc(st.at)})</span> <button type="button">OK</button>`;
  d.querySelector('button').onclick = () => { localStorage.setItem('bible_update_seen', st.at); d.remove(); };
  document.body.prepend(d);
}
// ---- ESV Study Bible articles (private db)
async function articles(book) {
  if (!S.meta.esv_local) return; if (S.artBook === book && $('#art-body').dataset.loaded) return; S.artBook = book;
  const r = await api('articles?book=' + encodeURIComponent(book)); if (S.artBook !== book) return; if (!r.available) { $('#art-body').innerHTML = '<p class="dim">Articles need the merged ESV Study Bible db (esvsb-2.0).</p>'; return; }
  const bk = r.items.filter(a => a.book === book), rest = r.items.filter(a => a.book !== book);
  $('#art-title').textContent = `${r.items.length} articles`; $('#art-body').dataset.loaded = '1';
  $('#art-body').innerHTML = `<div class="lbl interp">${esc(r.label)}</div>` + (bk.length ? '<h4>For this book</h4>' + bk.map(artRow).join('') : '') + '<h4>All articles</h4>' + rest.map(artRow).join('');
  const b = document.querySelector('#side-tabs button[data-tab="art-panel"]'); if (b) b.textContent = 'Articles' + (bk.length ? ` (${bk.length})` : '');
}
function artRow(a) { return `<div class="note art" data-id="${esc(a.id)}"><a href="#" class="art-open" data-id="${esc(a.id)}">${esc(a.title)}</a> <span class="dim">${esc(a.kind.replace(/_/g, ' '))} · ${a.sections} sections</span></div>`; }
async function openArticle(id) {
  const r = await api('article?id=' + encodeURIComponent(id)); const a = r.article;
  $('#drawer').hidden = false; $('#drawer').classList.add('wide'); $('#drawer-title').textContent = a.title;
  $('#drawer-body').innerHTML = `<div class="lbl interp">${esc(r.label)}</div>` + a.sections.map(s => `<h4>${esc(s.title || '')}</h4><div class="art-text">${esc(s.text)}</div>`).join('') + '<div class="src">ESV Study Bible © 2008 Crossway. Private, this PC only.</div>';
}
function showTab() { const t = S.tab || 'xref-panel'; document.querySelectorAll('#side-tabs button').forEach(b => b.classList.toggle('on', b.dataset.tab === t)); document.querySelectorAll('#side .tabp').forEach(p => p.hidden = p.id !== t);
  document.querySelectorAll('#side-tabs button[data-tab="notes-panel"],#side-tabs button[data-tab="media-panel"],#side-tabs button[data-tab="art-panel"]').forEach(b => b.hidden = !S.meta.esv_local);
  const eb = document.querySelector('#side-tabs button[data-tab="ents-panel"]'); if (eb) eb.hidden = !S.meta.ontology; }
const ENT_LABEL = {person: 'People', place: 'Places', event: 'Events', group: 'Groups', theme: 'Themes', divine: 'Names of God', covenant: 'Covenants', prophecy: 'Prophecies'};
async function entities() {
  if (!S.meta.ontology) return; const ref = S.ref; const r = await api('ontology/passage?ref=' + encodeURIComponent(ref)); if (ref !== S.ref) return; $('#ents-title').textContent = ref;
  let h = `<div class="lbl interp">${esc(r.label)}</div>`;
  if (r.passages.length) h += '<h4>Study-Bible outline (Crossway)</h4>' + r.passages.map(p => `<div class="note esv-outline"><span class="nk dim">${esc(p.subtype)}</span> ${esc(p.label)} <span class="dim">${esc(p.s)}–${esc(p.e)}</span></div>`).join('');
  for (const t of Object.keys(ENT_LABEL)) { const L = (r.entities[t] || []); if (!L.length) continue;
    h += `<h4>${ENT_LABEL[t]}</h4><div class="chips">` + L.map(e => `<a class="chip ent${e.interp ? ' idiff' : ''}" data-id="${esc(e.id)}" title="${esc(e.source_id + ' · ' + e.method)}${e.interp ? ' · interpretations differ' : ''}">${e.interp ? '<span class="ib">⚖</span> ' : ''}${esc(e.label)} <span class="dim">${e.n}</span></a>`).join('') + '</div>'; }
  if (r.tables.length) h += '<h4>Charts and tables (text, Crossway)</h4>' + r.tables.map(t => `<details><summary>${esc(t.title)} <span class="dim">${esc(t.kind)}</span></summary><pre class="tbl">${esc(t.table_text)}</pre></details>`).join('');
  if (h.indexOf('chip') < 0 && !r.passages.length && !r.tables.length) h += '<p class="dim">No ontology entries are tied to this passage.</p>';
  $('#ents-body').innerHTML = h;
  if (window.BEBridges && r && r.entities) BEBridges.updateReaderEntitiesStrip(r.entities);
  const b = document.querySelector('#side-tabs button[data-tab="ents-panel"]'); if (b) b.textContent = 'People · places · events' + (Object.values(r.entities).flat().length ? ` (${Object.values(r.entities).flat().length})` : '');
  $('#ents-body').onclick = async ev => { const a = ev.target.closest('a.ent'); if (!a) return; const o = await api('ontology/object?id=' + encodeURIComponent(a.dataset.id)); showEntity(o); };
}
// Readable property list for an ontology object (replaces the raw JSON dump). Keys are named in plain words, years show as BC/AD, verse references are links, empty values are skipped.
const PROP_LABELS = {gender: 'Gender', birthYear: 'Born', deathYear: 'Died', minYear: 'Earliest attested year', maxYear: 'Latest attested year', isProperName: 'Proper name', startDate: 'Start year', duration: 'Duration',
  featureType: 'Kind of place', featureSubType: 'Sub-kind', latitude: 'Latitude', longitude: 'Longitude', kjvName: 'KJV spelling', esvName: 'ESV spelling', comment: 'Comment', precision: 'Location precision',
  lemma: 'Original word', translit: 'Transliteration', morph: 'Morphology code', gloss: 'Gloss', original: 'Original', strongs: "Strong's numbers", anchor: 'Anchor verse', description: 'Description', curator: 'Curated by',
  kind: 'Kind', sign: 'Sign', promise: 'Promise', fulfilment: 'Fulfilment', claim: 'Claimed in', evidence: 'Evidence', attribution: 'Attribution', dates_note: 'About the dates', range: 'Range', chapters: 'Chapters', verses: 'Verses',
  ord: 'Order', book: 'Book', chapter: 'Chapter', surname: 'Surname', notes: 'Notes', note: 'Note', openbible: 'OpenBible.info identification', best_identification: 'Best identification', lonlat: 'Longitude, latitude',
  confidence_score: 'Confidence score (0-1000)', types: 'Types', id: 'OpenBible id'};
const PROP_SKIP = new Set(['ord', 'interpretations', 'interpretive_status', 'interpretive', 'orig_confidence', 'orig_method']);
function propYear(v) { const n = parseInt(v, 10); return isNaN(n) ? String(v) : (n < 0 ? Math.abs(n) + ' BC' : n + ' AD'); }
function propRefs(v) { return String(v).split(/[;,]\s*/).filter(Boolean).map(x => /^[1-3]?[A-Za-z]+\.\d+\.\d+$/.test(x) ? `<a class="cite" data-ref="${esc(label(x))}">${esc(label(x))}</a>` : esc(x)).join('; '); }
function propValue(k, v) {
  if (v === true) return 'yes'; if (v === false) return 'no';
  if (Array.isArray(v)) return [...new Set(v.map(x => typeof x === 'object' ? JSON.stringify(x) : String(x)))].map(x => /^[1-3]?[A-Za-z]+\.\d+\.\d+$/.test(x) ? propRefs(x) : esc(x)).join(', ');
  if (['birthYear', 'deathYear', 'minYear', 'maxYear', 'startDate'].includes(k)) return esc(propYear(v));
  if (['promise', 'fulfilment', 'claim', 'anchor'].includes(k)) return propRefs(v);
  if (k === 'duration') { const m = String(v).match(/^(\d+)([YMDW])$/); return m ? esc(m[1] + ' ' + ({Y: 'year', M: 'month', W: 'week', D: 'day'})[m[2]] + (m[1] === '1' ? '' : 's')) : esc(v); }
  return esc(v);
}
function propList(propsText) {
  if (!propsText) return '';
  let o; try { o = typeof propsText === 'string' ? JSON.parse(propsText) : propsText; } catch (e) { return `<p class="dim">${esc(propsText)}</p>`; }
  if (!o || typeof o !== 'object') return '';
  const rows = [], note = [];
  const add = (obj, depth) => {
    for (const [k, v] of Object.entries(obj)) {
      if (v === null || v === '' || (Array.isArray(v) && !v.length) || PROP_SKIP.has(k)) continue;
      if (k === 'dates_note') { note.push(String(v)); continue; }
      if (v && typeof v === 'object' && !Array.isArray(v)) { rows.push(`<dt class="grp">${esc(PROP_LABELS[k] || k)}</dt><dd></dd>`); add(v, depth + 1); continue; }
      rows.push(`<dt>${esc(PROP_LABELS[k] || k.replace(/([A-Z])/g, ' $1').replace(/_/g, ' ').replace(/^./, c => c.toUpperCase()))}</dt><dd>${propValue(k, v)}</dd>`);
    }
  };
  if (o.latitude != null && o.longitude != null && o.latitude !== '' && o.longitude !== '') { rows.push(`<dt>Location</dt><dd>${esc(o.latitude)}, ${esc(o.longitude)} <span class="dim">(latitude, longitude)</span></dd>`); delete o.latitude; delete o.longitude; }
  add(o, 0);
  return (rows.length ? `<dl class="props">${rows.join('')}</dl>` : '') + (note.length ? `<p class="dim">${note.map(esc).join(' ')}</p>` : '');
}
function showEntity(o) {
  $('#drawer').hidden = false; $('#drawer').classList.remove('wide'); $('#drawer-title').textContent = o.object.label + ' (' + o.object.type + ')';
  const rel = L => L.map(x => `<div class="note"><span class="nk dim">${esc(x.rel)}</span> ${esc(x.label || x.other)} <span class="dim">${esc(x.type || '')}${x.n > 1 ? ' ×' + x.n : ''}${x.ref_start ? ' · ' + esc(x.ref_start) : ''}</span> <span class="dim" title="${esc(x.source_id + ' · ' + x.method)}">[${esc(x.method)}]</span>${x.n_interpretive ? ` <span class="ibadge soft" title="${x.n_interpretive === x.n ? 'These links are an interpretation (some readers see this figure in the Old Testament; the text does not name them), shown with lower confidence' : 'Some of these links are interpretive'}">⚖ interpretive${x.n_interpretive === x.n ? '' : ' ×' + x.n_interpretive}</span>` : ''}${x.interp_status ? ` <span class="ibadge soft">⚖ ${esc(INTERP_LABEL[x.interp_status] || 'differ')}</span>` : ''}</div>`).join('');
  const brSrcChip = window.BEBridges ? ' ' + BEBridges.sourceChipHtml(o.object.source_id, o.object.method) : '';
  $('#drawer-body').innerHTML = `<div class="lbl interp">Ontology entry (${esc(o.layer)}). Source ${esc(o.object.source_id)}, method ${esc(o.object.method)}, confidence ${esc(o.object.confidence)}.${brSrcChip}</div>` + (o.interp ? interpHtml(o.interp) : '') + (o.interpretive_links && o.interpretive_links.length ? `<div class="interp-box soft"><span class="ibadge soft">⚖ interpretive links</span> ${o.interpretive_links.length} Old Testament verse${o.interpretive_links.length === 1 ? ' is' : 's are'} linked to this figure only by interpretation (the passage does not name them; some readers see them there, others do not). They carry lower confidence: ${o.interpretive_links.slice(0, 40).map(x => `<a class="cite" data-ref="${esc(label(x))}">${esc(label(x))}</a>`).join(', ')}</div>` : '') + (window.BERef ? `<div class="row">${BERef.buttons(o.object)}</div>` : '') + (o.aliases.length ? `<p class="dim">Also: ${o.aliases.map(esc).join(', ')}</p>` : '') +
    (o.divine_equivalents ? dnEqCard(o.divine_equivalents) : '') + propList(o.object.props) + (o.out.length ? '<h4>Links from this</h4>' + rel(o.out) : '') + (o.in.length ? '<h4>Links to this</h4>' + rel(o.in) : '');
  $('#drawer-body').onclick = drawerClick;
}

// ---- Interpretations that differ (accuracy review 2026-12-08): badge on the verse number / entity chips / entity card, readings with key verses and the source-check state
const INTERP_LABEL = {contested: 'Interpretations differ', multiple_traditional_readings: 'Interpretations differ', ambiguous: 'Uncertain: several proposals', textual_variant: 'Text varies', canon_dispute: 'Canon disputed', historicity_debated: 'Historicity debated'};
function drawerClick(ev) { const ib = ev.target.closest('a.ibadge'); if (ib) { ev.preventDefault(); openInterp(ib.dataset.interp); return; } const a = ev.target.closest('a.cite'); if (a) { S.ref = a.dataset.ref.replace(/[-–].*$/, '').replace(/:\d+$/, ''); const r = a.dataset.ref.replace(/[-–]\d+$/, ''); const m = r.match(/^(.*) (\d+):(\d+)$/); const b = m && S.books.find(x => x.name === m[1]); if (b) S.sel = `${b.osis}.${m[2]}.${m[3]}`; load(); } }
async function interpPassage() {
  if (!S.meta.ontology) return; let r; try { r = await api('interp/passage?ref=' + encodeURIComponent(S.ref)); } catch (e) { return; }
  if (!r.available) return;
  document.querySelectorAll('#reader-body tr[data-o]').forEach(tr => { const t = r.verses[tr.dataset.o]; if (!t) return; const td = tr.querySelector('td.vn'); if (!td || td.querySelector('.ibadge')) return;
    td.insertAdjacentHTML('beforeend', `<br><a class="ibadge s-${esc(t.status)}" data-interp="verse:${esc(tr.dataset.o)}" title="${esc(t.status_label)}: ${esc(t.label)}.${t.has_red_flag ? ' A cited source has a red flag (could not be verified or is a wrong attribution).' : ''} Click for the readings.">⚖ ${t.textual_variant ? 'text varies' : 'differ'}${t.has_red_flag ? '<span class="iflag-dot" aria-label="red flag"></span>' : ''}</a>`); });   // BE-30: red dot = a cited source is red-flagged
}
// BE-30: tags v2 source-check flags. Red = the source could not be verified or is a wrong attribution; yellow = partly supported. Shown, never hidden.
function cleanEv(e) { return String(e || '').replace(/^\s*:\s*/, '').trim(); }
function flagMark(s) {
  if (s.flag === 'red') { const wrong = /wrong/i.test(s.flag_reason || ''); const ev = cleanEv(s.flag_evidence);
    return `<span class="iflag red">⚑ ${wrong ? 'Wrong attribution' : 'Source could not be verified'}</span><span class="iflag-why red">${esc(s.flag_reason && !/^(unverifiable|wrong attribution)$/i.test(s.flag_reason) ? s.flag_reason + (ev ? ': ' : '') : '')}${esc(ev || s.check_note || '')}</span>`; }
  if (s.flag === 'yellow') return `<span class="iflag yellow">⚑ Partly supported</span><span class="iflag-why yellow">${esc(s.flag_reason || 'part of the attributed wording is not in this source')}${s.check_note && !(s.flag_reason || '').includes(s.check_note) ? ': ' + esc(s.check_note) : ''}</span>`;
  return '';
}
function srcLine(s) { const f = flagMark(s); return `<span class="srcitem${s.flag ? ' f-' + esc(s.flag) : ''}">${esc(s.citation)}${s.original_locator ? ` <span class="dim" title="Locator corrected by the source check (2026-12-13)">(locator corrected; was: ${esc(s.original_locator)})</span>` : ''} ${s.flag ? '' : srcState(s)}${f ? '<br>' + f : ''}</span>`; }
function srcState(s) { return s.source_verified === true ? '<span class="vok" title="The citation was checked against a fetched page or the Bible text in this app">✓ checked</span>' : (s.source_verified === false ? '<span class="vbad">✗ not found</span>' : '<span class="vun" title="Cited from the reviewer\'s memory; not yet confirmed against the source">unchecked</span>'); }
function interpHtml(d) {
  if (!d || !(d.readings || []).length) return '';
  const rd = d.readings.map(r => `<div class="rdg"><b>${esc(r.tradition)}</b>: ${esc(r.position)}` + ((r.key_refs || []).length ? `<div class="krf">Verses: ${r.key_refs.filter(x => /^[1-3]?[A-Za-z]+\.\d+\.\d+/.test(x)).map(x => `<a class="cite" data-ref="${esc(label(x.split('-')[0]))}">${esc(label(x.split('-')[0]))}</a>`).join(', ')}</div>` : '') +
    ((r.sources || []).length ? `<div class="srcl dim">${r.sources.map(s => srcLine(s)).join('<span class="srcsep"> · </span>')}</div>` : '') + '</div>').join('');
  const kt = (d.key_texts || []).filter(x => /^[1-3]?[A-Za-z]+\.\d+\.\d+/.test(x)).map(x => `<a class="cite" data-ref="${esc(label(x.split('-')[0]))}">${esc(label(x.split('-')[0]))}</a>`).join(', ');
  return `<div class="interp-box s-${esc(d.status)}"><div class="ih"><span class="ibadge s-${esc(d.status)}">⚖ ${esc(d.status_label || INTERP_LABEL[d.status] || 'Interpretations differ')}</span>${d.confidence ? ` <span class="dim">review confidence: ${esc(d.confidence)}</span>` : ''}${d.inherited_label ? ` <span class="dim">(from ${esc(d.inherited_label)})</span>` : ''}${d.has_red_flag ? ` <span class="iflag red" title="Shown so you can judge the source yourself; the reading is kept, not hidden">⚑ ${d.n_red} source${d.n_red === 1 ? '' : 's'} red-flagged</span>` : ''}${d.n_yellow ? ` <span class="iflag yellow">⚑ ${d.n_yellow} partly supported</span>` : ''}</div>` +
    `<div class="lbl interp">Interpretation, not established fact. Each view is attributed; the verses are the text, the readings are how traditions or scholars understand them. Source: accuracy reviewer review (2026-12-08, cited from memory unless marked checked).</div>` +
    (d.summary ? `<p>${esc(d.summary)}</p>` : '') + rd + (kt ? `<div class="krf">Key texts: ${kt}</div>` : '') + (d.note ? `<p class="dim">${esc(d.note)}</p>` : '') + '</div>';
}
async function openInterp(id) {
  let d; try { d = await api('interp?id=' + encodeURIComponent(id)); } catch (e) { return; }
  $('#drawer').hidden = false; $('#drawer').classList.remove('wide'); $('#drawer-title').textContent = 'Interpretations: ' + d.label;
  $('#drawer-body').innerHTML = interpHtml(d) + (/^verse:/.test(id) ? '' : `<p><a class="chip ent" id="open-ent" data-id="${esc(id)}">Open ontology entry</a></p>`); $('#drawer-body').onclick = ev => { const e = ev.target.closest('#open-ent'); if (e) { api('ontology/object?id=' + encodeURIComponent(e.dataset.id)).then(showEntity); return; } drawerClick(ev); };
}
async function notes(osis) {
  if (!S.meta.esv_local) return; $('#notes-title').textContent = label(osis); const r = await api('notes?osis=' + osis);
  if (S.panelVerse && S.panelVerse !== osis) return;   // BE-36: an older request finished late
  $('#notes-body').innerHTML = r.notes.length ? `<div class="lbl interp">${esc(r.label)}. Most specific first.</div>` + r.notes.map(n => `<div class="note"><span class="nr"><a class="cite" data-ref="${esc(n.range)}">${esc(n.range)}</a></span> <span class="nk dim">${esc(n.kind)}</span><div class="nt">${esc(n.text)}</div></div>`).join('') : '<p class="dim">No study note covers this verse.</p>';
  $('#notes-body').onclick = ev => { const a = ev.target.closest('a.cite'); if (a) citeGo(a.dataset.ref); };
}
function mediaCard(m) { return `<div class="mcard" data-id="${esc(m.id)}" title="${esc(m.caption || m.title || m.file)}"><img loading="lazy" src="media/${encodeURIComponent(m.id)}" alt=""><div class="mc"><span class="kind">${esc(m.kind)}</span>${esc(m.title || m.caption || m.file)}</div>${m.range ? `<div class="dim">${esc(m.range)}</div>` : ''}${m.matched && m.matched.length ? `<div class="dim mmatch">matched: ${esc(m.matched.join(', '))}</div>` : ''}</div>`; }
async function passageMedia() {
  entities();
  if (!S.meta.esv_local) return; const ref = S.ref; const r = await api('media?ref=' + encodeURIComponent(ref)); if (ref !== S.ref) return; S.pmedia = r.items; S.pmediaRef = ref;
  $('#media-body').innerHTML = r.items.length ? `<div class="mgrid">${r.items.map(mediaCard).join('')}</div>` : '<p class="dim">No study-Bible images are tied to this passage. Try the gallery.</p>';
  $('#media-body').onclick = ev => { const c = ev.target.closest('.mcard'); if (c) viewMedia(r.items.find(m => m.id === c.dataset.id)); };
  const b = document.querySelector('#side-tabs button[data-tab="media-panel"]'); if (b) b.textContent = 'Maps & media' + (r.items.length ? ` (${r.items.length})` : '');
}
function viewMedia(m) {
  $('#drawer').hidden = false; $('#drawer').classList.add('wide'); $('#drawer-title').textContent = (m.title || m.kind) + ' · ESV Study Bible';
  $('#drawer-body').innerHTML = `<div class="mview"><img src="media/${encodeURIComponent(m.id)}" alt=""><div class="cap"><span class="kind">${esc(m.kind)}</span>${m.title ? '<b>' + esc(m.title) + '</b>' + (m.era ? ' <span class="dim">(' + esc(m.era) + ')</span>' : '') + '<br>' : ''}${m.caption && m.caption !== m.title ? esc(m.caption) : ''}</div>
    ${m.range ? `<div>Passage: <a class="cite" data-ref="${esc(m.range)}">${esc(m.range)}</a></div>` : ''}${m.places.length ? `<div>Places: ${m.places.map(p => esc(p.name)).join(', ')} <span class="dim">(linked to OpenBible.info places)</span></div>` : ''}
    <div class="src">${esc(m.credit ? m.credit + ' · ' : '')}${esc(m.source)} © Crossway. Private copy on this PC. <a href="#" id="back-gal">← gallery</a></div></div>`;
  $('#drawer-body').onclick = ev => { const a = ev.target.closest('a.cite'); if (a) citeGo(a.dataset.ref); if (ev.target.id === 'back-gal') { ev.preventDefault(); openGallery(S.galq || ''); } };
}
async function openGallery(q, kind) {
  S.galq = q; $('#drawer').hidden = false; $('#drawer').classList.add('wide'); $('#drawer-title').textContent = 'Gallery: ESV Study Bible maps, charts and illustrations';
  $('#drawer-body').innerHTML = `<form id="gal-form" class="row"><input id="gal-q" placeholder="Search titles, captions, people, places, passages, e.g. Jerusalem, tabernacle, Paul's journeys" size="36" value="${esc(q)}"><select id="gal-kind"><option value="">all kinds</option>${['map', 'chart', 'timeline', 'illustration', 'photo', 'image'].map(k => `<option ${k === kind ? 'selected' : ''}>${k}</option>`).join('')}</select><button>Search</button></form><div id="gal-out"><p class="wait">Loading…</p></div>`;
  $('#gal-form').onsubmit = ev => { ev.preventDefault(); openGallery($('#gal-q').value, $('#gal-kind').value); };
  const r = await api('media/search?q=' + encodeURIComponent(q) + '&limit=400' + (kind ? '&kind=' + kind : ''));
  $('#gal-out').innerHTML = `<div class="dim">${r.items.length} images</div><div class="mgrid">${r.items.map(mediaCard).join('')}</div>`;
  $('#gal-out').onclick = ev => { const c = ev.target.closest('.mcard'); if (c) viewMedia(r.items.find(m => m.id === c.dataset.id)); };
}
async function xrefs(osis) {
  $('#xref-title').textContent = label(osis); $('#xref-body').innerHTML = '<p class="wait">Loading…</p>';
  const x = await api(`xrefs?osis=${osis}&min_votes=${$('#xref-votes').value || 0}&limit=60`); if (S.panelVerse && S.panelVerse !== osis) return; const mx = Math.max(1, ...x.items.map(i => i.votes));
  $('#xref-body').innerHTML = `<div class="dim">${x.shown} of ${x.total} shown, by votes (${esc(x.translation || 'ESV')} text)</div>` + x.items.map(i => `<div class="xr"><span class="v">${i.votes} votes<span class="bar" style="width:${Math.max(2, 50 * Math.max(i.votes, 0) / mx)}px"></span></span><a class="r" data-go="${esc(i.ref)}" data-o="${i.to}" data-end="${i.to_end || i.to}" data-label="${esc(i.ref)}">${esc(i.ref)}</a><div class="t">${esc(i.text.replace(/¶\s*/g, ''))}${i.truncated ? ' …' : ''}</div></div>`).join('');
  if (window.BEBridges) BEBridges.decorateXrefs(x);
  $('#xref-body').onclick = ev => { const a = ev.target.closest('a[data-go]'); if (!a) return; const [b, c] = a.dataset.o.split('.'); S.ref = label(a.dataset.o).replace(/:\d+$/, ''); S.sel = a.dataset.o; load(); };
}
// ---- BE-13 phase 2: Alternate language pane (was "Original language"). Switch per testament: OT Hebrew (Masoretic) | Greek (LXX) | Latin (Vulgate); NT Greek (TAGNT) | Hebrew (Delitzsch) | Latin (Vulgate).
// Choice kept as a position ('orig' | 'alt' | 'lat') in localStorage bible_alt_lang and in the BE-22 view state.
const ALT_CHOICES = {OT: [['orig', 'Hebrew (Masoretic)'], ['alt', 'Greek (LXX)'], ['lat', 'Latin (Vulgate)']], NT: [['orig', 'Greek (TAGNT)'], ['alt', 'Hebrew (Delitzsch)'], ['lat', 'Latin (Vulgate)']]};   // BE-13p3: NT original is STEPBible TAGNT (amalgamated NA/SBL/WH/TR/Byz), not MorphGNT SBLGNT
const ALT_SRC = {hbo: "Hebrew (Masoretic): STEPBible TAHOT, Leningrad Codex text, + TBESH lexicon (CC BY 4.0, STEPBible.org).", grc: "Greek (TAGNT): STEPBible TAGNT, amalgamated Nestle-Aland/SBL/Westcott-Hort/TR/Byzantine text, + TBESG lexicon (CC BY 4.0, STEPBible.org)."};
function setWordSrc(t) { const e = $('#words-src'); if (e) e.textContent = t || ''; }
S.alt = ['orig', 'alt', 'lat'].includes(lsGet('bible_alt_lang')) ? lsGet('bible_alt_lang') : 'orig';
const LAT_DIVINE = /^(Deus|Dei|Deo|Deum|Domin(us|i|o|um|e)|Jesus|Jesu|Jesum|Christus|Christi|Christo|Christum|Altissim\w*|Omnipoten\w*)$/;
function testamentOf(osis) { const bk = (S.books || []).find(b => b.osis === String(osis).split('.')[0]); return bk && bk.testament === 'NT' ? 'NT' : 'OT'; }
function altSwitch(osis) {
  const t = testamentOf(osis);
  $('#alt-sw').innerHTML = ALT_CHOICES[t].map(([k, l]) => '<button type="button" data-alt="' + k + '" class="' + (S.alt === k ? 'on' : '') + '" title="Show the ' + esc(l) + ' text of the selected verse">' + esc(l) + '</button>').join('');
  $('#alt-sw').onclick = ev => { const b = ev.target.closest('button[data-alt]'); if (!b) return; S.alt = b.dataset.alt; lsSet('bible_alt_lang', S.alt); if (window.BEView) BEView.schedule(); if (S.wordsOsis) words(S.wordsOsis); };
}
function tnHtml(notes) {
  return (notes || []).map(n => '<div class="tnote"><b>Textual note:</b> ' + esc(n.title) + '. ' + esc(n.note) + '<div class="dim">Sources: ' + esc(n.cites) + '</div></div>').join('');
}
async function latNotes(osis) { try { return (await api('alt?osis=' + osis + '&lang=lat-vul')).notes || []; } catch (e) { return []; } }
async function words(osis) {
  S.wordsOsis = osis; altSwitch(osis);
  $('#words-title').textContent = label(osis);
  const t = testamentOf(osis);
  if (S.alt === 'orig') {
    const w = await api('words?osis=' + osis); const tn = await latNotes(osis);
    if (S.wordsOsis !== osis || S.alt !== 'orig') return;   // BE-36: an older request finished late
    if (!w.words.length) { setWordSrc(''); $('#words-body').innerHTML = '<p class="dim">No original-language words for this verse (versification differs here).</p>' + tnHtml(tn); return; }
    const heb = w.words[0].lang === 'hbo';
    setWordSrc(ALT_SRC[heb ? 'hbo' : 'grc']);
    if (!heb) setTimeout(() => variantsHtml(osis), 0);   // BE-24: textual variants (TAGNT edition tags) under the Greek words
    $('#words-body').innerHTML = '<table class="wd">' + w.words.map(x => '<tr><td><b>' + esc(x.translit) + '</b> <span class="' + (heb ? 'heb' : 'grk') + '">' + esc(x.surface) + '</span><br><span class="dim">' + esc(x.gloss) + '</span></td><td><span class="mono">' + esc(x.strong) + '</span><br>' + esc(x.lemma || '') + ' <span class="dim">' + esc(x.lex_gloss || '') + '</span></td><td class="mono">' + esc(x.morph) + '</td></tr>').join('') + '</table>' + tnHtml(tn);
    return;
  }
  const lang = S.alt === 'lat' ? 'lat-vul' : (t === 'NT' ? 'heb-del' : 'grc-lxx');
  $('#words-body').innerHTML = '<p class="wait">Loading…</p>';
  const a = await api('alt?osis=' + osis + '&lang=' + lang);
  if (S.wordsOsis !== osis) return;
  const tn = lang === 'lat-vul' ? a.notes : await latNotes(osis);
  if (a.missing) { setWordSrc(''); $('#words-body').innerHTML = '<p class="dim">The alternate-language texts (data/alt.sqlite) are not installed.</p>'; return; }
  if (!a.verses.length) { setWordSrc(''); $('#words-body').innerHTML = '<p class="dim">No ' + esc(a.label) + ' text for this verse (the verse numbering differs here, or this edition has no such verse).</p>' + tnHtml(tn); return; }
  const src = (a.sources || []).map(s => esc(s.name.split(' - ')[0].split(':')[0]) + ' (' + esc(s.license.split(';')[0]) + ')').join('; ');
  const head = a.verses.map(v => '<div class="altref dim">' + esc(a.label) + ' · ' + esc(v.src_ref) + (v.note ? ' · <span class="altnum" title="' + esc(v.note) + '">⚠ ' + esc(v.note) + '</span>' : '') + '</div>').join('');
  let body = '';
  if (lang === 'lat-vul') {
    body = a.verses.map(v => '<div class="altlat"><div class="lat">' + esc(v.text).split(/(\s+)/).map(w => LAT_DIVINE.test(w.replace(/[^A-Za-z]/g, '')) ? '<span class="dnw" title="Divine name">' + w + '</span>' : w).join('') + '</div>' + (v.english ? '<div class="alteng"><span class="dim">English (Douay-Rheims, Challoner; made from the Vulgate):</span> ' + esc(v.english) + '</div>' : '') + '</div>').join('');
  } else {
    const cls = lang === 'heb-del' ? 'heb' : 'grk';
    body = '<table class="wd">' + a.words.map(x => {
      const tip = [x.lemma ? 'lemma ' + x.lemma : '', x.strong || '', x.morph || '', x.gloss_note || '', x.src_ref].filter(Boolean).join(' · ');
      const gl = x.gloss ? esc(x.gloss) + (lang === 'heb-del' ? ' <i>(possible)</i>' : '') : (lang === 'heb-del' ? '<i>no gloss</i>' : '');
      return '<tr class="altw' + (x.divine ? ' dnrow' : '') + '" title="' + esc(tip) + '"><td><b>' + esc(x.translit) + '</b> <span class="' + cls + (x.divine ? ' dnw' : '') + '">' + esc(x.surface) + '</span><br><span class="dim">' + gl + '</span></td><td><span class="mono">' + esc(x.strong || '') + '</span><br>' + esc(x.lemma || '') + '</td><td class="mono">' + esc(x.morph || '') + '</td></tr>';
    }).join('') + '</table>' + a.verses.filter(v => v.english).map(v => '<div class="alteng"><span class="dim">Literal English (Greek Source Bible, draft):</span> ' + esc(v.english) + '</div>').join('');
    if (lang === 'heb-del') body += '<p class="dim small">Delitzsch\'s public-domain text is unpointed, so the transliteration gives the consonants only. Meanings marked "possible" come from the same spelling in the Hebrew Old Testament, not from Delitzsch.</p>';
  }
  const nm = lang === 'lat-vul' ? 'Latin (Vulgate)' : (lang === 'heb-del' ? 'Hebrew (Delitzsch)' : 'Greek (LXX)');
  setWordSrc(nm + ': ' + src + '. A translation, not the original.');
  $('#words-body').innerHTML = head + body + tnHtml(tn);
  $('#words-body').onclick = ev => { const tr = ev.target.closest('tr.altw'); if (!tr) return; const open = tr.nextElementSibling && tr.nextElementSibling.classList.contains('altd'); document.querySelectorAll('#words-body tr.altd').forEach(e => e.remove()); if (!open) tr.insertAdjacentHTML('afterend', '<tr class="altd"><td colspan="3" class="dim">' + esc(tr.title) + '</td></tr>'); };
}
// ---- BE-24: Textual variants view (which printed Greek editions include each word; STEPBible TAGNT, CC BY 4.0)
const ED_NAMES = {NA28: 'Nestle-Aland 28', NA27: 'Nestle-Aland 27', Tyn: 'Tyndale House GNT', SBL: 'SBL Greek NT', WH: 'Westcott-Hort 1881', Treg: 'Tregelles', TR: 'Textus Receptus', Byz: 'Byzantine (Robinson-Pierpont)'};
const edList = l => l.map(e => '<span title="' + esc(ED_NAMES[e] || e) + '">' + esc(e) + '</span>').join(', ');
async function variantsHtml(osis) {
  let v; try { v = await api('variants?osis=' + osis); } catch (e) { return; }
  if (S.wordsOsis !== osis || S.alt !== 'orig') return;
  const box = document.createElement('div'); box.className = 'tvar';
  if (!v.variants.length) { box.innerHTML = '<div class="dim small">Textual variants: all eight Greek editions in the data agree on the words of this verse.</div>'; }
  else box.innerHTML = '<div class="tvh"><b>Textual variants</b> <span class="dim small">(which printed Greek editions include these words; a list, not a judgement of which reading is original)</span></div>' +
    v.variants.map(x => '<div class="tvi"><b>' + esc(x.translit) + '</b> <span class="grk">' + esc(x.greek) + '</span>' + (x.english ? ' <span class="dim">"' + esc(x.english) + '"</span>' : '') +
      '<div class="small">' + (x.kind === 'order' ? 'Word order differs in: ' + edList(x.order_differs_in) : 'In: ' + edList(x.in) + ' · Not in: ' + edList(x.not_in) + (x.order_differs_in.length ? ' · order differs in: ' + edList(x.order_differs_in) : '')) + '</div></div>').join('') +
    '<div class="dim small">' + esc(v.source) + '</div>';
  $('#words-body').appendChild(box);
}
async function variantMarks() {   // BE-24: "TV" mark by NT verses where the Greek editions differ
  const first = document.querySelector('#reader-body tr[data-o]'); if (!first) return; const [bk, ch] = first.dataset.o.split('.');
  if (testamentOf(first.dataset.o) !== 'NT') return;
  let r; try { r = await api('variants/chapter?book=' + bk + '&chapter=' + ch); } catch (e) { return; }
  for (const n of r.verses) { const td = document.querySelector('#reader-body tr[data-o="' + n.osis + '"] td.vn'); if (td && !td.querySelector('.tvb')) td.insertAdjacentHTML('beforeend', '<br><span class="tvb" title="Textual variant: the Greek editions differ on ' + n.words + ' word(s) here. Select the verse; see Alternate language, Greek (TAGNT).">TV</span>'); }
}
async function altNotesMarks() {   // BE-13p2: mark verses that carry a Vulgate textual note
  variantMarks();
  const first = document.querySelector('#reader-body tr[data-o]'); if (!first) return; const [bk, ch] = first.dataset.o.split('.');
  let r; try { r = await api('alt/notes?book=' + bk + '&chapter=' + ch); } catch (e) { return; }
  for (const n of r.notes) { const td = document.querySelector('#reader-body tr[data-o="' + n.osis + '"] td.vn'); if (td && !td.querySelector('.tnb')) td.insertAdjacentHTML('beforeend', '<br><span class="tnb" title="Textual note: ' + esc(n.title) + '. Select the verse and see the Alternate language pane.">TN</span>'); }
}
async function search(q) {
  if (!q.trim()) return; S.viewSearch = true; const st = S.meta.esv_local ? 'ESV' : 'KJV';   // BE-8: search uses ESV when the private ESV is present
  const r = await api('search?q=' + encodeURIComponent(q) + '&limit=50&tr=' + st);
  $('#reader-title').textContent = 'Search: ' + q; $('#reader-note').textContent = r.hits.length + ' verses (' + st + ')'; $('#esv-notice').hidden = true;
  $('#reader-body').innerHTML = '<table class="rd"><tbody>' + r.hits.map(h => `<tr data-o="${h.osis}"><td class="vn">${esc(h.ref)}</td><td>${esc(h.text.replace(/^¶\s*/, ''))}</td></tr>`).join('') + '</tbody></table>';
  $('#reader-body').onclick = ev => { const tr = ev.target.closest('tr[data-o]'); if (!tr) return; S.ref = label(tr.dataset.o).replace(/:\d+$/, ''); S.sel = tr.dataset.o; load(); };
}
async function stream(path, body, onEv, signal) {
  const headers = {'Content-Type': 'application/json'};
  if (window.BEGrok && (path === 'api/ai/ask' || path === 'api/ai/help')) {
    Object.assign(headers, await BEGrok.turnHeaders());   // BE-43: adds session token + single-use nonce only in Grok CLI mode
  }
  const r = await fetch(path, {method: 'POST', headers, body: JSON.stringify(body), signal, credentials: 'same-origin'});
  if (!r.ok) {
    let msg = 'Request failed (' + r.status + ')';
    try { const j = await r.json(); if (j && j.error) msg = j.error; } catch (e) {}
    onEv({t: 'error', error: msg});
    return;
  }
  const rd = r.body.getReader(), dec = new TextDecoder(); let buf = '';
  for (;;) { const {done, value} = await rd.read(); if (done) break; buf += dec.decode(value, {stream: true}); let i; while ((i = buf.indexOf('\n')) >= 0) { const l = buf.slice(0, i); buf = buf.slice(i + 1); if (l.trim()) onEv(JSON.parse(l)); } }
}
function citeHtml(text) {        // [John 3:16], [Acts 13:52-14:3], [Rom 9:6; 9:11] -> links (each part opens its first verse)
  return esc(text).replace(/\[([^\[\]]*\d{1,3}:\d{1,3}[^\[\]]*)\]/g, (m, inner) => {
    let book = ''; return '[' + inner.split(/\s*;\s*/).map(part => { const mm = part.match(/^((?:[1-3] )?[A-Z][A-Za-z]+(?: (?:of )?[A-Z][a-z]+)*) (\d{1,3}:\d{1,3})/); if (mm) book = mm[1];
      const v = mm ? mm[1] + ' ' + mm[2] : (book && /^\d{1,3}:\d{1,3}/.test(part) ? book + ' ' + part.match(/^\d{1,3}:\d{1,3}/)[0] : null);
      return v ? `<a class="cite" data-ref="${v}">${part}</a>` : part; }).join('; ') + ']'; });
}
function mdHtml(text) {          // tiny, safe markdown: headings, **bold**, bullets (text is escaped first)
  return citeHtml(text).split('\n').map(l => { if (/^\s*#{1,4}\s+/.test(l)) return `<b class="mh">${l.replace(/^\s*#{1,4}\s+/, '')}</b>`; return l.replace(/^(\s*)[-*•]\s+/, '$1• '); }).join('\n').replace(/\*\*([^*\n]+)\*\*/g, '<b>$1</b>');
}

// ---- Ask: + Context filter (extra chapters/books as context; saved per conversation)
S.scope = {mode: 'add', items: []}; S.scopePendingSave = false; S.scopeBooks = null;
function scopeOpenRef() { return S.ref || ''; }
function scopePayload() { return S.scope.items.length ? {mode: S.scope.mode, items: S.scope.items.map(i => i.spec)} : null; }
function renderScopeChips() {
  const el = $('#ask-scope'); if (!el) return;
  const only = S.scope.mode === 'only';
  el.innerHTML = S.scope.items.map((it, i) => `<span class="chip scope${only ? ' only' : ''}" title="${only ? 'Only search within' : 'Added to context'}${it.verses ? ' · ' + it.verses + ' verses' : ''}${it.attribution ? ' · ' + esc(it.attribution) : ''}">${only ? 'Only: ' : '+ '}${esc(it.label)}<a href="#" data-rm="${i}" title="Remove">✕</a></span>`).join('');
  el.onclick = ev => { const a = ev.target.closest('a[data-rm]'); if (!a) return; ev.preventDefault(); S.scope.items.splice(+a.dataset.rm, 1); renderScopeChips(); saveScope(); };
}
async function saveScope() {
  if (!S.conv) { S.scopePendingSave = true; return; }
  try { await fetch('api/conversations/scope', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({id: S.conv, scope: scopePayload() || {items: []}})}); } catch (e) {}
}
async function addScopeSpecs(specs) {
  specs = specs.filter(Boolean); if (!specs.length) return;
  const r = await api(`ai/scope/resolve?refs=${encodeURIComponent(specs.join(';'))}&open=${encodeURIComponent(scopeOpenRef())}`);
  $('#scope-err').textContent = (r.errors || []).join(' ');
  for (const it of r.items) if (!S.scope.items.some(x => x.spec === it.spec)) S.scope.items.push(it);
  renderScopeChips(); saveScope();
}
async function openScopePop() {
  const pop = $('#scope-pop'); pop.hidden = false; $('#scope-err').textContent = '';
  const r = await api('ai/scope/options?open=' + encodeURIComponent(scopeOpenRef()));
  S.scopeBooks = r.books;
  const bs = $('#scope-book'); const cur = bs.value;
  bs.innerHTML = r.books.map(b => `<option value="${b.osis}">${esc(b.name)}</option>`).join('');
  const ob = (scopeOpenRef().match(/^([1-3]?[A-Za-z]+)\./) || [])[1];
  bs.value = cur || (r.books.some(b => b.osis === ob) ? ob : r.books[0].osis);
  fillScopeChapters();
  const q = $('#scope-quick');
  q.innerHTML = r.picks.map(p => `<button type="button" data-spec="${esc(p.spec)}" ${p.available ? '' : 'disabled'} title="${esc(p.available ? (p.label + (p.attribution ? ' · ' + p.attribution : '')) : p.reason)}">${esc(p.name)}</button>`).join('');
  q.onclick = ev => { const b = ev.target.closest('button[data-spec]'); if (b) addScopeSpecs([b.dataset.spec]); };
  document.querySelectorAll('input[name=scope-mode]').forEach(x => x.checked = x.value === S.scope.mode);
}
function fillScopeChapters() {
  const b = S.scopeBooks.find(x => x.osis === $('#scope-book').value); const n = b ? b.chapters : 1;
  const opts = Array.from({length: n}, (_, i) => `<option value="${i + 1}">${i + 1}</option>`).join('');
  const oc = (scopeOpenRef().match(/\.(\d+)/) || [])[1];
  $('#scope-c1').innerHTML = '<option value="">whole book</option>' + opts;
  $('#scope-c2').innerHTML = '<option value="">End of book</option>' + opts;   // BE-15: end defaults to "End of book"
  if (oc && +oc <= n) $('#scope-c1').value = oc;
  $('#scope-c2').value = '';
}
function bindScope() {
  if (!$('#ask-scope-add')) return;
  $('#ask-scope-add').onclick = () => { const p = $('#scope-pop'); if (p.hidden) openScopePop(); else p.hidden = true; };
  $('#scope-close').onclick = () => $('#scope-pop').hidden = true;
  $('#scope-book').onchange = fillScopeChapters;
  $('#scope-c1').onchange = () => { $('#scope-c2').value = ''; };            // BE-15: start changed -> end back to "End of book"
  $('#scope-addbtn').onclick = () => {
    const b = S.scopeBooks.find(x => x.osis === $('#scope-book').value); const c1 = $('#scope-c1').value, c2 = $('#scope-c2').value;
    let spec = b.name;
    if (c1) {                                                     // start = chapter N
      let a = +c1, z = c2 ? +c2 : b.chapters;                     // end = chosen chapter, or the book's last chapter for "End of book"
      if (z < a) [a, z] = [z, a];                                  // end before start: swap
      spec += ' ' + a + (z !== a ? '-' + z : '');
    }                                                             // start = whole book: the whole book, whatever the end says
    addScopeSpecs([spec]);
  };
  const typed = () => { const v = $('#scope-typed').value; $('#scope-typed').value = ''; addScopeSpecs(v.split(';')); };
  $('#scope-typedbtn').onclick = typed;
  $('#scope-typed').onkeydown = ev => { if (ev.key === 'Enter') { ev.preventDefault(); typed(); } };
  document.querySelectorAll('input[name=scope-mode]').forEach(x => x.onchange = () => { S.scope.mode = x.value; renderScopeChips(); saveScope(); });
  document.addEventListener('click', ev => { const p = $('#scope-pop'); if (!p.hidden && !ev.target.closest('.scope-wrap')) p.hidden = true; });
}
// ---- Ask: conversations + passage context

// ---- BE-16: model dropdowns for the AI chat surfaces (Ask, Help, entry "Ask local AI"). List from /api/ai/models (installed Ollama chat models); choice saved in localStorage.
const BEModels = window.BEModels = {
  data: null,
  async load(force) { if (!this.data || force) { try { this.data = await api('ai/models'); } catch (e) { this.data = null; } } return this.data; },
  key(surface) { return 'bible_model_' + surface; },
  chosen(surface) {
    const d = this.data; if (!d) return null; const list = (d.surfaces && d.surfaces[surface]) || []; const saved = lsGet(this.key(surface));
    return saved && list.some(m => m.name === saved) ? saved : (d.defaults[surface] || null);
  },
  async fill(sel, surface) {
    if (!sel) return; sel.dataset.surface = surface; const d = await this.load();
    if (!d) { sel.innerHTML = '<option value="">Model: default</option>'; sel.value = ''; return; }
    const list = d.surfaces[surface] || []; const cur = this.chosen(surface);
    sel.innerHTML = list.map(m => `<option value="${esc(m.name)}">${esc(m.label)}</option>`).join('');
    if (cur) sel.value = cur;
    sel.onchange = () => { lsSet(this.key(surface), sel.value); document.querySelectorAll(`select.model-sel[data-surface="${surface}"]`).forEach(o => { if (o !== sel) o.value = sel.value; }); if (surface === 'ask') { const am = $('#ask-model'); if (am) am.textContent = sel.value; if (window.BEGrok) BEGrok.updateAll(); } };
    sel.onfocus = async () => { const v = sel.value; await this.load(true); if (this.data && sel.isConnected) { const l = this.data.surfaces[surface] || []; sel.innerHTML = l.map(m => `<option value="${esc(m.name)}">${esc(m.label)}</option>`).join(''); sel.value = [...sel.options].some(o => o.value === v) ? v : (this.chosen(surface) || ''); } };
  },
  send(surface) { return this.chosen(surface) || undefined; }
};
S.conv = null; S.ctxOff = false;
function askContext() {
  const verses = S.sel ? [S.sel] : [];
  const tr = (S.tr && S.tr[0]) || '';
  let span;
  if (S.sel) span = label(S.sel);
  else { const vs = (S.passage && S.passage.verses) || []; span = vs.length ? label(vs[0].osis).replace(/:\d+$/, '') : S.ref; }
  return {ref: S.ref, verses, translation: tr, enabled: !S.ctxOff, label: `Context: ${span}${tr ? ' (' + tr + ')' : ''}`};
}
function updateCtxChip() {
  const c = $('#ask-ctx'); if (!c) return; const x = askContext();
  c.innerHTML = S.ctxOff ? `<s class="dim">${esc(x.label)}</s> <a href="#" id="ctx-on" title="Use the open passage again">use</a>` : `${esc(x.label)} <a href="#" id="ctx-x" title="Leave the open passage out of the next question only">✕</a>`;
  c.classList.toggle('off', S.ctxOff);
  c.onclick = ev => { if (ev.target.id === 'ctx-x') { ev.preventDefault(); S.ctxOff = true; updateCtxChip(); } if (ev.target.id === 'ctx-on') { ev.preventDefault(); S.ctxOff = false; updateCtxChip(); } };
}
async function loadConvs(select) {
  const r = await api('conversations'); const sel = $('#ask-convs');
  sel.innerHTML = '<option value="">Past conversations…</option>' + r.items.map(c => `<option value="${esc(c.id)}" ${c.id === (select || S.conv) ? 'selected' : ''}>${esc(c.title)} · ${c.turns} q · ${esc((c.updated || '').slice(5, 16).replace('T', ' '))}</option>`).join('');
  $('#ask-del').hidden = !S.conv;
}
function turnHtml(role, text, meta, ctx) {
  if (role === 'user') return `<div class="turn user"><div class="who">You${ctx && ctx.label ? ` <span class="chip ctx small">${esc(ctx.label)}</span>` : ''}</div><div class="qt">${esc(text)}</div></div>`;
  const m = meta || {};
  return `<div class="turn ai"><div class="who">AI draft <span class="dim">(local model, an interpretation)</span></div>` + (m.standalone ? `<div class="dim rw">Follow-up read as: ${esc(m.standalone)}</div>` : '') + (m.mode_label ? `<span class="chip small">${esc(m.mode_label)}${m.deep ? ' · Deep' : ''}</span>` : '') + (m.scope ? `<span class="chip small scope">${esc(m.scope.label)}${m.scope.stats ? ` · considered ${m.scope.stats.considered.toLocaleString()} verses, ${m.scope.stats.included} included` : ''}</span>` : '') + `<div class="ans">${mdHtml(text || '')}</div>` +
    (m.dropped && m.dropped.length ? `<details class="uns-l"><summary>Removed by the citation check (${m.dropped.length})</summary><ul>${m.dropped.map(x => `<li><span class="uns">${esc(x.sentence)}</span><br><span class="dim">${esc(x.reason)}</span></li>`).join('')}</ul></details>`
      : (m.unsupported && m.unsupported.length ? `<div class="uns" title="These sentences cited verses the model was not given, so they were removed">${m.unsupported.map(esc).join(' ')}</div>` : '')) +
    (m.flagged && m.flagged.length ? `<details class="flag-l"><summary>Not cited, check these (${m.flagged.length})</summary><ul>${m.flagged.map(x => `<li>${esc(x.sentence)}</li>`).join('')}</ul></details>` : '') +
    (m.cited ? `<div class="dim">Cited: ${m.cited.map(label).join(', ') || 'none'}</div>` : '') + (m.model ? `<div class="dim turnstat">model ${esc(m.model)}${m.model_note ? ' · ' + esc(m.model_note) : ''}</div>` : '') + '</div>';
}
function bindCites(out) {
  out.onclick = ev => { const ib = ev.target.closest('a.ibadge'); if (ib) { openInterp(ib.dataset.interp); return; } const a = ev.target.closest('a.cite'); if (!a) return; const r = a.dataset.ref.replace(/[-–]\d+$/, ''); S.ref = r.replace(/:\d+$/, ''); const m = r.match(/^(.*) (\d+):(\d+)$/); const b = m && S.books.find(x => x.name === m[1]); if (b) S.sel = `${b.osis}.${m[2]}.${m[3]}`; load(); };
}
async function openConv(id) {
  S.conv = id || null; const out = $('#ask-out');
  if (!id) { out.innerHTML = ''; S.scope = {mode: 'add', items: []}; renderScopeChips(); await loadConvs(); return; }
  const c = await api('conversation?id=' + encodeURIComponent(id));
  out.innerHTML = c.turns.map(t => turnHtml(t.role, t.text, t.meta, t.context)).join('');
  S.scope = c.scope && c.scope.items ? {mode: c.scope.mode || 'add', items: c.scope.items.map(i => ({spec: i.spec, label: i.label || i.spec}))} : {mode: 'add', items: []};
  if (S.scope.items.length) { try { const r = await api(`ai/scope/resolve?refs=${encodeURIComponent(S.scope.items.map(i => i.spec).join(';'))}&open=${encodeURIComponent(scopeOpenRef())}`); if (r.items.length) S.scope.items = r.items; } catch (e) {} }
  renderScopeChips();
  if (window.BEMap) { const els = out.querySelectorAll('.turn'); c.turns.forEach((t, i) => { if (t.meta && t.meta.map && els[i]) BEMap.renderCard(els[i], t.meta.map); }); }   // map cards (map.js)
  bindCites(out); out.scrollTop = out.scrollHeight; await loadConvs(id);
}
async function ask(q) {
  q = (q || '').trim(); if (!q) return; const out = $('#ask-out'); const inp = $('#ask-input');
  S.abort = new AbortController(); $('#ask-stop').hidden = false; $('#ask-btn').disabled = true;
  const ctx = askContext(); const saved = inp.value; inp.value = '';                 // clear right after send; restored if the send fails
  const holder = document.createElement('div'); holder.className = 'pending';
  holder.innerHTML = turnHtml('user', q, null, ctx.enabled ? ctx : null) + '<div class="wait" id="ask-wait">Gathering verses…</div><div class="ans" id="ask-live"></div>';
  out.appendChild(holder); out.scrollTop = out.scrollHeight;
  let live = '', pack = null, final = null, failed = false; const t0 = Date.now();
  const prog = BEProgress.start($('#ask-wait'), {initial: 'Gathering verses…'});   // BE-21: live progress (phase, GPU/CPU, tokens, time left)
  try {
    await BEModels.load();
    await stream('api/ai/ask', {question: q, conversation_id: S.conv, mode: $('#ask-mode').value || null, deep: $('#ask-deep').checked, model: BEModels.send('ask'), context: {ref: ctx.ref, verses: ctx.verses, translation: ctx.translation, enabled: ctx.enabled}, scope: scopePayload()}, ev => {
      if (ev.t === 'conversation') { S.conv = ev.id; if (S.scopePendingSave) { S.scopePendingSave = false; saveScope(); } }
      else if (ev.t === 'pack') { pack = ev; prog.setPrefix(`${ev.mode_label || ''} · ${ev.snippets.length} sources`); }
      else if (ev.t === 'thinking' || ev.t === 'progress' || ev.t === 'timing') { prog.event(ev); } else if (ev.t === 'tok') { live += ev.s; $('#ask-live').textContent = live; out.scrollTop = out.scrollHeight; }
      else if (ev.t === 'error') { failed = true; holder.insertAdjacentHTML('beforeend', `<p class="err">${esc(ev.error)}</p>`); }
      else if (ev.t === 'final') { final = ev; if (ev.conversation_id) S.conv = ev.conversation_id; }
    }, S.abort.signal);
  } catch (e) { if (e.name !== 'AbortError') { failed = true; holder.insertAdjacentHTML('beforeend', `<p class="err">${esc(e.message)}</p>`); } }
  finally { prog.stop(); $('#ask-stop').hidden = true; $('#ask-btn').disabled = false; }
  if (S.ctxOff) { S.ctxOff = false; updateCtxChip(); }                                 // the "off" applies to one question only
  if (!final) { holder.querySelector('#ask-wait')?.remove(); holder.querySelector('#ask-live')?.remove();   // BE-21: Stop clears the progress lines
    if (!inp.value) inp.value = saved; if (!failed) holder.insertAdjacentHTML('beforeend', '<p class="err">No answer received.</p>'); return; }
  const ai = (final.backend_notice ? `<div class="grok-note warn backend-notice" role="status">${esc(final.backend_notice)}</div>` : '') + turnHtml('assistant', final.text, {cited: final.cited || [], unsupported: final.unsupported || [], dropped: final.dropped || [], flagged: final.flagged || [], standalone: final.standalone, mode_label: final.mode_label, deep: final.deep, scope: final.scope}, null) +
    (final.interp && final.interp.items.length ? `<div class="dim irow">⚖ Interpretations differ here: ${final.interp.items.map(x => `<a class="ibadge s-${esc(x.status)}" data-interp="${esc(x.id)}">${esc(x.label)}${x.has_red_flag ? '<span class="iflag-dot" aria-label="red flag"></span>' : ''}</a>`).join(' ')}${(final.interp.flags || []).length ? `<div class="iflag-row">${final.interp.flags.map(f => `<div><span class="iflag ${f.flag === 'red' ? 'red' : 'yellow'}">⚑ ${esc(f.flag === 'red' ? (/wrong/i.test(f.reason || '') ? 'Wrong attribution' : 'Source could not be verified') : 'Partly supported')}</span> ${esc(f.label)} · ${esc(f.tradition)}: ${esc(f.citation)}${f.flag === 'red' && f.evidence ? ' — ' + esc(String(f.evidence).replace(/^\s*:\s*/, '')) : ''}</div>`).join('')}</div>` : ''}${final.interp.appended ? ' · the app added the attributed readings below because the answer did not give them' : ''}</div>` : '') + (final.stats ? `<div class="dim turnstat">${final.stats.output_tokens || '?'} tokens · ${(final.stats.ms / 1000).toFixed(1)} s · model ${esc(final.model || final.stats.model || '')}${final.model_note ? ' · ' + esc(final.model_note) : ''}${final.stats.history_messages ? ` · ${final.stats.history_messages} earlier messages in view` : ''}</div>` : '') +
    (pack && pack.ref_sources && pack.ref_sources.length ? `<div class="dim refsrcs">Reference works shown to the model (1865-1915 dictionaries; read as interpretation, not fact): ${pack.ref_sources.map(r => `<a class="chip" data-entry-open="${r.entry_id}">${esc(r.label.replace(/^reference work: /, '').replace(/ \(interpretation\)$/, ''))}</a>`).join(' ')}</div>` : '') +
    (pack ? `<details class="pack"><summary>Verses given to the model (${pack.snippets.length}, ≈${pack.tokens} tokens)</summary>${pack.context ? `<div class="dim">${esc(pack.context.label)}</div>` : ''}${pack.scope ? `<div class="dim scope-h">${esc(pack.scope.label)}${pack.scope.stats ? ` · considered ${pack.scope.stats.considered.toLocaleString()} verses, ${pack.scope.stats.candidates.toLocaleString()} candidates, ${pack.scope.stats.included} verses included` : ''}${pack.scope.notes && pack.scope.notes.length ? ' · ' + esc(pack.scope.notes.join(' ')) : ''}${pack.scope.errors && pack.scope.errors.length ? ' · ' + esc(pack.scope.errors.join(' ')) : ''}</div>` : ''}${pack.plan ? `<div class="dim">Plan: ${esc(pack.mode_label)}${pack.plan.refs.length ? ' · passages ' + esc(pack.plan.refs.join(', ')) : ''}${pack.plan.strongs.length ? ' · Strong\'s ' + esc(pack.plan.strongs.join(', ')) : ''}${pack.plan.entities.length ? ' · ' + esc(pack.plan.entities.join(', ')) : ''}${pack.plan.keywords.length ? ' · keywords ' + esc(pack.plan.keywords.join(', ')) : ''}${pack.stats && pack.stats.semantic ? ' · semantic search on' : ' · semantic search off'}</div>` : ''}<ul>${pack.snippets.map(s => s.kind === 'note' || (s.note && s.kind !== 'article') ? `<li><span class="kind">note</span>ESV Study Bible note on ${esc(s.range)}</li>` : s.kind === 'article' ? `<li><span class="kind">article</span>${esc(s.ref)}</li>` : s.kind === 'fact' ? `<li><span class="kind">data</span>${esc(s.ref)} <span class="dim">${esc(s.why)}</span></li>` : s.kind === 'word' ? `<li><span class="kind">word</span>${esc(s.ref)} <span class="dim">${esc(s.why)}</span></li>` : `<li>[${esc(s.ref)}] <span class="dim">${esc(s.why)}</span></li>`).join('')}</ul>${pack.ontology ? `<div class="dim">Ontology: ${pack.ontology.map(esc).join('; ')}</div>` : ''}${pack.geo_facts && pack.geo_facts.length ? `<div class="geo-facts"><b>Place data</b> <span class="dim">(computed by the app from geo.sqlite: OpenBible.info CC BY, Theographic CC BY-SA, Pleiades CC BY; distances are straight lines; journeys are reconstructions)</span><ul>${pack.geo_facts.map(f => `<li class="dim">${esc(f)}</li>`).join('')}</ul></div>` : ''}</details>` : '');
  holder.querySelector('#ask-wait')?.remove(); holder.querySelector('#ask-live')?.remove(); holder.insertAdjacentHTML('beforeend', ai);
  { const sm = prog.summary(); if (sm) holder.insertAdjacentHTML('beforeend', `<div class="dim turnstat timing">${esc(sm)}</div>`); }   // BE-21: actual time next to the estimate
  if (final.map && window.BEMap) { const t = [...holder.querySelectorAll('.turn.ai')].pop(); if (t) BEMap.renderCard(t, final.map); }   // map card (map.js)
  bindCites(out); out.scrollTop = out.scrollHeight; loadConvs();
}
function openHelp() {
  $('#drawer').hidden = false; $('#drawer').classList.remove('wide'); $('#drawer-title').textContent = 'Help';
  $('#drawer-body').innerHTML = `<p>Ask how to use the explorer. Answers come from the help notes only (local model); Bible questions go in the Ask panel.</p><form id="help-form"><input id="help-q" style="width:70%" placeholder="e.g. How do I turn on the ESV?"> <button>Ask</button> <select id="help-model-sel" class="model-sel" title="AI model for Help. Your choice is remembered."></select></form><div id="help-out"></div>`;
  BEModels.fill($('#help-model-sel'), 'help');
  $('#help-form').onsubmit = ev => { ev.preventDefault(); helpAsk($('#help-q').value); };
}
async function helpAsk(q) {
  const out = $('#help-out'); out.innerHTML = '<p class="wait" id="help-wait">Reading help notes…</p><button type="button" id="help-stop">Stop</button><div class="ans" id="help-live"></div>'; let live = '', secs = [], stopped = false;
  const hab = new AbortController(); $('#help-stop').onclick = () => hab.abort(); const hprog = BEProgress.start($('#help-wait'), {initial: 'Reading help notes…'});   // BE-21
  await BEModels.load(); try { await stream('api/ai/help', {question: q, model: BEModels.send('help')}, ev => { if (ev.t === 'pack') secs = ev.sections; if (ev.t === 'progress' || ev.t === 'thinking' || ev.t === 'timing') hprog.event(ev); if (ev.t === 'tok') { live += ev.s; const hl = $('#help-live'); if (hl) hl.textContent = live; } if (ev.t === 'error') { const hw = $('#help-wait'); if (hw) hw.outerHTML = `<p class="err">${esc(ev.error)}</p>`; } 
    if (ev.t === 'final') out.innerHTML = (ev.backend_notice ? `<div class="grok-note warn backend-notice" role="status">${esc(ev.backend_notice)}</div>` : '') + `<div class="lbl">${esc(ev.label)}</div><div class="ans">${esc(ev.text)}</div>${ev.model ? `<div class="dim turnstat">model ${esc(ev.model)}${ev.model_note ? ' · ' + esc(ev.model_note) : ''}</div>` : ''}<details class="pack"><summary>Help sections used (${secs.length})</summary><ul>${secs.map(s => `<li>${esc(s.title)} <span class="dim">${esc(s.id)}</span></li>`).join('')}</ul></details>`; }, hab.signal); } catch (e) { stopped = e.name === 'AbortError'; if (!stopped) out.innerHTML = `<p class="err">${esc(e.message)}</p>`; }
  { const sm = hprog.summary(); if (sm && !stopped && out.querySelector('.ans')) out.insertAdjacentHTML('beforeend', `<div class="dim turnstat timing">${esc(sm)}</div>`); }
  hprog.stop(); const hs = $('#help-stop'); if (hs) hs.remove(); if (stopped) { const hw = $('#help-wait'); if (hw) hw.textContent = 'Stopped.'; }
}
async function openSources() {
  const s = await api('sources'); $('#drawer').hidden = false; $('#drawer').classList.remove('wide'); $('#drawer-title').textContent = 'Sources & licenses';
  $('#drawer-body').innerHTML = `<table class="src-t">${s.sources.map(x => `<tr><td><b>${esc(x.name)}</b><br>${esc(x.license)}<br><span class="dim">${esc(x.version)}</span><br><a href="${esc(x.url)}" target="_blank" rel="noopener">${esc(x.url)}</a><br><i>${esc(x.attribution)}</i></td></tr>`).join('')}</table>
   <p><b>ESV:</b> ${esc(S.meta.esv.notice)} <a href="https://www.esv.org" target="_blank" rel="noopener">www.esv.org</a></p>` +
   (S.meta.esv_local ? `<p><b>${esc(S.meta.esv_local.source)}</b> (private, this PC only; imported ${esc(S.meta.esv_local.imported_at)}): ${esc(S.meta.esv_local.notice)}</p>` : '') +
   (S.meta.ontology ? `<p><b>Ontology db</b> ${esc(S.meta.ontology.file)}: ${Object.entries(S.meta.ontology.tables).map(([k, v]) => esc(k) + ' ' + v).join(', ')}</p>` : '');
}
// ---- BE-8: resizable Ask panel (drag its top edge; double-click resets; size saved in localStorage; re-clamped on window resize). Uses the shared BEResize helper (resize.js).
const ASK_DEFAULT_H = 300, ASK_MIN_H = 150, READER_MIN_H = 120;
function askBounds() { const m = $('#main'); const avail = m ? m.clientHeight - 8 : window.innerHeight; return {min: ASK_MIN_H, max: Math.max(ASK_MIN_H, avail - READER_MIN_H)}; }
function applyAskHeight(v) {
  document.documentElement.style.setProperty('--ask-h', v + 'px');
  const span = Math.max(0, v - ASK_DEFAULT_H);                       // the input box grows with the panel (a share of the extra height)
  document.documentElement.style.setProperty('--ask-input-h', Math.round(Math.min(220, 46 + span * 0.25)) + 'px');
}
function initAskResize() {
  if (!window.BEResize) return;
  BEResize.attach({handle: '#ask-resize', axis: 'y', sign: -1, key: 'bible_ask_h', defaultSize: () => ASK_DEFAULT_H, bounds: askBounds,
    getSize: () => $('#ask-panel').getBoundingClientRect().height, apply: v => applyAskHeight(v)});
}
// ---- BE-11: more drag handles (shared BEResize helper): Books list width, right column width, right column split (Original language height)
function initPanelResize() {
  if (!window.BEResize) return;
  const main = $('#main');
  const cols = () => { const r = main.getBoundingClientRect(); return r.width; };
  const READER_MIN_W = 320, GAP = 8;
  // Books list width (drag right = wider)
  BEResize.attach({handle: '#rz-books', axis: 'x', sign: 1, key: 'bible_books_w', defaultSize: () => 170,
    bounds: () => { const side = $('#side').getBoundingClientRect().width; return {min: 110, max: Math.max(110, cols() - side - READER_MIN_W - GAP)}; },
    getSize: () => $('#rail').getBoundingClientRect().width,
    apply: v => document.documentElement.style.setProperty('--books-w', v + 'px'), bodyClass: 'be-resizing-x'});
  // right column width (drag left = wider)
  BEResize.attach({handle: '#rz-side', axis: 'x', sign: -1, key: 'bible_side_w', defaultSize: () => 380,
    bounds: () => { const books = $('#rail').getBoundingClientRect().width; return {min: 220, max: Math.max(220, cols() - books - READER_MIN_W - GAP)}; },
    getSize: () => $('#side').getBoundingClientRect().width,
    apply: v => document.documentElement.style.setProperty('--side-w', v + 'px'), bodyClass: 'be-resizing-x'});
  // right column split: Original language height (drag up = taller)
  const side = $('#side');
  const wordsDefault = () => { const h = side.getBoundingClientRect().height; return Math.round(h * 2 / 5); };
  const rz = BEResize.attach({handle: '#rz-words', axis: 'y', sign: -1, key: 'bible_words_h', defaultSize: wordsDefault,
    bounds: () => { const h = side.getBoundingClientRect().height; return {min: 80, max: Math.max(80, h - 120)}; },
    getSize: () => $('#words-panel').getBoundingClientRect().height,
    apply: (v, save) => { side.classList.add('words-sized'); document.documentElement.style.setProperty('--words-h', v + 'px'); },
    onNoSaved: () => side.classList.remove('words-sized'), bodyClass: 'be-resizing-y'});   // unsized: original 3:2 split; double-click returns to it
}
// ---- BE-8: hover preview of verse text on verse links (cross-reference links, dictionary verse links, citations): ESV, KJV only where the ESV lacks the verse
const VPREV = {cache: new Map(), timer: null, el: null, cur: null};
function vprevTarget(t) { return t && t.closest ? t.closest('#xref-body a.r[data-o], a.bref[data-osis], a.cite[data-ref]') : null; }
function vprevKey(a) {
  if (a.dataset.o) return a.dataset.end && a.dataset.end !== a.dataset.o ? a.dataset.o + '-' + a.dataset.end : a.dataset.o;
  if (a.dataset.osis) return a.dataset.osis;
  const r = (a.dataset.ref || '').replace(/[\u2013\u2014]/g, '-');
  return r || null;
}
async function vprevShow(a) {
  const key = vprevKey(a); if (!key) return;
  VPREV.cur = a;
  let items = VPREV.cache.get(key);
  if (!items) { try { items = (await api('vtext?osis=' + encodeURIComponent(key))).items; } catch (e) { items = []; } VPREV.cache.set(key, items); }
  if (VPREV.cur !== a || !items.length) return;
  if (!VPREV.el) { VPREV.el = document.createElement('div'); VPREV.el.id = 'vprev'; document.body.appendChild(VPREV.el); }
  const trs = [...new Set(items.map(i => i.translation))].join('+');
  const lab = a.dataset.label || (items.length > 1 ? items[0].ref + '\u2013' + items[items.length - 1].osis.split('.').pop() : items[0].ref);
  VPREV.el.innerHTML = `<div class="vp-ref">${esc(lab)} <span class="dim">(${esc(trs)})</span></div>` +
    `<div class="vp-t">${items.map(i => esc((i.text || '').replace(/^\u00b6\s*/, ''))).join(' ')}</div>`;
  const r = a.getBoundingClientRect(), el = VPREV.el; el.hidden = false; el.style.left = '0px'; el.style.top = '0px';
  const w = el.getBoundingClientRect().width, h = el.getBoundingClientRect().height;
  let left = Math.min(window.innerWidth - w - 8, Math.max(8, r.left)), top = r.bottom + 6;
  if (top + h > window.innerHeight - 8) top = Math.max(8, r.top - h - 6);
  el.style.left = left + 'px'; el.style.top = top + 'px';
}
function vprevHide() { clearTimeout(VPREV.timer); VPREV.cur = null; if (VPREV.el) VPREV.el.hidden = true; }
document.addEventListener('pointerover', ev => { const a = vprevTarget(ev.target); if (!a) return; clearTimeout(VPREV.timer); VPREV.timer = setTimeout(() => vprevShow(a), 350); });
document.addEventListener('pointerout', ev => { const a = vprevTarget(ev.target); if (a && !(ev.relatedTarget && a.contains(ev.relatedTarget))) vprevHide(); });
document.addEventListener('scroll', vprevHide, true);

init();
window.beGoto = osis => { const [b, c] = osis.split('.'); const bk = S.books.find(x => x.osis === b); S.ref = (bk ? bk.name : b) + ' ' + c; S.sel = osis; load(); };   // used by the reference reader (ref.js)

window.BEApp = { state: S, api, go: ref => { S.ref = ref; load(); }, select, showTab, showEntity, openArticle, openGallery: q => { if (typeof openGallery === 'function') openGallery(q); else { const b = $('#gallery-btn'); if (b) b.click(); } }, openMedia: item => { if (typeof showMedia === 'function') showMedia(item); }, openSources: async () => { const a = $('#sources-link'); if (a) a.click(); } };
