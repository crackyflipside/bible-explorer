/* BE-47: language settings, translations tool, language packs, command palette, AIT Bible controls, commentary translation display. */
(function () {
  'use strict';
  const L = window.BEI18N;
  const t = k => (L && L.t) ? L.t(k) : k;
  const E = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  async function j(url, body) {
    const opt = body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
    const r = await fetch(url, Object.assign({ credentials: 'same-origin' }, opt));
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.error || ('HTTP ' + r.status));
    return d;
  }
  const $ = s => document.querySelector(s);
  function drawer() { return { d: $('#drawer'), t: $('#drawer-title'), b: $('#drawer-body') }; }
  function openDrawer(title) { const x = drawer(); x.d.hidden = false; x.d.classList.add('wide'); x.t.textContent = title; return x.b; }
  let LANGS = [];
  async function langs() { const d = await j('api/i18n/languages'); LANGS = d.languages; return d; }
  function langOptions(sel, includeSame) {
    let h = includeSame ? '<option value="same"' + (sel === 'same' ? ' selected' : '') + '>' + E(t('Same as interface language')) + '</option>' : '';
    for (const l of LANGS) h += '<option value="' + E(l.code) + '"' + (l.code === sel ? ' selected' : '') + '>' + E(l.native_name) + ' — ' + E(l.name) + ' (' + E(l.code) + ')' + (l.dir === 'rtl' ? ' · RTL' : '') + '</option>';
    return h;
  }
  const fmtBytes = n => n == null ? '' : n < 1024 ? n + ' B' : n < 1048576 ? (n / 1024).toFixed(1) + ' KB' : (n / 1048576).toFixed(1) + ' MB';

  // ---------------- Settings: language controls appended to the AI backend settings drawer ----------------
  async function settingsSection() {
    const body = $('#drawer-body'); if (!body || $('#lang-settings')) return;
    const d = await langs(); const st = d.settings;
    const box = document.createElement('section'); box.id = 'lang-settings'; box.className = 'lang-settings';
    box.innerHTML = '<h3 class="lang-h">' + E(t('Language')) + '</h3>' +
      '<div class="lang-row"><label for="ui-lang-sel">' + E(t('Interface language')) + '</label> <select id="ui-lang-sel">' + langOptions(st.ui_language) + '</select>' +
      ' <input id="ui-lang-custom" placeholder="' + E(t('Custom code, e.g. pt-BR')) + '" size="16" aria-label="' + E(t('Custom language code')) + '"> <button type="button" id="ui-lang-custom-btn">' + E(t('Use code')) + '</button></div>' +
      '<p class="dim small">' + E(t('Changes menus, headings, tabs, buttons, book names and the AI Translation Bible. Bible verse text stays in its own translation.')) + '</p>' +
      '<div class="lang-row"><label for="out-lang-sel">' + E(t('AI output language')) + '</label> <select id="out-lang-sel">' + langOptions(st.output_language, true) + '</select></div>' +
      '<p class="dim small">' + E(t('Applies to Ask, Help chat and every AI answer. Verse references and quoted Bible text stay exactly as the source translation gives them, with the translation name shown.')) + '</p>' +
      '<div class="lang-row"><button type="button" id="open-translations">' + E(t('Translations tool…')) + '</button> <button type="button" id="open-packs">' + E(t('Language packs…')) + '</button> <button type="button" id="open-ait-profile">' + E(t('AI Translation profile…')) + '</button></div>' +
      '<div id="lang-msg" class="dim" role="status" aria-live="polite"></div>';
    body.appendChild(box);
    const msg = s => { const m = $('#lang-msg'); if (m) m.textContent = s; };
    $('#ui-lang-sel').onchange = async ev => { try { await L.setLanguage(ev.target.value); msg(t('Interface language saved.')); refreshSettings(); } catch (e) { msg(e.message); } };
    $('#ui-lang-custom-btn').onclick = async () => { const v = $('#ui-lang-custom').value.trim(); if (!v) return; try { await j('api/i18n/language/add', { code: v }); await L.setLanguage(v); refreshSettings(); } catch (e) { msg(e.message); } };
    $('#out-lang-sel').onchange = async ev => { try { const s = await j('api/i18n/settings', { output_language: ev.target.value }); L.settings = s; msg(t('AI output language saved.')); } catch (e) { msg(e.message); } };
    $('#open-translations').onclick = () => openTranslations();
    $('#open-packs').onclick = () => openPacks();
    $('#open-ait-profile').onclick = () => window.BEAIT && BEAIT.openProfile();
  }
  function refreshSettings() { const b = $('#drawer-body'); const s = $('#lang-settings'); if (s) s.remove(); setTimeout(settingsSection, 50); }
  const mo = new MutationObserver(() => {
    const title = $('#drawer-title'); const d = $('#drawer');
    if (d && !d.hidden && title && /backend settings|ajustes del motor|AI backend/i.test(title.textContent + ' ' + (title.dataset.en || '')) && $('#backend-form') && !$('#lang-settings')) settingsSection().catch(console.error);
  });

  // ---------------- Translations tool ----------------
  let TR = { lang: 'es', filter: '', only: 'all', tab: 'strings' };
  async function openTranslations(lang) {
    await langs();
    if (lang) TR.lang = lang;
    if (TR.lang === 'en') TR.lang = 'es';
    const b = openDrawer('Translations tool');
    b.innerHTML = '<div class="i18n-editor" data-no-i18n></div>';
    await renderTranslations(b.firstChild);
  }
  async function renderTranslations(root) {
    const [cat, st] = await Promise.all([j('api/i18n/catalog?lang=' + encodeURIComponent(TR.lang)), j('api/i18n/status?lang=' + encodeURIComponent(TR.lang))]);
    const en = await j('api/i18n/catalog?lang=en');
    const translated = new Set(cat.translated);
    const drafts = cat.drafts || {};
    const keys = Object.keys(en.strings).sort();
    const f = TR.filter.toLowerCase();
    const rows = keys.filter(k => {
      if (TR.only === 'missing' && translated.has(k)) return false;
      if (TR.only === 'drafts' && !drafts[k]) return false;
      if (f && !(k.toLowerCase().includes(f) || String(cat.strings[k] || '').toLowerCase().includes(f))) return false;
      return true;
    });
    const opts = LANGS.filter(l => l.code !== 'en').map(l => '<option value="' + E(l.code) + '"' + (l.code === TR.lang ? ' selected' : '') + '>' + E(l.native_name) + ' (' + E(l.code) + ')</option>').join('');
    root.innerHTML = '<div class="lang-row"><label>' + E(t('Language')) + ' <select id="tr-lang">' + opts + '</select></label>' +
      ' <input id="tr-new" placeholder="' + E(t('New language code')) + '" size="12"> <button type="button" id="tr-add">' + E(t('Add language (copy from English)')) + '</button>' +
      ' <button type="button" id="tr-export">' + E(t('Export JSON')) + '</button> <label class="btn-like">' + E(t('Import JSON')) + ' <input type="file" id="tr-import" accept="application/json" hidden></label>' +
      ' <button type="button" id="tr-draft">' + E(t('Draft missing with local AI')) + '</button> <button type="button" id="tr-accept-all">' + E(t('Accept all drafts')) + '</button></div>' +
      '<div class="lang-row"><span id="tr-stats">' + E(st.translated + ' / ' + st.total + ' ' + t('translated') + ' · ' + (st.total - st.translated) + ' ' + t('untranslated') + ' · ' + st.drafts + ' ' + t('machine drafts')) + '</span>' +
      ' <input id="tr-filter" placeholder="' + E(t('Filter')) + '" value="' + E(TR.filter) + '"> <select id="tr-only"><option value="all">' + E(t('All strings')) + '</option><option value="missing"' + (TR.only === 'missing' ? ' selected' : '') + '>' + E(t('Untranslated only')) + '</option><option value="drafts"' + (TR.only === 'drafts' ? ' selected' : '') + '>' + E(t('Machine drafts only')) + '</option></select>' +
      ' <button type="button" id="tr-tab-labels">' + E(t('Data display names')) + '</button></div>' +
      '<div id="tr-msg" class="dim" role="status" aria-live="polite"></div>' +
      '<div class="tr-table-wrap"><table class="tr-table"><thead><tr><th>' + E(t('English')) + '</th><th>' + E(t('Translation')) + '</th><th>' + E(t('Status')) + '</th></tr></thead><tbody>' +
      rows.slice(0, 1500).map(k => {
        const dr = drafts[k];
        const val = dr ? dr.text : (translated.has(k) ? cat.strings[k] : '');
        const status = dr ? '<span class="tr-draft">' + E(t('machine draft')) + '</span> <button type="button" class="tr-accept" data-k="' + E(k) + '">' + E(t('Accept')) + '</button> <button type="button" class="tr-discard" data-k="' + E(k) + '">' + E(t('Discard')) + '</button>'
          : translated.has(k) ? E(t('translated')) : '<span class="tr-missing">' + E(t('untranslated')) + '</span>';
        return '<tr><td class="tr-key" dir="ltr">' + E(k) + '</td><td><input class="tr-val" data-k="' + E(k) + '" value="' + E(val) + '" dir="auto"></td><td>' + status + '</td></tr>';
      }).join('') + '</tbody></table></div>' + (rows.length > 1500 ? '<p class="dim">' + E(t('Showing the first verses only.')) + '</p>' : '');
    const msg = s => { const m = root.querySelector('#tr-msg'); if (m) m.textContent = s; };
    root.querySelector('#tr-lang').onchange = ev => { TR.lang = ev.target.value; renderTranslations(root); };
    root.querySelector('#tr-add').onclick = async () => { const v = root.querySelector('#tr-new').value.trim(); if (!v) return; try { const r = await j('api/i18n/language/add', { code: v }); await langs(); TR.lang = r.lang; renderTranslations(root); } catch (e) { msg(e.message); } };
    root.querySelector('#tr-filter').oninput = ev => { TR.filter = ev.target.value; clearTimeout(TR._t); TR._t = setTimeout(() => renderTranslations(root).then(() => { const i = root.querySelector('#tr-filter'); i.focus(); i.setSelectionRange(i.value.length, i.value.length); }), 350); };
    root.querySelector('#tr-only').onchange = ev => { TR.only = ev.target.value; renderTranslations(root); };
    root.querySelectorAll('.tr-val').forEach(inp => inp.onchange = async () => { try { await j('api/i18n/override', { lang: TR.lang, key: inp.dataset.k, value: inp.value }); if (L.lang === TR.lang) { await L.setLanguage(TR.lang, false); } msg(t('Saved.')); } catch (e) { msg(e.message); } });
    root.querySelectorAll('.tr-accept').forEach(b => b.onclick = async () => { await j('api/i18n/drafts/accept', { lang: TR.lang, keys: [b.dataset.k] }); renderTranslations(root); });
    root.querySelectorAll('.tr-discard').forEach(b => b.onclick = async () => { await j('api/i18n/drafts/discard', { lang: TR.lang, keys: [b.dataset.k] }); renderTranslations(root); });
    root.querySelector('#tr-accept-all').onclick = async () => { const r = await j('api/i18n/drafts/accept', { lang: TR.lang }); msg(r.accepted + ' ' + t('accepted')); renderTranslations(root); };
    root.querySelector('#tr-draft').onclick = async () => { msg(t('Asking the local AI…')); try { const r = await j('api/i18n/draft', { lang: TR.lang, limit: 40 }); await renderTranslations(root); const m = root.querySelector('#tr-msg'); if (m) m.textContent = r.drafted + ' ' + t('machine drafts') + ' (' + (r.model || '') + ')'; } catch (e) { msg(e.message); } };
    root.querySelector('#tr-export').onclick = () => { const a = document.createElement('a'); a.href = 'api/i18n/export?lang=' + encodeURIComponent(TR.lang); a.download = 'bible-explorer-' + TR.lang + '.json'; a.click(); };
    root.querySelector('#tr-import').onchange = async ev => { const file = ev.target.files[0]; if (!file) return; try { const data = JSON.parse(await file.text()); const r = await j('api/i18n/import', { lang: TR.lang, catalog: data }); await renderTranslations(root); if (L.lang === TR.lang) await L.setLanguage(TR.lang, false); } catch (e) { msg(e.message); } };
    root.querySelector('#tr-tab-labels').onclick = () => renderLabels(root);
  }
  async function renderLabels(root) {
    const d = await j('api/i18n/labels?lang=' + encodeURIComponent(TR.lang) + '&limit=400');
    root.innerHTML = '<div class="lang-row"><button type="button" id="lb-back">' + E(t('Back to UI strings')) + '</button> <b>' + E(t('Data display names')) + '</b> <span class="dim">' + E(d.total) + '</span>' +
      ' <button type="button" id="lb-draft">' + E(t('Draft missing with local AI')) + '</button> <button type="button" id="lb-accept">' + E(t('Accept all drafts')) + '</button></div><div id="tr-msg" class="dim" role="status"></div>' +
      '<table class="tr-table"><thead><tr><th>' + E(t('Type')) + '</th><th>' + E(t('English')) + '</th><th>' + E(t('Display name')) + '</th><th>' + E(t('Status')) + '</th></tr></thead><tbody>' +
      d.items.map(r => '<tr><td>' + E(r.type) + '</td><td dir="ltr">' + E(r.label) + '</td><td><input class="lb-val" data-id="' + E(r.id) + '" value="' + E(r.localized || r.draft || '') + '" dir="auto"></td><td>' + (r.draft && !r.localized ? '<span class="tr-draft">' + E(t('machine draft')) + '</span>' : r.localized ? E(t('translated')) : '<span class="dim">' + E(t('English fallback')) + '</span>') + '</td></tr>').join('') + '</tbody></table>';
    root.querySelector('#lb-back').onclick = () => renderTranslations(root);
    root.querySelectorAll('.lb-val').forEach(i => i.onchange = async () => { await j('api/i18n/labels/set', { lang: TR.lang, id: i.dataset.id, text: i.value }); if (L.lang === TR.lang) await L.setLanguage(TR.lang, false); });
    root.querySelector('#lb-draft').onclick = async () => { const m = root.querySelector('#tr-msg'); m.textContent = t('Asking the local AI…'); try { await j('api/i18n/labels/draft', { lang: TR.lang, limit: 40 }); renderLabels(root); } catch (e) { m.textContent = e.message; } };
    root.querySelector('#lb-accept').onclick = async () => { await j('api/i18n/labels/accept', { lang: TR.lang }); renderLabels(root); if (L.lang === TR.lang) await L.setLanguage(TR.lang, false); };
  }

  // ---------------- Language packs ----------------
  async function openPacks() {
    await langs();
    const b = openDrawer('Language packs');
    b.innerHTML = '<div id="packs-root"><p class="dim">' + E(t('Loading…')) + '</p></div>';
    await renderPacks();
  }
  async function renderPacks(manifest) {
    const root = $('#packs-root'); if (!root) return;
    const inst = await j('api/langpacks');
    let man = manifest;
    root.innerHTML = '<p>' + E(t('Optional commentary translation packs. Nothing is downloaded until you press Download. Each pack is one file per language; the checksum is verified before import.')) + '</p>' +
      '<div class="lang-row"><label>' + E(t('Manifest URL')) + ' <input id="packs-url" size="60" value="' + E(inst.manifest_url) + '" dir="ltr"></label> <button type="button" id="packs-save-url">' + E(t('Save')) + '</button> <button type="button" id="packs-check">' + E(t('Check for packs')) + '</button></div>' +
      '<div id="packs-msg" class="dim" role="status" aria-live="polite"></div>' +
      '<h4>' + E(t('Installed languages')) + '</h4>' +
      (inst.installed.length ? '<table class="tr-table"><thead><tr><th>' + E(t('Language')) + '</th><th>' + E(t('Version')) + '</th><th>' + E(t('Rows')) + '</th><th>' + E(t('Installed size')) + '</th><th></th></tr></thead><tbody>' +
        inst.installed.map(p => '<tr><td>' + E(p.lang) + '</td><td>' + E(p.version || '') + '</td><td>' + E(p.rows) + '</td><td>' + E(fmtBytes(p.bytes)) + '</td><td><button type="button" class="pack-un" data-lang="' + E(p.lang) + '">' + E(t('Uninstall')) + '</button></td></tr>').join('') + '</tbody></table>'
        : '<p class="dim">' + E(t('No language packs installed.')) + '</p>') +
      '<p class="dim small">' + E(t('Translation store size')) + ': ' + E(fmtBytes(inst.store_bytes)) + '</p>' +
      '<h4>' + E(t('Available packs')) + '</h4><div id="packs-avail">' + (man ? '' : '<p class="dim">' + E(t('Press "Check for packs" to read the manifest.')) + '</p>') + '</div>';
    const msg = s => { const m = $('#packs-msg'); if (m) m.textContent = s; };
    $('#packs-save-url').onclick = async () => { try { await j('api/langpacks/manifest-url', { url: $('#packs-url').value }); msg(t('Saved.')); } catch (e) { msg(e.message); } };
    $('#packs-check').onclick = async () => { msg(t('Loading…')); try { const m = await j('api/langpacks/manifest'); await renderPacks(m); const mm = $('#packs-msg'); if (mm) mm.textContent = m.error || ''; } catch (e) { msg(e.message); } };
    root.querySelectorAll('.pack-un').forEach(b => b.onclick = async () => { await j('api/langpacks/uninstall', { lang: b.dataset.lang }); renderPacks(man); });
    if (man) {
      const have = new Set(inst.installed.map(p => p.lang));
      $('#packs-avail').innerHTML = man.packs.length ? '<table class="tr-table"><thead><tr><th>' + E(t('Language')) + '</th><th>' + E(t('Version')) + '</th><th>' + E(t('Size')) + '</th><th>' + E(t('Sources')) + '</th><th>' + E(t('License')) + '</th><th></th></tr></thead><tbody>' +
        man.packs.map(p => '<tr><td>' + E(p.lang) + '</td><td>' + E(p.version || '') + '</td><td>' + E(fmtBytes(p.size)) + '</td><td>' + E(Array.isArray(p.sources) ? p.sources.join(', ') : (p.sources || '')) + '</td><td>' + E(p.license_notes || '') + '</td><td>' +
          (have.has(p.lang) ? E(t('Installed')) : '<button type="button" class="pack-dl" data-lang="' + E(p.lang) + '">' + E(t('Download')) + '</button>') + '</td></tr>').join('') + '</tbody></table>' : '<p class="dim">' + E(man.error || t('No packs listed.')) + '</p>';
      root.querySelectorAll('.pack-dl').forEach(b => b.onclick = async () => { msg(t('Downloading…')); try { const r = await j('api/langpacks/install', { lang: b.dataset.lang }); await renderPacks(man); const mm = $('#packs-msg'); if (mm) mm.textContent = t('Installed') + ': ' + r.imported + ' · ' + t('skipped') + ' ' + r.skipped; } catch (e) { msg(e.message); } });
    }
  }

  // ---------------- Command palette ----------------
  let PAL = { items: null, sel: 0, hits: [] };
  function palEl() {
    let p = $('#cmd-palette');
    if (p) return p;
    p = document.createElement('div'); p.id = 'cmd-palette'; p.hidden = true; p.setAttribute('role', 'dialog'); p.setAttribute('aria-label', 'Command palette');
    p.innerHTML = '<div class="cmd-box"><input id="cmd-input" placeholder="Go to screen or control… (Ctrl+K)" aria-label="Command palette search" autocomplete="off"><ul id="cmd-list" role="listbox"></ul><div class="dim small cmd-hint">Enter: open · Esc: close · Ctrl+K</div></div>';
    document.body.appendChild(p);
    p.addEventListener('click', ev => { if (ev.target === p) closePal(); });
    $('#cmd-input').addEventListener('input', renderPal);
    $('#cmd-input').addEventListener('keydown', ev => {
      if (ev.key === 'Escape') { closePal(); }
      else if (ev.key === 'ArrowDown') { PAL.sel = Math.min(PAL.sel + 1, PAL.hits.length - 1); renderPal(true); ev.preventDefault(); }
      else if (ev.key === 'ArrowUp') { PAL.sel = Math.max(PAL.sel - 1, 0); renderPal(true); ev.preventDefault(); }
      else if (ev.key === 'Enter') { const h = PAL.hits[PAL.sel]; if (h) { closePal(); runItem(h); } }
    });
    return p;
  }
  const fold = s => String(s || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
  async function openPal() {
    const p = palEl(); p.hidden = false;
    const d = await j('api/ui/index?lang=' + encodeURIComponent(L.lang));
    PAL.items = d.items; PAL.sel = 0;
    const extra = [
      { id: 'translations-tool', label_en: 'Translations tool', label_localized: t('Translations tool'), kind: 'screen', action: () => openTranslations() },
      { id: 'language-packs', label_en: 'Language packs', label_localized: t('Language packs'), kind: 'screen', action: () => openPacks() },
      { id: 'language-settings', label_en: 'Language settings', label_localized: t('Language settings'), kind: 'screen', action: () => { const s = $('#settings-btn'); if (s) s.click(); } },
    ];
    PAL.items = extra.concat(PAL.items);
    $('#cmd-input').value = ''; $('#cmd-input').placeholder = t('Go to screen or control… (Ctrl+K)');
    renderPal(); $('#cmd-input').focus();
  }
  function closePal() { const p = $('#cmd-palette'); if (p) p.hidden = true; }
  function renderPal(keep) {
    if (!keep) PAL.sel = 0;
    const q = fold($('#cmd-input').value.trim());
    const items = PAL.items || [];
    PAL.hits = items.filter(it => !q || fold(it.label_localized).includes(q) || fold(it.label_en).includes(q) || fold(it.id).includes(q) || (it.aliases || []).some(a => fold(a).includes(q))).slice(0, 40);
    $('#cmd-list').innerHTML = PAL.hits.map((it, i) => '<li role="option" data-i="' + i + '" class="' + (i === PAL.sel ? 'on' : '') + '"><span class="cmd-kind">' + E(t(it.kind === 'screen' ? 'screen' : 'control')) + '</span> <b>' + E(it.label_localized) + '</b>' + (it.label_localized !== it.label_en ? ' <span class="dim" dir="ltr">' + E(it.label_en) + '</span>' : '') + '</li>').join('') || '<li class="dim">' + E(t('No matches.')) + '</li>';
    $('#cmd-list').querySelectorAll('li[data-i]').forEach(li => li.onclick = () => { const h = PAL.hits[+li.dataset.i]; closePal(); runItem(h); });
  }
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  async function runItem(it) {
    if (it.action) return it.action();
    const byId = {}; (PAL.items || []).forEach(x => byId[x.id] = x);
    const sels = {}; (PAL.items || []).forEach(x => sels[x.id] = x.selector);
    for (const st of it.open_steps || []) {
      if (st.click && sels[st.click]) { const e = document.querySelector(sels[st.click]); if (e) e.click(); await sleep(500); }
      else if (st.select_verse) { const r = document.querySelector('#reader-body tr.sel[data-o]') || document.querySelector('#reader-body tr[data-o]'); if (r) r.click(); await sleep(400); }
    }
    const el = document.querySelector(it.selector);
    if (el) { el.classList.add('cmd-flash'); setTimeout(() => el.classList.remove('cmd-flash'), 1600); if (el.focus && it.kind !== 'screen') try { el.focus({ preventScroll: true }); } catch (e) {} }
  }
  document.addEventListener('keydown', ev => {
    if ((ev.ctrlKey || ev.metaKey) && (ev.key === 'k' || ev.key === 'K')) { ev.preventDefault(); const p = $('#cmd-palette'); if (p && !p.hidden) closePal(); else openPal(); }
  });

  function addPaletteButton() {
    const tb = $('#titlebar'); if (!tb || $('#cmd-btn')) return;
    const b = document.createElement('button'); b.type = 'button'; b.id = 'cmd-btn'; b.title = 'Command palette (Ctrl+K)'; b.textContent = 'Go to…';
    const s = $('#settings-btn'); tb.insertBefore(b, s || null);
    b.onclick = () => openPal();
  }

  window.BELang = { openTranslations, openPacks, openPal, settingsSection };
  function boot() {
    addPaletteButton();
    mo.observe(document.body, { childList: true, subtree: true });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot); else boot();
})();
