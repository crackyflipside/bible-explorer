/* BE-47: UI localization runtime.
   Catalog keys are the English source strings themselves, so t('Settings') returns the translation or, if missing, the English text.
   The runtime translates rendered text nodes and title/placeholder/aria-label/alt attributes by exact match (after whitespace
   normalisation), plus a few patterns for strings with numbers. Bible text, commentary, notes, articles, original-language words and
   AI answers are never touched (SKIP list). Book names are localized for UI labels only. */
(function () {
  'use strict';
  const RTL = new Set(['ar', 'he', 'fa', 'ur', 'ps', 'yi', 'dv', 'ckb', 'sd', 'ug']);
  const L = { lang: 'en', dir: 'ltr', strings: {}, books: {}, labels: {}, en2osis: {}, osis2en: {}, drafts: {}, output: 'same', ready: false, listeners: [] };
  window.BEI18N = L;

  const SKIP_SEL = [
    '#reader-body td.esv', '#reader-body td:not(.vn):not(.dn)', '#reader-body tr.ptitle', '#reader-body .dn',
    '#notes-body .nt', '#notes-body .note', '.br-comm-text', '#art-body .note.art div', '.art-text', '#drawer-body .art-text',
    '#words-body', '.heb', '.grk', '.lat', '.altlat', '.alteng',
    '#ask-out .ans', '#ask-out .turn.user', '#help-out .ans','.sm-text', '.wikibody', '.refbody',
    '.lexd', '.lex', '.qt', '.vt', '.md-verse', '.vtext', '.i18n-editor', '.ait-text', '.ct-text',
    'script', 'style', 'textarea.no-i18n', 'code.no-i18n', '[data-no-i18n]', '[translate="no"]'
  ].join(',');

  const norm = s => String(s).replace(/\s+/g, ' ').trim();

  function t(key, vars) {
    let s = (L.lang !== 'en' && Object.prototype.hasOwnProperty.call(L.strings, key)) ? L.strings[key] : key;
    if (s == null || s === '') s = key;
    if (vars) for (const k in vars) s = s.split('{' + k + '}').join(String(vars[k]));
    return s;
  }
  L.t = t;

  // patterns: English regex -> key with {n} placeholders, rebuilt from captures
  const PATTERNS = [
    [/^(\d+) verses$/, '{n} verses'],
    [/^(\d+) verses · (.*)$/, null],
    [/^Commentary \((\d+)\)$/, 'Commentary ({n})'],
    [/^Cross references \((\d+)\)$/, 'Cross references ({n})'],
    [/^Maps & media \((\d+)\)$/, 'Maps & media ({n})'],
    [/^People · places · events \((\d+)\)$/, 'People · places · events ({n})'],
    [/^Articles \((\d+)\)$/, 'Articles ({n})'],
    [/^Study notes \((\d+)\)$/, 'Study notes ({n})'],
    [/^Help sections used \((\d+)\)$/, 'Help sections used ({n})'],
    [/^Chapter (\d+)$/, 'Chapter {n}'],
    [/^(\d+) chapters$/, '{n} chapters'],
  ];

  function bookName(osis) { return L.books[osis] || L.osis2en[osis] || osis; }
  L.bookName = bookName;

  function translateRef(s) {
    // UI reference labels such as "John 3", "John 3:16", "1 Cor 13:4": localize the leading book name only.
    if (L.lang === 'en' || !L.bookList) return s;
    for (const b of L.bookList) {
      if (s === b.name || (s.startsWith(b.name + ' ') && /^[\d:–\-, ]+$/.test(s.slice(b.name.length + 1)))) return bookName(b.osis) + s.slice(b.name.length);
    }
    return s;
  }
  L.translateRef = translateRef;

  function translateCore(core) {
    if (L.lang === 'en') return core;
    if (Object.prototype.hasOwnProperty.call(L.strings, core) && L.strings[core]) return L.strings[core];
    if (L.en2osis[core]) return bookName(L.en2osis[core]);
    const r = translateRef(core); if (r !== core) return r;
    let m;
    if ((m = /^(\d+) verses · (.*)$/.exec(core))) {
      const head = t('{n} verses').replace('{n}', m[1]);
      const tail = m[2].split(' · ').map(x => translateCore(x)).join(' · ');
      return (head === '{n} verses' ? m[1] + ' verses' : head) + ' · ' + tail;
    }
    if ((m = /^Removed by the citation check \((\d+)\)$/.exec(core))) return t('Removed by the citation check (') + m[1] + ')';
    if ((m = /^Not cited, check these \((\d+)\)$/.exec(core))) return t('Not cited, check these (') + m[1] + ')';
    if (core === 'Cited: none') return t('Cited:') + ' ' + t('none');
    if ((m = /^Cited: (.*)$/.exec(core))) return t('Cited:') + ' ' + m[1];
    if ((m = /^model (.*)$/.exec(core))) return t('model') + ' ' + m[1];
    if ((m = /^Commentary \((\d+)\)$/.exec(core))) return t('Commentary') + ' (' + m[1] + ')';
    if ((m = /^Cross references \((\d+)\)$/.exec(core))) return t('Cross references') + ' (' + m[1] + ')';
    if ((m = /^Study notes \((\d+)\)$/.exec(core))) return t('Study notes') + ' (' + m[1] + ')';
    if ((m = /^Chapter (\d+)$/.exec(core))) return t('Chapter') + ' ' + m[1];
    for (const base of ['Maps & media', 'People · places · events', 'Articles', 'Help sections used']) {
      m = new RegExp('^' + base.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + ' \\((\\d+)\\)$').exec(core);
      if (m) return t(base) + ' (' + m[1] + ')';
    }
    if ((m = /^Local AI: (.*)$/.exec(core))) return t('Local AI:') + ' ' + translateCore(m[1]);
    if ((m = /^Checks: (.*)$/.exec(core))) return t('Checks:') + ' ' + translateCore(m[1]);
    if ((m = /^Source: (.*)$/.exec(core))) return t('Source:') + ' ' + m[1];
    if ((m = /^Context: (.*?)( \((?:ESV|KJV|ASV|WEB)\))$/.exec(core))) return t('Context:') + ' ' + translateRef(m[1]) + m[2];
    if ((m = /^All \((\d+)\)$/.exec(core))) return t('All') + ' (' + m[1] + ')';
    if ((m = /^OpenBible \((\d+)\)$/.exec(core))) return 'OpenBible (' + m[1] + ')';
    if ((m = /^\+(\d+) more$/.exec(core))) return '+' + m[1] + ' ' + t('more');
    if ((m = /^(\d+) votes$/.exec(core))) return m[1] + ' ' + t('votes');
    if ((m = /^(\d+) of (\d+) shown, by votes \((.*)\)$/.exec(core))) return m[1] + ' ' + t('of') + ' ' + m[2] + ' ' + t('shown, by votes') + ' (' + translateCore(m[3]) + ')';
    if ((m = /^(\d+) verses \((.*)\)$/.exec(core))) return m[1] + ' ' + t('verses') + ' (' + translateCore(m[2]) + ')';
    if ((m = /^(.*?) \(ESV text\)$/.exec(core))) return translateCore(m[1]) + ' ' + t('(ESV text)');
    if ((m = /^Media \((\d+)\)$/.exec(core))) return t('Media') + ' (' + m[1] + ')';
    if ((m = /^(\d+)\/(\d+) verses$/.exec(core))) return m[1] + '/' + m[2] + ' ' + t('verses');
    if ((m = /^(.*) \((ESV text)\)$/.exec(core))) return translateCore(m[1]) + ' (' + t('ESV text') + ')';
    if ((m = /^AI backend: (.*)$/.exec(core))) return t('AI backend:') + ' ' + translateCore(m[1]);
    if ((m = /^AI: (.*)$/.exec(core))) return t('AI:') + ' ' + translateCore(m[1]);
    if ((m = /^ESV: (.*)$/.exec(core))) return 'ESV: ' + translateCore(m[1]);
    if ((m = /^Context: (.*)$/.exec(core))) return t('Context:') + ' ' + translateRef(m[1]);
    if ((m = /^› (.*)$/.exec(core))) return '› ' + translateRef(m[1]);
    if ((m = /^(.*?)( ▾)$/.exec(core))) { const x = translateCore(m[1]); if (x !== m[1]) return x + m[2]; }
    if ((m = /^([✠🗺✕◐⚖⇄]\s*)(.*)$/.exec(core))) { const x = translateCore(m[2]); if (x !== m[2]) return m[1] + x; }
    if ((m = /^(.*?)(\s*[✕?])$/.exec(core))) { const x = translateCore(m[1]); if (x !== m[1]) return x + m[2]; }
    if (Object.prototype.hasOwnProperty.call(L.labels, core) && L.labels[core]) return L.labels[core];
    return core;
  }
  L.translateCore = translateCore;

  function translateText(s) {
    const core = norm(s);
    if (!core) return s;
    const tr = translateCore(core);
    if (tr === core) return s;
    const lead = s.match(/^\s*/)[0], tail = s.match(/\s*$/)[0];
    return lead + tr + tail;
  }
  L.translateText = translateText;

  const textOrig = new WeakMap();   // node -> {src, shown}
  const attrOrig = new WeakMap();   // el -> {attr: {src, shown}}
  const ATTRS = ['title', 'placeholder', 'aria-label', 'alt'];

  function skipped(el) { return !el || !!el.closest(SKIP_SEL); }

  function doText(n) {
    const p = n.parentElement; if (!p || skipped(p)) return;
    const cur = n.nodeValue;
    let rec = textOrig.get(n);
    if (!rec || (cur !== rec.shown && cur !== rec.src)) rec = { src: cur, shown: cur };
    const out = L.lang === 'en' ? rec.src : translateText(rec.src);
    rec.shown = out; textOrig.set(n, rec);
    if (cur !== out) n.nodeValue = out;
  }
  function doAttrs(el) {
    if (skipped(el)) return;
    let rec = attrOrig.get(el);
    for (const a of ATTRS) {
      if (!el.hasAttribute(a)) continue;
      const cur = el.getAttribute(a);
      if (!rec) { rec = {}; attrOrig.set(el, rec); }
      let r = rec[a];
      if (!r || (cur !== r.shown && cur !== r.src)) r = rec[a] = { src: cur, shown: cur };
      const out = L.lang === 'en' ? r.src : translateText(r.src);
      r.shown = out;
      if (cur !== out) el.setAttribute(a, out);
    }
  }
  let applying = false;
  function walk(root) {
    if (!root) return;
    if (root.nodeType === 3) { doText(root); return; }
    if (root.nodeType !== 1 && root.nodeType !== 9 && root.nodeType !== 11) return;
    if (root.nodeType === 1) doAttrs(root);
    const tw = document.createTreeWalker(root, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
    let n; while ((n = tw.nextNode())) { if (n.nodeType === 3) doText(n); else doAttrs(n); }
  }
  L.walk = walk;

  const ANSWER_HEADINGS = ['Context','Flow of the passage','Key words or difficulties','Connections','Interpretations','Suggested verses to check','The word','How it is used','Range of meaning','In the passage asked about','Summary','What the Bible says','Interpretation','Accounts','Shared details','Details unique to each account','Apparent differences'];
  function localizeAnswerHeadings() {
    if (L.lang === 'en') return;
    for (const ans of document.querySelectorAll('#ask-out .ans, #help-out .ans')) {
      for (const el of ans.querySelectorAll('h1,h2,h3,h4,h5,strong,b,p')) {
        const core = norm(el.textContent);
        if (!ANSWER_HEADINGS.includes(core)) continue;
        if (el.children.length && norm(el.textContent) !== norm([...el.childNodes].filter(n => n.nodeType === 3).map(n => n.nodeValue).join('')) && el.children.length > 1) continue;
        const tr = translateCore(core);
        if (tr === core) continue;
        const texts = [...el.childNodes].filter(n => n.nodeType === 3 && norm(n.nodeValue));
        if (texts.length === 1) texts[0].nodeValue = texts[0].nodeValue.replace(core, tr);
        else if (!el.children.length) el.textContent = tr;
      }
    }
  }
  function applyAll() {
    applying = true;
    try {
      document.documentElement.lang = L.lang;
      document.documentElement.dir = L.dir;
      document.documentElement.dataset.uiLang = L.lang;
      walk(document.body);
      localizeAnswerHeadings();
      localizeCanvas();
      if (window.BEAIT && BEAIT.onLanguage) BEAIT.onLanguage(L.lang);
    } finally { applying = false; }
    for (const f of L.listeners) { try { f(L.lang); } catch (e) { console.error(e); } }
  }
  L.applyAll = applyAll;
  L.onChange = f => L.listeners.push(f);

  const obs = new MutationObserver(muts => {
    if (applying) return;
    applying = true;
    try {
      for (const m of muts) {
        if (m.type === 'childList') m.addedNodes.forEach(n => walk(n));
        else if (m.type === 'characterData') doText(m.target);
        else if (m.type === 'attributes') doAttrs(m.target);
      }
      localizeAnswerHeadings();
    } finally { applying = false; }
  });

  // canvas labels (timeline, graphs, heatmap): translate at draw time and redraw on language change
  function localizeCanvas() {
    if (L._canvasHooked || !window.CanvasRenderingContext2D) return;
    L._canvasHooked = true;
    for (const fn of ['fillText', 'strokeText']) {
      const orig = CanvasRenderingContext2D.prototype[fn];
      CanvasRenderingContext2D.prototype[fn] = function (text) {
        if (L.lang !== 'en' && typeof text === 'string') arguments[0] = translateText(text);
        return orig.apply(this, arguments);
      };
    }
  }
  L.onChange(() => { document.querySelectorAll('canvas').forEach(c => { try { c.dispatchEvent(new Event('be-redraw')); } catch (e) {} }); window.dispatchEvent(new Event('resize')); });

  async function j(url, opt) { const r = await fetch(url, Object.assign({ credentials: 'same-origin' }, opt || {})); const d = await r.json(); if (!r.ok) throw new Error(d.error || r.status); return d; }
  L.api = j;

  async function loadCatalog(lang) {
    const c = await j('api/i18n/catalog?lang=' + encodeURIComponent(lang));
    L.strings = c.strings || {}; L.books = c.books || {}; L.dir = c.dir || 'ltr'; L.drafts = c.drafts || {};
    L.labelMap = c.labels || {};
    // data labels: map English label -> localized label
    L.labels = {};
    if (c.label_english) for (const id in c.label_english) { const v = L.labelMap[id]; if (v) L.labels[c.label_english[id]] = v; }
  }

  async function setLanguage(lang, persist) {
    if (persist !== false) await j('api/i18n/settings', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ui_language: lang }) });
    L.lang = lang;
    await loadCatalog(lang);
    applyAll();
    try { localStorage.setItem('be_ui_lang', lang); } catch (e) {}
    document.dispatchEvent(new CustomEvent('be-language', { detail: { lang } }));
  }
  L.setLanguage = setLanguage;

  async function init() {
    try {
      const [st, books] = await Promise.all([j('api/i18n/settings'), j('api/books')]);
      L.settings = st; L.output = st.output_language;
      L.bookList = books.books.slice().sort((a, b) => b.name.length - a.name.length);
      for (const b of books.books) { L.en2osis[b.name] = b.osis; L.osis2en[b.osis] = b.name; }
      L.lang = st.ui_language || 'en';
      await loadCatalog(L.lang);
    } catch (e) { console.warn('i18n init', e); }
    L.ready = true;
    applyAll();
    obs.observe(document.body, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATTRS });
    document.dispatchEvent(new CustomEvent('be-i18n-ready'));
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
