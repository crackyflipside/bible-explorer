/* BE-47: AIT "AI Translation (machine, from Hebrew/Greek + KJV)" reader column, headings, verse detail, profile/glossary, batch; commentary translation display. */
(function () {
  'use strict';
  const L = window.BEI18N;
  const t = k => (L && L.t) ? L.t(k) : k;
  const E = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  const $ = s => document.querySelector(s);
  async function j(url, body) {
    const opt = body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
    const r = await fetch(url, Object.assign({ credentials: 'same-origin' }, opt));
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.error || ('HTTP ' + r.status));
    return d;
  }
  const A = { lang: 'en', chapter: null };
  window.BEAIT = A;
  const LABEL = 'AI Translation (machine)';

  function uiLang() { return (L && L.lang) || 'en'; }

  function addCheckbox() { keepHash(); }
  // Keep AIT in the hash: harmless if app.js already keeps it.
  function keepHash() {
    if (!savedHas()) return;
    const h = new URLSearchParams(location.hash.slice(1));
    const tr = (h.get('tr') || '').split(',').filter(Boolean);
    if (tr.length && !tr.includes('AIT')) { tr.push('AIT'); h.set('tr', tr.join(',')); history.replaceState(null, '', '#' + h.toString()); }
  }
  function savedHas() { try { return (localStorage.getItem('bible_tr') || '').split(',').includes('AIT'); } catch (e) { return false; } }

  function aitOn() {
    const h = new URLSearchParams(location.hash.slice(1));
    return (h.get('tr') || '').split(',').includes('AIT') || !!$('#tr-boxes input[value="AIT"]:checked');
  }

  function currentChapter() {
    const r = document.querySelector('#reader-body tr[data-o]');
    if (!r) return null;
    const [b, c] = r.dataset.o.split('.');
    return { book: b, chapter: parseInt(c, 10) };
  }

  async function decorate() {
    keepHash(); addCheckbox();
    const lang = uiLang(); A.lang = lang;
    const body = $('#reader-body'); if (!body) return;
    const table = body.querySelector('table.rd'); if (!table) return;
    const cur = currentChapter(); if (!cur) return;
    // section headings: when the interface is not English, ESV headings are not shown; AIT headings (own wording) are shown instead when available
    let data = null;
    const need = aitOn() || lang !== 'en';
    if (need) { try { data = await j('api/ait/chapter?book=' + encodeURIComponent(cur.book) + '&chapter=' + cur.chapter + '&lang=' + encodeURIComponent(lang)); } catch (e) { data = null; } }
    A.chapter = data;
    if (aitOn()) renderColumn(table, data, lang, cur);
    renderHeadings(table, data, lang);
    renderBar(data, lang, cur);
    commentary();
  }

  function renderColumn(table, data, lang, cur) {
    const heads = [...table.querySelectorAll('thead th')];
    const idx = heads.findIndex(th => th.textContent.trim().startsWith('AIT'));
    if (idx < 0) return;
    const th = heads[idx]; th.classList.add('ait-col');
    if (!th.querySelector('.ait-badge')) th.insertAdjacentHTML('beforeend', ' <span class="ait-badge" title="' + E(t('AI Translation (machine, from Hebrew/Greek + KJV). Machine translation and interpretation, not a published Bible.')) + '">' + E(t(LABEL)) + ' · ' + E(lang) + '</span>');
    const by = {}; if (data) for (const v of data.verses) by[v.osis] = v;
    table.querySelectorAll('tbody tr[data-o]').forEach(tr => {
      const td = tr.children[idx]; if (!td) return;
      td.classList.add('ait-col', 'ait-text'); td.dir = 'auto';
      const v = by[tr.dataset.o];
      const key = (v && v.text) ? v.text : '';
      if (td.dataset.aitKey === key + lang) return;
      td.dataset.aitKey = key + lang;
      if (v && v.text) td.innerHTML = '<span class="ait-verse">' + E(v.text) + '</span>' + ((v.glossary_misses && v.glossary_misses.length) ? ' <span class="ait-gloss-miss" title="' + E(t('A locked glossary name is missing from this machine translation')) + '">' + E(t('Glossary name missing')) + ': ' + E(v.glossary_misses.map(g => g.term).join(', ')) + '</span>' : '') + ' <button type="button" class="ait-detail-btn" data-o="' + E(tr.dataset.o) + '" title="' + E(t('Show this verse next to the original-language words and KJV')) + '">ⓘ</button>';
      else td.innerHTML = '<span class="off">' + E(t('Not translated yet')) + '</span>';
      const btn = td.querySelector('.ait-detail-btn'); if (btn) btn.onclick = ev => { ev.stopPropagation(); openDetail(btn.dataset.o); };
    });
  }

  function renderHeadings(table, data, lang) {
    table.querySelectorAll('tr.ait-heading').forEach(e => e.remove());
    const ptitles = table.querySelectorAll('tr.ptitle, tr.ehead');
    if (lang === 'en' && !aitOn()) { ptitles.forEach(r => r.hidden = false); return; }
    if (lang !== 'en') ptitles.forEach(r => r.hidden = true);   // copyrighted headings are not translated; AIT headings replace them
    if (!data || !data.headings || !data.headings.length) return;
    const cols = table.querySelector('thead tr').children.length;
    for (const h of data.headings) {
      const row = [...table.querySelectorAll('tbody tr[data-o]')].find(tr => parseInt(tr.dataset.o.split('.')[2], 10) === h.before_verse);
      if (!row) continue;
      const tr = document.createElement('tr'); tr.className = 'ait-heading';
      tr.innerHTML = '<td></td><td colspan="' + (cols - 1) + '"><b dir="auto">' + E(h.text) + '</b> <span class="dim ait-badge">' + E(t('AI section heading (machine)')) + '</span></td>';
      row.parentNode.insertBefore(tr, row);
    }
  }

  function renderBar(data, lang, cur) {
    let bar = $('#ait-bar');
    const show = aitOn() || (lang !== 'en');
    if (!show) { if (bar) bar.remove(); return; }
    if (!bar) { bar = document.createElement('div'); bar.id = 'ait-bar'; bar.className = 'ait-bar'; const rb = $('#reader-body'); rb.parentNode.insertBefore(bar, rb); }
    const missing = data ? data.missing.length : 0;
    const total = data ? data.verses.length : 0;
    bar.innerHTML = '<span class="ait-badge">' + E(t(LABEL)) + '</span> <span class="dim">' + E(t('Language')) + ': ' + E(lang) + ' · ' + E(total - missing) + '/' + E(total) + ' ' + E(t('verses')) + '</span> ' +
      (missing ? '<button type="button" id="ait-gen">' + E(t('Translate this chapter')) + '</button> ' : '<button type="button" id="ait-regen">' + E(t('Regenerate chapter')) + '</button> ') +
      '<button type="button" id="ait-prof">' + E(t('Profile & glossary')) + '</button> <button type="button" id="ait-batch">' + E(t('Batch…')) + '</button> <span id="ait-msg" class="dim" role="status" aria-live="polite"></span>';
    const msg = s => { const m = $('#ait-msg'); if (m) m.textContent = s; };
    const gen = async force => { msg(t('Translating with the local AI…')); try { const r = await j('api/ait/generate', { lang, book: cur.book, chapter: cur.chapter, force }); if (!r.ok) { msg(r.message || (r.problems || []).join('; ')); return; } const tb = $('#reader-body table.rd'); if (tb) delete tb.dataset.aitDone; decorate(); } catch (e) { msg(e.message); } };
    const g = $('#ait-gen'); if (g) g.onclick = () => gen(false);
    const rg = $('#ait-regen'); if (rg) rg.onclick = () => gen(true);
    $('#ait-prof').onclick = () => openProfile();
    $('#ait-batch').onclick = () => openBatch();
  }

  async function openDetail(osis) {
    const lang = uiLang();
    const d = await j('api/ait/verse?osis=' + encodeURIComponent(osis) + '&lang=' + encodeURIComponent(lang));
    const dr = $('#drawer'); dr.hidden = false; dr.classList.add('wide');
    $('#drawer-title').textContent = 'AI Translation verse detail';
    const words = (d.words || []).map(w => '<tr><td>' + E(w.pos) + '</td><td class="' + (w.lang === 'hbo' ? 'heb' : 'grk') + '" data-no-i18n>' + E(w.surface) + '</td><td data-no-i18n>' + E(w.translit || '') + '</td><td>' + E(w.strong || '') + '</td><td class="mono">' + E(w.morph || '') + '</td><td data-no-i18n>' + E(w.gloss || '') + '</td></tr>').join('');
    $('#drawer-body').innerHTML = '<p class="ait-badge">' + E(t('AI Translation (machine, from Hebrew/Greek + KJV). Machine translation and interpretation, not a published Bible.')) + '</p>' +
      '<div class="ait-detail"><div><h4>AIT · ' + E(lang) + '</h4><p class="ait-text" dir="auto">' + E(d.ait && d.ait.text ? d.ait.text : t('Not translated yet')) + '</p>' +
      (d.ait && d.ait.model ? '<p class="dim small">' + E(t('Model')) + ': ' + E(d.ait.model) + ' · ' + E(t('Profile version')) + ' ' + E(d.ait.profile_version) + ' · ' + E(d.ait.created_at) + '</p>' : '') + '</div>' +
      '<div><h4>KJV</h4><p data-no-i18n>' + E(d.kjv) + '</p></div></div>' +
      '<h4>' + E(t('Original-language words')) + '</h4><table class="tr-table"><thead><tr><th>#</th><th>' + E(t('Word')) + '</th><th>' + E(t('Transliteration')) + '</th><th>Strong</th><th>' + E(t('Morphology')) + '</th><th>' + E(t('Gloss')) + '</th></tr></thead><tbody>' + words + '</tbody></table>';
  }

  async function openProfile() {
    const lang = uiLang();
    const p = await j('api/ait/profile?lang=' + encodeURIComponent(lang));
    const dr = $('#drawer'); dr.hidden = false; dr.classList.add('wide');
    $('#drawer-title').textContent = 'AI Translation profile';
    $('#drawer-body').innerHTML = '<p class="dim">' + E(t('Language')) + ': ' + E(lang) + ' · ' + E(t('Profile version')) + ' ' + E(p.version) + '</p>' +
      '<h4>' + E(t('Style guide')) + '</h4><textarea id="ait-style" rows="4" style="width:100%" dir="auto">' + E(p.style_guide) + '</textarea> <button type="button" id="ait-style-save">' + E(t('Save')) + '</button>' +
      '<h4>' + E(t('Glossary')) + '</h4><div class="lang-row"><input id="gl-strong" placeholder="H3068" size="8"> <input id="gl-term" placeholder="' + E(t('Term')) + '" size="18"> <label><input type="checkbox" id="gl-lock"> ' + E(t('Locked')) + '</label> <button type="button" id="gl-add">' + E(t('Add')) + '</button></div>' +
      '<table class="tr-table"><thead><tr><th>Strong</th><th>' + E(t('Lemma')) + '</th><th>' + E(t('Term')) + '</th><th>' + E(t('Origin')) + '</th><th>' + E(t('Uses')) + '</th><th>' + E(t('Locked')) + '</th><th></th></tr></thead><tbody>' +
      p.glossary.map(g => '<tr><td>' + E(g.strong) + '</td><td data-no-i18n>' + E(g.lemma || '') + '</td><td><input class="gl-term" data-s="' + E(g.strong) + '" value="' + E(g.term) + '" dir="auto"></td><td>' + E(t(g.origin)) + '</td><td>' + E(g.uses) + '</td><td><input type="checkbox" class="gl-lk" data-s="' + E(g.strong) + '"' + (g.locked ? ' checked' : '') + '></td><td><button type="button" class="gl-del" data-s="' + E(g.strong) + '">' + E(t('Remove')) + '</button></td></tr>').join('') + '</tbody></table>';
    $('#ait-style-save').onclick = async () => { await j('api/ait/profile', { lang, style_guide: $('#ait-style').value }); openProfile(); };
    $('#gl-add').onclick = async () => { await j('api/ait/glossary', { lang, strong: $('#gl-strong').value, term: $('#gl-term').value, locked: $('#gl-lock').checked }); openProfile(); };
    document.querySelectorAll('.gl-term').forEach(i => i.onchange = async () => { await j('api/ait/glossary', { lang, strong: i.dataset.s, term: i.value }); });
    document.querySelectorAll('.gl-lk').forEach(i => i.onchange = async () => { await j('api/ait/glossary', { lang, strong: i.dataset.s, locked: i.checked }); });
    document.querySelectorAll('.gl-del').forEach(b => b.onclick = async () => { await j('api/ait/glossary', { lang, strong: b.dataset.s, delete: true }); openProfile(); });
  }
  A.openProfile = openProfile;

  async function openBatch() {
    const lang = uiLang();
    const dr = $('#drawer'); dr.hidden = false;
    $('#drawer-title').textContent = 'AI Translation batch';
    $('#drawer-body').innerHTML = '<div class="lang-row"><button type="button" id="bt-start">' + E(t('Start batch')) + '</button> <button type="button" id="bt-pause">' + E(t('Pause')) + '</button> <button type="button" id="bt-resume">' + E(t('Resume')) + '</button> <button type="button" id="bt-stop">' + E(t('Stop')) + '</button></div><div id="bt-status" class="dim"></div>';
    const upd = async () => { const s = await j('api/ait/batch'); const el = $('#bt-status'); if (el) el.textContent = (s.running ? t('Running') : t('Idle')) + (s.paused ? ' · ' + t('Paused') : '') + ' · ' + s.done + '/' + s.total + ' · ' + t('failed') + ' ' + s.failed + (s.current ? ' · ' + s.current : ''); if ($('#bt-status') && s.running) setTimeout(upd, 2000); };
    $('#bt-start').onclick = async () => { await j('api/ait/batch', { action: 'start', lang }); upd(); };
    $('#bt-pause').onclick = async () => { await j('api/ait/batch', { action: 'pause' }); upd(); };
    $('#bt-resume').onclick = async () => { await j('api/ait/batch', { action: 'resume' }); upd(); };
    $('#bt-stop').onclick = async () => { await j('api/ait/batch', { action: 'stop' }); upd(); };
    upd();
  }

  // ---------------- commentary translations ----------------
  async function commentary() {
    const lang = uiLang();
    const cards = [...document.querySelectorAll('#comm-body article.br-comm-card')];
    if (!cards.length) return;
    if (lang === 'en') { cards.forEach(c => c.querySelectorAll('.ct-bar, .ct-text').forEach(x => x.remove())); return; }
    const ids = cards.map(c => c.dataset.cid).filter(Boolean);
    if (!ids.length) return;
    let d; try { d = await j('api/commentary/i18n?lang=' + encodeURIComponent(lang) + '&ids=' + ids.join(',')); } catch (e) { return; }
    for (const c of cards) {
      const id = c.dataset.cid; if (!id || c.dataset.ctLang === lang) continue;
      c.dataset.ctLang = lang;
      const src = c.querySelector('.br-comm-text'); if (!src) continue;
      const tr = d.items[id];
      const bar = document.createElement('div'); bar.className = 'ct-bar';
      if (tr) {
        const tx = document.createElement('div'); tx.className = 'ct-text'; tx.dir = 'auto'; tx.textContent = tr.text;
        src.hidden = true; src.after(tx);
        bar.innerHTML = '<span class="ait-badge">' + E(t('Machine translation (AI)')) + ' · ' + E(lang) + (tr.model ? ' · ' + E(tr.model) : '') + '</span> <button type="button" class="ct-toggle">' + E(t('Show original')) + '</button>';
        tx.after(bar);
        bar.querySelector('.ct-toggle').onclick = ev => { const showOrig = src.hidden; src.hidden = !showOrig; tx.hidden = showOrig; ev.target.textContent = showOrig ? t('Show translation') : t('Show original'); };
      } else {
        bar.innerHTML = '<button type="button" class="ct-make">' + E(t('Translate with local AI')) + ' (' + E(lang) + ')</button>';
        src.after(bar);
        bar.querySelector('.ct-make').onclick = async ev => { ev.target.textContent = t('Translating with the local AI…'); try { await j('api/commentary/i18n/translate', { ids: [parseInt(id, 10)], lang }); c.dataset.ctLang = ''; bar.remove(); commentary(); } catch (e) { ev.target.textContent = e.message; } };
      }
    }
  }
  A.commentary = commentary;
  A.onLanguage = () => { const tb = $('#reader-body table.rd'); if (tb) delete tb.dataset.aitDone; document.querySelectorAll('#comm-body article').forEach(c => c.dataset.ctLang = ''); setTimeout(decorate, 100); };

  // tag commentary cards with their comment id: the API now returns id; match by order after each load
  const origFetch = window.fetch;
  window.fetch = async function (input, init) {
    const res = await origFetch.call(this, input, init);
    try {
      const u = typeof input === 'string' ? input : (input && input.url) || '';
      if (/api\/commentary\?/.test(u)) {
        res.clone().json().then(d => { setTimeout(() => tagCards(d), 60); }).catch(() => {});
      }
      if (/api\/passage\?/.test(u)) setTimeout(decorate, 250);
    } catch (e) {}
    return res;
  };
  function tagCards(d) {
    const cards = [...document.querySelectorAll('#comm-body article.br-comm-card')];
    (d.items || []).forEach((it, i) => { if (cards[i] && it.id != null) { cards[i].dataset.cid = it.id; cards[i].dataset.src = it.source_id; } });
    commentary();
  }

  let timer = null;
  const obs = new MutationObserver(() => { clearTimeout(timer); timer = setTimeout(() => { addCheckbox(); if ($('#reader-body table.rd') && !$('#reader-body table.rd').dataset.aitChecked) { $('#reader-body table.rd').dataset.aitChecked = '1'; decorate(); } }, 200); });
  function boot() { addCheckbox(); obs.observe(document.body, { childList: true, subtree: true }); setTimeout(decorate, 1500); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot); else boot();
})();
