/* BE-32: hear the verse in the alternate language currently selected in the Alternate language pane.
   Order: a matching Windows/browser voice (speechSynthesis, male voice preferred) -> optional bundled local voice (server /api/tts, Piper/eSpeak NG)
   -> a clear message. Never silent without explanation. Reads only alternate-language text, never ESV. */
(function () {
  const $ = s => document.querySelector(s);
  const $$ = s => [...document.querySelectorAll(s)];
  const S_ = () => (typeof S !== 'undefined' ? S : window.S);
  const LS = { get(k, d) { try { const v = localStorage.getItem(k); return v == null ? d : JSON.parse(v); } catch { return d; } }, set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} } };
  const T = { playing: false, token: 0, audio: null, speed: LS.get('be.tts.speed', 0.85), speeds: LS.get('be.tts.speeds', null), status: null, verses: [], idx: -1, engine: null };

  const LANGS = {
    he: { name: 'Hebrew', tags: ['he', 'iw'], pron: 'Hebrew is read with modern Israeli pronunciation by the available voices; the ancient pronunciation is reconstructed differently by scholars.' },
    grc: { name: 'Greek', tags: ['el'], pron: 'Greek is read with modern Greek pronunciation by the available voices (and by the bundled Greek voice); the Koine pronunciation of New Testament times was different. The bundled Ancient Greek fallback uses the reconstructed pronunciation of eSpeak NG.' },
    la: { name: 'Latin', tags: ['la'], pron: 'With the LatinLingo add-on, Latin is read with restored classical pronunciation; the eSpeak NG fallback uses its own classical/Italian-style pronunciation.' },
  };
  // Male Windows/browser voices by name (Windows: David, Mark, George, James, Richard, Ravi, Stefanos, Asaf, Cosimo ...).
  const MALE = /\b(david|mark|george|james|richard|ravi|stefanos|asaf|cosimo|pablo|stefan|george|daniel|alex|fred|thomas|guy|ryan|christopher|eric|roger|steffan|male|man)\b/i;
  const FEMALE = /\b(zira|hazel|susan|hila|linda|heera|catherine|helen|sabina|female|woman|eva|aria|jenny|michelle)\b/i;

  function testament(osis) { const S0 = S_(); const bk = (S0.books || []).find(b => b.osis === String(osis).split('.')[0]); return bk && bk.testament === 'NT' ? 'NT' : 'OT'; }
  function currentLang(osis) {
    const S0 = S_(), t = testament(osis);
    if (S0.alt === 'lat') return { lang: 'la', key: 'lat-vul', label: 'Latin (Vulgate)' };
    if (S0.alt === 'alt') return t === 'NT' ? { lang: 'he', key: 'heb-del', label: 'Hebrew (Delitzsch)' } : { lang: 'grc', key: 'grc-lxx', label: 'Greek (LXX)' };
    return t === 'NT' ? { lang: 'grc', key: 'orig', label: 'Greek (TAGNT)' } : { lang: 'he', key: 'orig', label: 'Hebrew (Masoretic)' };
  }
  async function verseText(osis, L) {
    try {
      if (L.key === 'orig') { const w = await (await fetch('api/words?osis=' + encodeURIComponent(osis))).json(); return (w.words || []).map(x => x.surface).join(' '); }
      const a = await (await fetch('api/alt?osis=' + encodeURIComponent(osis) + '&lang=' + L.key)).json();
      return (a.verses || []).map(v => v.text).join(' ');
    } catch (e) { return ''; }
  }
  function chapterVerses() { return $$('#reader-body tr[data-o]').map(tr => tr.dataset.o); }
  function selectedRange() {
    // verse range selected in the reader (text selection across rows), else the current verse
    const S0 = S_(); const cur = S0.wordsOsis || S0.sel;
    const sel = window.getSelection && window.getSelection();
    if (sel && sel.rangeCount && !sel.isCollapsed) {
      const r = sel.getRangeAt(0); const rows = $$('#reader-body tr[data-o]');
      const hit = rows.filter(tr => r.intersectsNode(tr)).map(tr => tr.dataset.o);
      if (hit.length > 1) return hit.slice(0, 40);
    }
    return cur ? [cur] : [];
  }

  function browserVoices() { try { return window.speechSynthesis ? speechSynthesis.getVoices() || [] : []; } catch { return []; } }
  function pickVoice(lang) {
    const tags = LANGS[lang].tags;
    const vs = browserVoices().filter(v => tags.some(t => String(v.lang || '').toLowerCase().replace('_', '-').split('-')[0] === t));
    if (!vs.length) return null;
    const male = vs.filter(v => MALE.test(v.name) && !FEMALE.test(v.name));
    const notFemale = vs.filter(v => !FEMALE.test(v.name));
    const v = male[0] || notFemale[0] || vs[0];
    return { voice: v, male: male.length > 0, femaleOnly: !male.length && !notFemale.length };
  }
  async function bundled() { if (!T.status) { try { T.status = await (await fetch('api/tts/status')).json(); } catch { T.status = { engines: {} }; } } return T.status; }

  // Slower speeds (0.4x, 0.5x) added so Hebrew can be read more slowly; available for every language.
  const SPEEDS = [0.4, 0.5, 0.6, 0.7, 0.85, 1, 1.15, 1.3];
  const SPEED_LABEL = { 0.4: 'very slow (0.4×)', 0.5: 'slower (0.5×)', 0.85: 'steady (0.85×)' };
  function curLangKey() { const o = S_().wordsOsis; try { return o ? currentLang(o).lang : null; } catch { return null; } }
  function speedFor(lang) {
    const m = T.speeds && typeof T.speeds === 'object' ? T.speeds : null;
    const v = m && lang && m[lang] != null ? +m[lang] : +T.speed;
    return SPEEDS.includes(v) ? v : 0.85;
  }
  function syncSpeed() {
    const sel = $('#tts-speed'); if (!sel) return;
    const lang = curLangKey(); const v = speedFor(lang);
    if (+sel.value !== v) sel.value = String(v);
    sel.dataset.lang = lang || '';
    const lab = sel.closest('label'); if (lab) lab.title = 'Reading speed for ' + (lang && LANGS[lang] ? LANGS[lang].name : 'this language') + ' (remembered separately for each language)';
  }

  function ui() {
    const sw = $('#alt-sw'); if (!sw || $('#tts-bar')) return;
    const bar = document.createElement('span'); bar.id = 'tts-bar'; bar.className = 'tts-bar';
    bar.innerHTML = '<button type="button" id="tts-play" aria-label="Hear this verse in the alternate language">🔊 Hear</button>' +
      '<label class="tts-speed" title="Reading speed (remembered)">Speed <select id="tts-speed">' + SPEEDS.map(s => '<option value="' + s + '"' + (Math.abs(s - speedFor(curLangKey())) < 0.01 ? ' selected' : '') + '>' + (SPEED_LABEL[s] || s + '×') + '</option>').join('') + '</select></label>' +
      '<span id="tts-msg" class="dim small" role="status"></span>';
    sw.after(bar);
    $('#tts-play').onclick = () => { if (T.playing) stop('stopped'); else play(); };
    $('#tts-speed').onchange = e => {
      const v = +e.target.value; const lang = curLangKey();
      if (lang) { if (!T.speeds || typeof T.speeds !== 'object') T.speeds = {}; T.speeds[lang] = v; LS.set('be.tts.speeds', T.speeds); }
      else { T.speed = v; LS.set('be.tts.speed', v); }
      if (T.audio) T.audio.playbackRate = 1;
    };
    syncSpeed();
    updateTip();
  }
  function updateTip() {
    const b = $('#tts-play'); const S0 = S_(); if (!b || !S0.wordsOsis) return;
    const L = currentLang(S0.wordsOsis);
    b.title = 'Read the current verse (or the verses selected in the reader) aloud in ' + L.label + '. ' + LANGS[L.lang].pron;
  }
  // BE-50: i18n helper (English source text is the key; falls back to the English text)
  function t(key, vars) { try { return window.BEI18N && BEI18N.t ? BEI18N.t(key, vars) : fillT(key, vars); } catch { return fillT(key, vars); } }
  function fillT(key, vars) { let s = key; if (vars) for (const k in vars) s = s.split('{' + k + '}').join(String(vars[k])); return s; }
  function mb(n) { return n ? Math.round(n / 1048576) + ' MB' : ''; }
  async function showPackOffer(lang) {
    const bar = $('#tts-bar'); if (!bar) return;
    let box = $('#tts-pack');
    if (!box) { box = document.createElement('div'); box.id = 'tts-pack'; box.className = 'tts-pack'; box.setAttribute('role', 'region'); bar.after(box); }
    let st = {};
    try { st = await (await fetch('api/tts/pack')).json(); } catch {}
    const p = st.pack || {};
    const name = t(LANGS[lang] ? LANGS[lang].name : 'this language');
    let h = '<p>' + t('The Hear button first uses a {lang} voice installed in your browser or in Windows.', { lang: name }) +
      ' ' + t('To add one in Windows, open Settings > Time & language > Speech (or Accessibility > Narrator voices) and add a {lang} voice; in other browsers, install a {lang} system voice.', { lang: name }) +
      ' ' + (st.installed ? t('The installed voice pack has no {lang} voice that works with this Python version.', { lang: name }) : t('The optional voice pack is not installed.')) + '</p>';
    if (p.contents) h += '<p class="dim small">' + t('Voice pack: {contents}', { contents: p.contents }) + (p.size ? ' (' + mb(p.size) + ')' : '') + '</p>';
    h += '<p class="tts-pack-actions">';
    if (st.download_available) h += '<button type="button" id="tts-pack-dl">' + t('Download voice pack') + '</button> ';
    h += '<label class="tts-pack-file">' + t('Install a voice pack zip') + ' <input type="file" id="tts-pack-file" accept=".zip,application/zip"></label> ';
    h += '<button type="button" id="tts-pack-close">' + t('Close') + '</button></p>';
    if (!st.download_available) h += '<p class="dim small">' + t('The voice pack download is not published yet. If you have the voice pack zip, install it with the file chooser; its checksum is verified first.') + '</p>';
    h += '<p id="tts-pack-msg" class="dim small" role="status"></p>';
    box.innerHTML = h; box.hidden = false;
    const pm = m => { const e = $('#tts-pack-msg'); if (e) e.textContent = m; };
    const done = r => { T.status = null; pm(t('Voice pack installed.') + ' ' + t('Press Hear again.')); };
    const dl = $('#tts-pack-dl');
    if (dl) dl.onclick = async () => {
      dl.disabled = true; pm(t('Downloading and checking the voice pack…'));
      try { const r = await fetch('api/tts/pack/install', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id: p.id }) }); const j = await r.json(); if (!r.ok) throw new Error(j.error || ('HTTP ' + r.status)); done(j); }
      catch (e) { pm(e.message); dl.disabled = false; }
    };
    $('#tts-pack-file').onchange = async ev => {
      const f = ev.target.files && ev.target.files[0]; if (!f) return;
      pm(t('Checking and installing the voice pack…'));
      try { const r = await fetch('api/tts/pack/install-file', { method: 'POST', headers: { 'Content-Type': 'application/zip' }, body: f }); const j = await r.json(); if (!r.ok) throw new Error(j.error || ('HTTP ' + r.status)); done(j); }
      catch (e) { pm(e.message); }
    };
    $('#tts-pack-close').onclick = () => { box.hidden = true; };
  }

  function msg(text, warn) { const m = $('#tts-msg'); if (m) { m.textContent = text || ''; m.classList.toggle('tts-warn', !!warn); } }
  function setBtn() { const b = $('#tts-play'); if (b) { b.textContent = T.playing ? '⏹ Stop' : '🔊 Hear'; b.classList.toggle('on', T.playing); b.setAttribute('aria-pressed', T.playing ? 'true' : 'false'); } }
  function highlight(osis) {
    $$('.tts-reading').forEach(e => e.classList.remove('tts-reading'));
    if (!osis) return;
    const tr = document.querySelector('#reader-body tr[data-o="' + osis + '"]'); if (tr) tr.classList.add('tts-reading');
    const wb = $('#words-body'); if (wb && S_().wordsOsis === osis) wb.classList.add('tts-reading');
  }

  function stop(why) {
    T.token++; T.playing = false;
    try { window.speechSynthesis && speechSynthesis.cancel(); } catch {}
    if (T.audio) { try { T.audio.pause(); } catch {} T.audio = null; }
    highlight(null); setBtn();
    if (why === 'stopped') msg('');
  }

  async function play(list) {
    ui();
    const verses = list && list.length ? list : selectedRange();
    if (!verses.length) { msg('Select a verse first.', true); return; }
    stop(); const my = ++T.token; T.playing = true; T.verses = verses; setBtn();
    for (let i = 0; i < verses.length; i++) {
      if (my !== T.token) return;
      const osis = verses[i]; T.idx = i;
      const L = currentLang(osis);
      const text = await verseText(osis, L);
      if (my !== T.token) return;
      highlight(osis);
      if (!text.trim()) { msg('No ' + L.label + ' text for this verse.', true); continue; }
      const ok = await speakOne(text, L, my);
      if (my !== T.token) return;
      if (!ok) { T.playing = false; setBtn(); highlight(null); return; }
    }
    if (my === T.token) { T.playing = false; setBtn(); highlight(null); if (!$('#tts-msg').classList.contains('tts-warn')) msg(''); }
  }

  async function speakOne(text, L, my) {
    const pv = pickVoice(L.lang);
    if (pv) {
      T.engine = 'browser:' + pv.voice.name;
      msg(L.label + ' · ' + pv.voice.name + (pv.male ? '' : pv.femaleOnly ? ' (no male voice installed for ' + LANGS[L.lang].name + ')' : ' (male voice not identified)'));
      const done = await new Promise(res => {
        const u = new SpeechSynthesisUtterance(text); u.voice = pv.voice; u.lang = pv.voice.lang; u.rate = speedFor(L.lang); u.pitch = 0.9;
        u.onend = () => res(true); u.onerror = e => res(e && e.error === 'interrupted' ? 'int' : false);
        try { speechSynthesis.speak(u); } catch { res(false); }
      });
      if (done === true) return true;
      if (done === 'int' || my !== T.token) return false;
    }
    const st = await bundled();
    if (my !== T.token) return false;
    if (st.engines && st.engines[L.lang]) {
      try {
        const url = 'api/tts/speak?lang=' + L.lang + '&speed=' + speedFor(L.lang) + '&text=' + encodeURIComponent(text);
        const r = await fetch(url);
        if (r.ok) {
          const eng = r.headers.get('X-TTS-Engine') || st.engines[L.lang];
          const blob = await r.blob(); if (my !== T.token) return false;
          T.engine = 'bundled:' + eng;
          const note = eng.indexOf('rapunzelina') >= 0 ? ' (female voice: no male Greek voice is bundled)' : eng.indexOf('espeak') >= 0 ? ' (synthetic male voice)' : eng.indexOf('latinlingo') >= 0 ? ' (restored classical pronunciation)' : ' (male voice)';
          msg(L.label + ' · bundled ' + (eng.startsWith('piper') ? 'Piper' : eng.indexOf('latinlingo') >= 0 ? 'LatinLingo' : 'eSpeak NG') + note + (pv ? '' : '; no Windows voice for ' + LANGS[L.lang].name));
          const a = new Audio(url); T.audio = a;   // same-origin URL: the page CSP allows media from 'self' only, not blob:
          const ok = await new Promise(res => { a.onended = () => res(true); a.onerror = () => res(false); a.play().catch(e => { T.playErr = String(e && e.name || e); res('playfail'); }); });
          T.audio = null;
          if (ok === 'playfail') { msg('The browser blocked audio playback (' + T.playErr + '). Click Hear again.', true); return false; }
          return ok;
        }
      } catch {}
    }
    T.engine = 'none';
    msg(t('No voice for {lang} is available.', { lang: t(LANGS[L.lang].name) }), true);
    showPackOffer(L.lang);   // BE-50: explain the fallbacks and offer the optional voice pack
    return false;
  }

  // stop when the user navigates (chapter load, verse selection) or switches the alternate language
  document.addEventListener('click', e => {
    const t = e.target; if (!t || !t.closest) return;
    if (t.closest('#tts-bar') || t.closest('#tts-sel')) return;
    if (!T.playing) return;
    if (t.closest('#alt-sw button[data-alt]') || t.closest('#reader-body tr[data-o]') || t.closest('#books') || t.closest('.hist button') || t.closest('a.cite') || t.closest('[data-r]') || t.closest('[data-go]')) setTimeout(() => stop('nav'), 0);
  }, true);
  document.addEventListener('submit', e => { if (T.playing && e.target && e.target.id === 'ref-form') stop('nav'); }, true);
  window.addEventListener('hashchange', () => { if (T.playing) stop('nav'); });
  window.addEventListener('beforeunload', () => stop());

  // ---- single words: a small speaker icon next to each word number (Strong's number) in the alternate-language pane.
  // Clicking the icon speaks that word; clicking the number itself keeps its current action (Strong's concordance).
  async function speakText(text) {
    const osis = S_().wordsOsis; if (!osis || !String(text || '').trim()) return;
    const L = currentLang(osis);
    stop(); const my = ++T.token; T.playing = true; T.verses = []; setBtn();
    T.engine = null;
    const ok = await speakOne(String(text).trim(), L, my);
    if (my !== T.token) return;
    T.playing = false; setBtn();
    if (ok && !($('#tts-msg') || {}).classList?.contains('tts-warn')) msg('Word: ' + String(text).trim() + ' · ' + ($('#tts-msg').textContent || L.label));
  }
  function wordOf(el) {
    // the word that belongs to this number: same row, the original-script span
    const tr = el.closest('tr'); if (!tr) return '';
    const w = tr.querySelector('td .heb, td .grk'); return w ? w.textContent.trim() : '';
  }
  function icon(word, label) {
    const b = document.createElement('button'); b.type = 'button'; b.className = 'tts-word';   // speaker glyph comes from CSS ::before, so copied or compared pane text stays unchanged
    b.title = 'Hear this word' + (label ? ' (' + label + ')' : ''); b.setAttribute('aria-label', 'Hear this word: ' + word);
    b.dataset.word = word; return b;
  }
  function addWordIcons() {
    const wb = $('#words-body'); if (!wb) return;
    const osis = S_().wordsOsis; const L = osis ? currentLang(osis) : null;
    // Hebrew / Greek word tables: number = Strong's number in the second cell
    wb.querySelectorAll('table.wd tr').forEach(tr => {
      if (tr.classList.contains('altd') || tr.querySelector('.tts-word')) return;
      const tds = tr.querySelectorAll('td'); if (tds.length < 2) return;
      const w = tr.querySelector('td .heb, td .grk'); if (!w) return;
      const num = tds[1].querySelector('.mono');
      const b = icon(w.textContent.trim(), L ? L.label : '');
      if (num) num.after(b); else tds[1].appendChild(b);
    });
    // Latin (Vulgate) has no word numbers: a subtle icon after each Latin word
    wb.querySelectorAll('.altlat .lat').forEach(div => {
      if (div.dataset.ttsWords) return; div.dataset.ttsWords = '1';
      [...div.childNodes].forEach(n => {
        if (n.nodeType === 1) {   // a marked word (divine-name span)
          const word = (n.textContent || '').replace(/^[^A-Za-z\u00c0-\u024f]+|[^A-Za-z\u00c0-\u024f]+$/g, '');
          if (word) n.after(icon(word, 'Latin'));
          return;
        }
        if (n.nodeType !== 3) return;
        // plain text: adjacent words were merged into one text node, so split it into words
        const frag = document.createDocumentFragment();
        for (const tok of n.textContent.split(/(\s+)/)) {
          if (!tok) continue;
          frag.appendChild(document.createTextNode(tok));
          const word = /^\s+$/.test(tok) ? '' : tok.replace(/^[^A-Za-z\u00c0-\u024f]+|[^A-Za-z\u00c0-\u024f]+$/g, '');
          if (word) frag.appendChild(icon(word, 'Latin'));
        }
        n.replaceWith(frag);
      });
    });
  }
  document.addEventListener('click', e => {
    const b = e.target && e.target.closest && e.target.closest('button.tts-word'); if (!b) return;
    e.preventDefault(); e.stopPropagation(); speakText(b.dataset.word);
  }, true);
  const obsW = new MutationObserver(() => addWordIcons());
  const startW = () => { const wb = $('#words-body'); if (wb) { obsW.observe(wb, { childList: true, subtree: true }); addWordIcons(); } else setTimeout(startW, 500); };
  startW();

  // selection menu: add "Hear in alternate language" for a reader selection
  const obs = new MutationObserver(() => {
    const menu = $('#selmenu'); if (!menu || menu.querySelector('#tts-sel')) return;
    const sel = window.getSelection(); if (!sel || !sel.rangeCount) return;
    const n = sel.anchorNode; const el = n && (n.nodeType === 1 ? n : n.parentElement);
    if (!el || !(el.closest('#reader-body') || el.closest('#words-panel'))) return;
    const b = document.createElement('button'); b.type = 'button'; b.id = 'tts-sel'; b.textContent = '🔊 Hear in alternate language';
    b.title = 'Read the selected verse(s) aloud in the language chosen in the Alternate language pane';
    b.onclick = () => { const r = selectedRange(); menu.remove(); play(r); };
    menu.appendChild(b);
  });
  obs.observe(document.body, { childList: true });

  // keep button in sync when the pane re-renders its language switch
  const obs2 = new MutationObserver(() => { ui(); updateTip(); syncSpeed(); });
  const start = () => { const sw = $('#alt-sw'); if (sw) { ui(); obs2.observe(sw.parentNode, { childList: true, subtree: false }); } else setTimeout(start, 500); };
  start();
  // watch the verse shown in the pane: any navigation (chapter change, verse click, history) stops reading
  T.lastOsis = null;
  setInterval(() => { syncSpeed(); const o = (S_().wordsOsis || '') + '|' + (S_().ref || ''); if (T.playing && T.lastOsis && o !== T.lastOsis && !T.verses.includes(o)) stop('nav'); if (!T.playing || o !== T.lastOsis) { if (!(T.playing && T.verses.includes(o))) T.lastOsis = o; } updateTip(); }, 300);
  if (window.speechSynthesis) { try { speechSynthesis.onvoiceschanged = () => {}; speechSynthesis.getVoices(); } catch {} }

  window.BETTS = { play, stop, state: () => ({ playing: T.playing, speed: speedFor(curLangKey()), speeds: T.speeds, engine: T.engine, verses: T.verses.slice(), idx: T.idx, msg: ($('#tts-msg') || {}).textContent || '' }),
    lang: () => { const o = S_().wordsOsis; return o ? currentLang(o) : null; }, pickVoice, voices: browserVoices };
})();
