// BE-25 (part 2): private ESV headings/footnotes/cross-reference markers in the reader, full lexicon entries, Ask about selected text,
// font size and layout controls, named saved layouts (stored privately in data-private/study.json).
(function () {
  const ST = window.BEStudy.data;
  // ---- ESV headings, footnotes and cross-reference markers (private import; PC only)
  async function esvExtras() {
    const first = document.querySelector('#reader-body tr[data-o]'); if (!first) return; const [bk, ch] = first.dataset.o.split('.');
    if (!document.querySelector('#reader-body td.esv')) return;
    let x; try { x = await api('esv-extras?book=' + bk + '&chapter=' + ch); } catch (e) { return; }
    if (!x.enabled) return;
    document.querySelectorAll('#reader-body tr[data-o]').forEach(tr => {
      const o = tr.dataset.o; const td = tr.querySelector('td.esv'); if (!td || td.dataset.ext) return; td.dataset.ext = '1';
      (x.headings[o] || []).forEach(h => { if (!(tr.previousElementSibling && tr.previousElementSibling.classList.contains('ehead') && tr.previousElementSibling.innerText.includes(h))) tr.insertAdjacentHTML('beforebegin', '<tr class="ehead"><td></td><td colspan="' + (tr.children.length - 1) + '">' + esc(h) + ' <span class="dim small">(ESV heading)</span></td></tr>'); });
      const fn = x.footnotes[o] || [], xr = x.xrefs[o] || []; let m = '';
      fn.forEach((f, i) => { m += '<sup class="efn" title="ESV footnote: ' + esc(f) + '">' + String.fromCharCode(97 + i) + '</sup>'; });
      if (xr.length) m += '<sup class="exr" title="ESV cross references: ' + esc(xr.join('; ')) + '">✚' + xr.length + '</sup>';
      if (m) td.insertAdjacentHTML('beforeend', ' ' + m);
    });
  }
  // ---- full lexicon entry in the concordance view
  const obs = new MutationObserver(() => {
    const c = document.querySelector('#words-body .conc'); if (!c || c.dataset.lex) return; c.dataset.lex = '1';
    const s = c.querySelector('b'); if (!s) return;
    api('concordance?strong=' + encodeURIComponent(s.textContent) + '&limit=1').then(d => {
      if (d.lemma && d.lemma.definition) c.querySelector('ol').insertAdjacentHTML('beforebegin', '<details class="lex" open><summary>Lexicon entry: ' + esc(d.lemma.lemma) + ' (' + esc(d.lemma.translit || '') + ')</summary><div class="lexd">' + esc(d.lemma.definition).replace(/__/g, '<br>') + '</div><div class="dim small">' + (d.lemma.source_id === 'src:stepbible-tbesg' ? 'STEPBible TBESG, abridged from Abbott-Smith (CC BY 4.0)' : 'STEPBible TBESH, abridged from BDB (CC BY 4.0)') + '</div></details>');
    }).catch(() => {});
  });
  obs.observe(document.body, {childList: true, subtree: true});
  // ---- Ask about selected text
  const ACTIONS = [['Explain', 'Explain this'], ['Word study', 'Do a word study on the key word(s) in this'], ['Cross-references', 'What are the cross-references for this'], ['Compare translations', 'Compare the translations of this'], ['What do scholars say', 'What do the commentaries, study notes and reference works in the app say about this'], ['Ask…', '']];
  function srcOf(node) {
    const el = node.nodeType === 1 ? node : node.parentElement; if (!el) return null;
    const tr = el.closest('#reader-body tr[data-o]'); if (tr) { const td = el.closest('td'); const i = td ? [...tr.children].indexOf(td) : -1; const th = i > 0 ? document.querySelectorAll('#reader-body thead th')[i] : null; return {kind: 'Bible text', ref: label(tr.dataset.o), osis: tr.dataset.o, tr: th ? th.textContent.replace(/\s*\(ESV\)\s*/, '').trim() : ''}; }
    if (el.closest('#words-panel')) return {kind: 'Alternate language pane', ref: S.wordsOsis ? label(S.wordsOsis) : '', osis: S.wordsOsis};
    if (el.closest('#notes-panel')) return {kind: 'ESV Study Bible note', ref: S.sel ? label(S.sel) : '', osis: S.sel};
    if (el.closest('#art-panel')) return {kind: 'ESV Study Bible article', ref: ($('#art-title') || {}).textContent || ''};
    if (el.closest('#ask-out')) return {kind: 'AI answer', ref: ''};
    if (el.closest('#drawer') || el.closest('.ref-body') || el.closest('#ref-panel')) return {kind: 'Dictionary or encyclopedia article', ref: ($('#drawer-title') || {}).textContent || ''};
    if (el.closest('#xref-panel')) return {kind: 'Cross reference', ref: S.sel ? label(S.sel) : ''};
    return null;
  }
  let menu = null;
  function hideMenu() { if (menu) { menu.remove(); menu = null; } }
  document.addEventListener('mouseup', ev => {
    if (ev.target.closest && ev.target.closest('#selmenu')) return;
    setTimeout(() => {
      const sel = window.getSelection(); const txt = sel ? sel.toString().trim() : '';
      hideMenu(); if (!txt || txt.length < 2 || txt.length > 1500 || !sel.rangeCount) return;
      const src = srcOf(sel.anchorNode); if (!src) return;
      const r = sel.getRangeAt(0).getBoundingClientRect();
      menu = document.createElement('div'); menu.id = 'selmenu'; menu.className = 'selmenu';
      menu.style.left = Math.max(4, r.left + window.scrollX) + 'px'; menu.style.top = (r.bottom + window.scrollY + 4) + 'px';
      menu.innerHTML = '<span class="dim small">Ask local AI:</span> ' + ACTIONS.map(([l], i) => '<button type="button" data-i="' + i + '">' + esc(l) + '</button>').join('');
      menu.onclick = e2 => {
        const b = e2.target.closest('button[data-i]'); if (!b) return; const a = ACTIONS[+b.dataset.i];
        let q = a[1]; if (!q) { q = prompt('Ask about the selected text:', ''); if (!q) { hideMenu(); return; } }
        const where = src.kind + (src.ref ? ' at ' + src.ref : '') + (src.tr ? ' (' + src.tr + ')' : '');
        const full = q + ': "' + txt.slice(0, 900) + '" [selected from the ' + where + ']';
        if (src.osis) { S.sel = src.osis; }
        hideMenu(); $('#ask-input').value = full; $('#ask-input').focus(); $('#ask-form').requestSubmit();
      };
      document.body.appendChild(menu);
    }, 10);
  });
  document.addEventListener('mousedown', ev => { if (menu && !ev.target.closest('#selmenu')) hideMenu(); });
  // ---- font size + named layouts
  const LKEYS = ['bible_ask_h', 'bible_books_w', 'bible_side_w', 'bible_words_h', 'bible_font'];
  function applyFont() { const savedFont = +(localStorage.getItem('bible_font') || 0); const f = savedFont ? Math.max(12, savedFont) : 0; document.documentElement.style.setProperty('--be-font', f ? f + 'px' : ''); document.body.classList.toggle('be-font', !!f); }
  function layoutBar() {
    if ($('#lay-sel')) { $('#lay-sel').innerHTML = opts(); return; }
    const host = $('#reader-note'); if (!host) return;
    host.insertAdjacentHTML('afterend', '<span class="lay-bar"><button type="button" id="font-dn" title="Smaller text">A−</button><button type="button" id="font-up" title="Larger text">A+</button><select id="lay-sel" title="Saved layouts: panel sizes and text size"></select></span>');
    $('#lay-sel').innerHTML = opts();
    const step = d => { const cur = +(localStorage.getItem('bible_font') || 14); const n = Math.min(24, Math.max(12, cur + d)); localStorage.setItem('bible_font', String(n)); applyFont(); if (window.BEView) BEView.schedule(); };
    $('#font-dn').onclick = () => step(-1); $('#font-up').onclick = () => step(1);
    $('#lay-sel').onchange = ev => {
      const v = ev.target.value; ev.target.value = ''; ST.layouts = ST.layouts || {};
      if (v === '+save') { const n = prompt('Name for this layout (panel sizes and text size):', ''); if (!n || !n.trim()) return; const d = {}; LKEYS.forEach(k => { const x = localStorage.getItem(k); if (x !== null) d[k] = x; }); ST.layouts[n.trim().slice(0, 40)] = d; window.BEStudy.save(); layoutBar(); return; }
      if (v.startsWith('del:')) { if (confirm('Delete the layout "' + v.slice(4) + '"?')) { delete ST.layouts[v.slice(4)]; window.BEStudy.save(); layoutBar(); } return; }
      if (v.startsWith('use:')) { const d = ST.layouts[v.slice(4)] || {}; LKEYS.forEach(k => { if (d[k] !== undefined) localStorage.setItem(k, d[k]); else localStorage.removeItem(k); }); if (window.BEView) BEView.saveNow && BEView.saveNow(); setTimeout(() => location.reload(), 300); }
    };
  }
  function opts() { const L = Object.keys(ST.layouts || {}); return '<option value="">Layouts…</option><option value="+save">Save current layout…</option>' + (L.length ? '<optgroup label="Switch to">' + L.map(n => '<option value="use:' + esc(n) + '">' + esc(n) + '</option>').join('') + '</optgroup><optgroup label="Delete">' + L.map(n => '<option value="del:' + esc(n) + '">' + esc(n) + '</option>').join('') + '</optgroup>' : ''); }
  applyFont();
  const _load = load;
  load = async function () { await _load(); layoutBar(); esvExtras(); };
  window.BEStudy.layoutBar = layoutBar;
})();
