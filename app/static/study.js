// BE-25 study features: personal verse notes, highlights, bookmarks, tagged verse lists, recent passages, previous/next chapter,
// clickable Strong's concordance, plain-English parsing and word hover details. Personal data: data-private/study.json (private, kept by updates, in backups).
(function () {
  const ST = {notes: {}, highlights: {}, bookmarks: [], tags: {}, history: [], version: 1};
  let saveT = null;
  function save() { clearTimeout(saveT); saveT = setTimeout(() => fetch('api/study', {method: 'POST', credentials: 'same-origin', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(ST)}), 400); }
  window.BEStudy = {data: ST, save: save};
  // ---- plain-English parsing (Robinson Greek codes as used by TAGNT; OSHB/TAHOT Hebrew codes)
  const G_POS = {V: 'verb', N: 'noun', A: 'adjective', T: 'article', P: 'personal pronoun', R: 'relative pronoun', C: 'reciprocal pronoun', D: 'demonstrative pronoun', K: 'correlative pronoun', I: 'interrogative pronoun', X: 'indefinite pronoun', Q: 'correlative or interrogative pronoun', F: 'reflexive pronoun', S: 'possessive pronoun', ADV: 'adverb', CONJ: 'conjunction', COND: 'conditional', PRT: 'particle', PREP: 'preposition', INJ: 'interjection', ARAM: 'Aramaic word', HEB: 'Hebrew word', 'N-PRI': 'proper noun (indeclinable)', 'A-NUI': 'number (indeclinable)'};
  const G_T = {P: 'present', I: 'imperfect', F: 'future', A: 'aorist', R: 'perfect', L: 'pluperfect', '2A': 'second aorist', '2F': 'second future', '2R': 'second perfect'};
  const G_V = {A: 'active', M: 'middle', P: 'passive', E: 'middle or passive', D: 'middle deponent', O: 'passive deponent', N: 'middle or passive deponent'};
  const G_M = {I: 'indicative', S: 'subjunctive', O: 'optative', M: 'imperative', N: 'infinitive', P: 'participle'};
  const G_C = {N: 'nominative', G: 'genitive', D: 'dative', A: 'accusative', V: 'vocative'};
  const G_NUM = {S: 'singular', P: 'plural'}, G_GEN = {M: 'masculine', F: 'feminine', N: 'neuter'};
  function cng(x) { if (!x) return ''; const m = x.match(/^([NGDAV])([SP])([MFN])?/); if (!m) return ''; return [G_C[m[1]], G_GEN[m[3]], G_NUM[m[2]]].filter(Boolean).join(' '); }
  function greek(code) {
    const c = String(code || '').replace(/^G:/, ''); if (!c) return '';
    if (G_POS[c]) return G_POS[c];
    const p = c.split('-');
    if (p[0] === 'V') {
      const m = (p[1] || '').match(/^(2?[PIFARL])([AMPEDON])([ISOMNP])$/); let s = 'verb';
      if (m) s += ', ' + G_T[m[1]] + ' ' + G_V[m[2]] + ' ' + G_M[m[3]];
      const rest = p[2] || '';
      if (/^[123][SP]$/.test(rest)) s += ', ' + rest[0] + (rest[0] === '1' ? 'st' : rest[0] === '2' ? 'nd' : 'rd') + ' person ' + G_NUM[rest[1]];
      else if (rest) s += ', ' + cng(rest);
      return s;
    }
    const pos = G_POS[p[0]] || p[0];
    let rest = p.slice(1).join('-'); const person = rest.match(/^([123])([NGDAV][SP][MFN]?)/);
    if (person) return pos + ', ' + person[1] + (person[1] === '1' ? 'st' : person[1] === '2' ? 'nd' : 'rd') + ' person, ' + cng(person[2]);
    const t = cng(rest); return t ? pos + ', ' + t : pos + (rest ? ' (' + rest + ')' : '');
  }
  const H_POS = {A: 'adjective', C: 'conjunction', D: 'adverb', N: 'noun', P: 'pronoun', R: 'preposition', S: 'suffix', T: 'particle', V: 'verb'};
  const H_STEM = {q: 'Qal', N: 'Niphal', p: 'Piel', P: 'Pual', h: 'Hiphil', H: 'Hophal', t: 'Hithpael', o: 'Polel', O: 'Polal', r: 'Hithpolel', m: 'Poel', M: 'Poal', k: 'Palel', K: 'Pulal', Q: 'Qal passive', l: 'Pilpel', L: 'Polpal', f: 'Hithpalpel', D: 'Nithpael', j: 'Pealal', i: 'Pilel', u: 'Hothpaal', c: 'Tiphil', v: 'Hishtaphel', w: 'Nithpalel', y: 'Nithpoel', z: 'Hithpoel'};
  const H_ASP = {p: 'perfect', q: 'sequential perfect', i: 'imperfect', w: 'sequential imperfect (wayyiqtol)', h: 'cohortative', j: 'jussive', v: 'imperative', r: 'participle active', s: 'participle passive', a: 'infinitive absolute', c: 'infinitive construct'};
  const H_P = {'1': '1st person', '2': '2nd person', '3': '3rd person'}, H_G = {m: 'masculine', f: 'feminine', b: 'both genders', c: 'common'}, H_N = {s: 'singular', p: 'plural', d: 'dual'}, H_ST = {a: 'absolute', c: 'construct', d: 'determined'};
  const H_PFX = {C: 'and', R: 'preposition', T: 'article/particle', D: 'adverb', S: 'suffix'};
  function hebrew(code) {
    let c = String(code || ''); if (!c) return '';
    c = c.replace(/^H/, '').replace(/^A(?=[A-Z])/, '');
    const parts = c.split('/'); const out = [];
    for (const w of parts) {
      if (!w) continue; const k = w[0];
      if (k === 'V') { const s = [H_POS.V, H_STEM[w[1]], H_ASP[w[2]]]; const r = w.slice(3); if (/^[123]/.test(r)) s.push(H_P[r[0]], H_G[r[1]], H_N[r[2]]); else if (r) s.push(H_G[r[0]], H_N[r[1]], H_ST[r[2]]); out.push(s.filter(Boolean).join(' ')); }
      else if (k === 'N') { const sub = {c: 'common', g: 'gentilic', p: 'proper name'}[w[1]]; out.push(['noun', sub, H_G[w[2]], H_N[w[3]], H_ST[w[4]]].filter(Boolean).join(' ')); }
      else if (k === 'S') { out.push('suffix ' + [H_P[w[2]], H_G[w[3]], H_N[w[4]]].filter(Boolean).join(' ')); }
      else if (k === 'T' && w[1] === 'd') out.push('article (the)');
      else if (k === 'C') out.push('conjunction');
      else if (k === 'R') out.push('preposition');
      else out.push(H_POS[k] || w);
    }
    return out.join(' + ');
  }
  function parsing(code, heb) { try { return (heb ? hebrew(code) : greek(code)) || ''; } catch (e) { return ''; } }
  window.BEStudy.parsing = parsing;
  // ---- concordance
  async function concordance(strong) {
    let c; try { c = await api('concordance?strong=' + encodeURIComponent(strong)); } catch (e) { return; }
    if (c.error) { $('#words-body').insertAdjacentHTML('afterbegin', '<p class="err">' + esc(c.error) + '</p>'); return; }
    const books = Object.entries(c.by_book).map(([b, n]) => esc(b) + ' ' + n).join(' · ');
    $('#words-body').innerHTML = '<div class="conc"><button type="button" id="conc-back">◀ Back to the verse</button> <b>' + esc(c.strong) + '</b> ' + esc(c.lemma ? c.lemma.lemma + ' (' + c.lemma.gloss + ')' : '') +
      '<div><b>' + c.occurrences + '</b> occurrences in <b>' + c.verse_count + '</b> verses</div><div class="dim small">' + books + '</div><ol class="conc-l">' +
      c.verses.map(v => '<li><a href="#" data-o="' + esc(v.osis) + '">' + esc(v.ref) + '</a> <span class="' + (c.strong[0] === 'H' ? 'heb' : 'grk') + '">' + esc(v.surface) + '</span> <span class="dim">' + esc(v.gloss) + (v.n > 1 ? ' (×' + v.n + ')' : '') + '</span></li>').join('') + '</ol>' +
      (c.truncated ? '<p class="dim">First ' + c.verses.length + ' verses shown.</p>' : '') + '<div class="dim small">' + esc(c.source) + '</div></div>';
    $('#words-src').textContent = 'Concordance: ' + c.source;
  }
  document.addEventListener('click', ev => {
    const a = ev.target.closest('#words-body a.conc-s'); if (a) { ev.preventDefault(); ev.stopPropagation(); concordance(a.dataset.s); return; }
    if (ev.target.closest('#conc-back')) { words(S.wordsOsis || S.sel); return; }
    const l = ev.target.closest('#words-body .conc-l a[data-o]'); if (l) { ev.preventDefault(); S.ref = label(l.dataset.o).replace(/:\d+$/, ''); S.sel = l.dataset.o; load(); }
  }, true);
  // enhance the original-language table after words() renders: clickable Strong's, plain-English parsing, hover details
  const _words = words;
  words = async function (osis) {
    await _words(osis);
    if (S.alt !== 'orig') return;
    let w; try { w = await api('words?osis=' + osis); } catch (e) { return; }
    const rows = document.querySelectorAll('#words-body table.wd tr'); const heb = w.words[0] && w.words[0].lang === 'hbo';
    rows.forEach((tr, i) => {
      const x = w.words[i]; if (!x) return;
      const pe = parsing(x.morph, heb);
      tr.title = [x.lemma ? 'lemma ' + x.lemma : '', x.translit ? 'transliteration ' + x.translit : '', x.gloss ? 'gloss ' + x.gloss : '', pe ? 'parsing: ' + pe : (x.morph || '')].filter(Boolean).join(' · ');
      const cells = tr.querySelectorAll('td');
      if (cells[1] && x.strong) { const sp = cells[1].querySelector('.mono'); if (sp) sp.outerHTML = '<a href="#" class="mono conc-s" data-s="' + esc(x.strong) + '" title="Show every occurrence of ' + esc(x.strong) + '">' + esc(x.strong) + '</a>'; }
      if (cells[2] && pe) cells[2].insertAdjacentHTML('beforeend', '<div class="parse">' + esc(pe) + '</div>');
    });
  };
  // ---- reader: prev/next chapter, recent passages, bookmarks, tagged lists
  function chapterRef(delta) {
    const p = S.passage; if (!p || !p.verses.length) return null;
    const first = p.verses[0].osis.split('.'); let bi = S.books.findIndex(b => b.osis === first[0]); let ch = +first[1] + delta;
    if (ch < 1) { if (bi === 0) return null; bi--; ch = S.books[bi].chapters; }
    else if (ch > S.books[bi].chapters) { if (bi === S.books.length - 1) return null; bi++; ch = 1; }
    return S.books[bi].name + ' ' + ch;
  }
  function navHtml() {
    const opts = ['<option value="">Recent and saved…</option>'];
    if (ST.history.length) opts.push('<optgroup label="Recent passages">' + ST.history.slice(0, 15).map(r => '<option value="r:' + esc(r) + '">' + esc(r) + '</option>').join('') + '</optgroup>');
    if (ST.bookmarks.length) opts.push('<optgroup label="Bookmarks">' + ST.bookmarks.map(o => '<option value="v:' + esc(o) + '">★ ' + esc(label(o)) + '</option>').join('') + '</optgroup>');
    for (const [t, l] of Object.entries(ST.tags)) if (l.length) opts.push('<optgroup label="Tag: ' + esc(t) + '">' + l.map(o => '<option value="v:' + esc(o) + '">' + esc(label(o)) + '</option>').join('') + '</optgroup>');
    return opts.join('');
  }
  function ensureBar() {
    if ($('#ch-prev')) { $('#hist-sel').innerHTML = navHtml(); return; }
    $('#reader-title').insertAdjacentHTML('beforebegin', '<button type="button" id="ch-prev" title="Previous chapter">◀ Prev</button><button type="button" id="ch-next" title="Next chapter">Next ▶</button>');
    $('#reader-note').insertAdjacentHTML('beforebegin', '<span id="study-bar" class="study-bar"></span><select id="hist-sel" title="Recent passages, bookmarks and tagged verse lists"></select>');
    $('#hist-sel').innerHTML = navHtml();
    $('#ch-prev').onclick = () => { const r = chapterRef(-1); if (r) { S.ref = r; S.sel = null; load(); } };
    $('#ch-next').onclick = () => { const r = chapterRef(1); if (r) { S.ref = r; S.sel = null; load(); } };
    $('#hist-sel').onchange = ev => { const v = ev.target.value; ev.target.value = ''; if (!v) return; if (v.startsWith('r:')) { S.ref = v.slice(2); S.sel = null; } else { S.sel = v.slice(2); S.ref = label(S.sel).replace(/:\d+$/, ''); } load(); };
  }
  const HL = ['yellow', 'green', 'blue', 'pink'];
  function studyBar() {
    const o = S.sel; const bar = $('#study-bar'); if (!bar) return;
    if (!o) { bar.innerHTML = ''; return; }
    const bm = ST.bookmarks.includes(o);
    bar.innerHTML = '<span class="dim">' + esc(label(o)) + ':</span> <button type="button" data-a="note" title="Write a personal note on this verse">Note</button>' +
      '<select data-a="hl" title="Highlight this verse"><option value="">Highlight…</option>' + HL.map(c => '<option value="' + c + '"' + (ST.highlights[o] === c ? ' selected' : '') + '>' + c + '</option>').join('') + '<option value="none">remove</option></select>' +
      '<button type="button" data-a="bm" title="' + (bm ? 'Remove bookmark' : 'Bookmark this verse') + '">' + (bm ? '★ Bookmarked' : '☆ Bookmark') + '</button>' +
      '<button type="button" data-a="tag" title="Add this verse to a tagged verse list">Tag…</button>';
    bar.onclick = ev => {
      const b = ev.target.closest('button[data-a]'); if (!b) return;
      if (b.dataset.a === 'note') { const t = prompt('Personal note for ' + label(o) + ' (leave empty to delete):', ST.notes[o] || ''); if (t === null) return; if (t.trim()) ST.notes[o] = t.trim(); else delete ST.notes[o]; }
      if (b.dataset.a === 'bm') { ST.bookmarks = bm ? ST.bookmarks.filter(x => x !== o) : [o].concat(ST.bookmarks); }
      if (b.dataset.a === 'tag') { const t = prompt('Tag name for ' + label(o) + ' (for example "promises"):', ''); if (!t || !t.trim()) return; const k = t.trim().slice(0, 40); ST.tags[k] = ST.tags[k] || []; if (!ST.tags[k].includes(o)) ST.tags[k].push(o); }
      save(); decorate(); studyBar(); ensureBar();
    };
    bar.onchange = ev => { const s = ev.target.closest('select[data-a="hl"]'); if (!s) return; if (s.value === 'none') delete ST.highlights[o]; else if (s.value) ST.highlights[o] = s.value; save(); decorate(); };
  }
  function decorate() {
    document.querySelectorAll('#reader-body tr.unote').forEach(e => e.remove());
    document.querySelectorAll('#reader-body tr[data-o]').forEach(tr => {
      const o = tr.dataset.o; HL.forEach(c => tr.classList.remove('hl-' + c)); if (ST.highlights[o]) tr.classList.add('hl-' + ST.highlights[o]);
      const vn = tr.querySelector('td.vn'); const old = vn && vn.querySelector('.bmk'); if (old) old.remove();
      if (vn && ST.bookmarks.includes(o)) vn.insertAdjacentHTML('afterbegin', '<span class="bmk" title="Bookmarked">★</span>');
      if (ST.notes[o]) tr.insertAdjacentHTML('afterend', '<tr class="unote"><td></td><td colspan="' + (tr.children.length - 1) + '"><b>My note:</b> ' + esc(ST.notes[o]) + '</td></tr>');
    });
  }
  const _load = load;
  load = async function () {
    await _load();
    if (S.ref) { ST.history = [S.ref].concat(ST.history.filter(r => r !== S.ref)).slice(0, 30); save(); }
    ensureBar(); decorate(); studyBar();
  };
  const _select = select;
  select = function (osis, noscroll) { _select(osis, noscroll); studyBar(); };
  fetch('api/study', {credentials: 'same-origin'}).then(r => r.json()).then(d => { for (const k of Object.keys(ST)) if (d && d[k] !== undefined) ST[k] = d[k]; if ($('#reader-body tr[data-o]')) { ensureBar(); decorate(); studyBar(); } }).catch(() => {});
})();
