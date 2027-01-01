// BE-25b: speaker colour coding (legend + toggles), grammar colour coding in the original-language pane, Nave's/Torrey's topic browser.
(function () {
  const CATS = [
    ['god', 'God speaking', 'Provisional: found by a rule-based pass over speech introductions ("Yahweh said", "God said", a voice from heaven).'],
    ['jesus', 'Jesus', 'From the World English Bible words-of-Christ markup (public domain), mapped to verses.'],
    ['angel', 'Angels', 'Provisional: rule-based pass ("the angel said", Gabriel, Michael).'],
    ['angel_lord', 'Angel of the LORD (debated identity)', 'Debated identity: many interpreters read the Angel of the LORD as a created angel; many others as a pre-incarnate appearance of the Son, or as God himself. Shown in its own style so the reader can decide. Provisional: rule-based pass.'],
    ['satan', 'Satan, the accuser, demons', 'Provisional: rule-based pass ("Satan said", "the serpent said", unclean spirits, demons).']];
  const KEY = 'be.speakers';
  function prefs() { try { return Object.assign({ on: false, red: false, god: true, jesus: true, angel: true, angel_lord: true, satan: true }, JSON.parse(localStorage.getItem(KEY) || '{}')); } catch (e) { return { on: false }; } }
  function save(p) { try { localStorage.setItem(KEY, JSON.stringify(p)); } catch (e) {} }
  let meta = null;
  async function paint() {
    const p = prefs(); const body = document.getElementById('reader-body'); if (!body) return;
    body.classList.toggle('spk-on', !!p.on); body.classList.toggle('spk-red', !!p.red);
    CATS.forEach(([k]) => body.classList.toggle('spk-hide-' + k, !p[k]));
    legend(p);
    if (!p.on) return;
    const first = body.querySelector('tr[data-o]'); if (!first) return;
    const parts = first.dataset.o.split('.'); const want = parts[0] + '.' + parts[1];
    if (body.dataset.spk === want) return;
    const d = await api('speakers?book=' + encodeURIComponent(parts[0]) + '&chapter=' + parts[1]); meta = d.meta || meta;
    body.querySelectorAll('tr[data-o]').forEach(tr => {
      CATS.forEach(([k]) => tr.classList.remove('spk-' + k)); tr.removeAttribute('data-spk');
      const t = (d.v || {})[tr.dataset.o]; if (!t) return;
      t.forEach(k => tr.classList.add('spk-' + k));
      tr.title = 'Contains speech by: ' + t.map(k => CATS.find(c => c[0] === k)[1]).join(', ') + (t.some(k => k !== 'jesus') ? ' (provisional tag)' : '');
    });
    body.dataset.spk = want; legend(p);
  }
  function legend(p) {
    let lg = document.getElementById('spk-legend');
    if (!p.on) { if (lg) lg.hidden = true; return; }
    const body = document.getElementById('reader-body'); if (!body) return;
    if (!lg) { lg = document.createElement('div'); lg.id = 'spk-legend'; body.parentNode.insertBefore(lg, body); lg.onchange = ev => { const c = ev.target; if (!c.dataset.k) return; const q = prefs(); q[c.dataset.k] = c.checked; save(q); delete body.dataset.spk; paint(); }; }
    lg.hidden = false;
    const cov = meta && meta.coverage ? ' Coverage: ' + Object.entries(meta.coverage).map(([k, n]) => (CATS.find(c => c[0] === k) || [0, k])[1].split(' (')[0] + ' ' + n).join(', ') + ' verses of ' + meta.total_verses + '.' : '';
    lg.innerHTML = '<b>Speakers</b> ' + CATS.map(([k, l, tip]) => '<label class="spk-chip spk-k-' + k + '" title="' + esc(tip) + '"><input type="checkbox" data-k="' + k + '"' + (p[k] ? ' checked' : '') + '> ' + esc(l) + (k === 'angel_lord' ? ' <span class="spk-i" title="' + esc(tip) + '">ⓘ</span>' : '') + '</label>').join('') +
      '<label class="spk-chip" title="Show verses with words of Jesus in red text (whole verse; the tag is verse-level)"><input type="checkbox" data-k="red"' + (p.red ? ' checked' : '') + '> Red letter</label>' +
      '<details class="small dim"><summary>About these tags</summary>Tags are per verse: a coloured verse contains speech by that speaker; it does not mean every word is theirs. Jesus: World English Bible red-letter markup (public domain). All other speakers are provisional, from a rule-based pass by this app, not checked verse by verse.' + esc(cov) + '</details>';
  }
  // ---- grammar colours (original-language pane)
  function pos(m, heb) {
    if (!m) return '';
    if (heb) { const seg = m.replace(/^H/, '').split('/').pop(); const c = seg[0]; return { V: 'v', N: 'n', A: 'a', R: 'p', C: 'c', P: 'r', T: seg[1] === 'd' ? 't' : 'x', D: 'd' }[c] || ''; }
    const c = m.split('-')[0]; return { V: 'v', N: 'n', A: 'a', PREP: 'p', CONJ: 'c', P: 'r', R: 'r', C: 'r', D: 'r', K: 'r', I: 'r', X: 'r', Q: 'r', F: 'r', S: 'r', T: 't', ADV: 'd', PRT: 'x', INJ: 'x', COND: 'c' }[c] || '';
  }
  const GL = [['v', 'Verb'], ['n', 'Noun'], ['a', 'Adjective'], ['r', 'Pronoun'], ['p', 'Preposition'], ['c', 'Conjunction'], ['t', 'Article'], ['d', 'Adverb'], ['x', 'Particle']];
  function gcolor() {
    const on = localStorage.getItem('be.gram') === '1'; /* off by default: optional overlay */ const wb = document.getElementById('words-body'); if (!wb) return;
    const tb = wb.querySelector('table.wd'); if (!tb || S.alt !== 'orig') return;
    tb.querySelectorAll('tr').forEach(tr => { const tds = tr.querySelectorAll('td'); const m = tds.length ? tds[tds.length - 1].textContent.trim().split(/\s/)[0] : ''; const heb = !!tr.querySelector('.heb'); const k = pos(m, heb); tr.className = (tr.className.replace(/\bgp-\w\b/g, '') + (k ? ' gp-' + k : '')).trim(); });
    wb.classList.toggle('gram-on', on);
    if (!wb.querySelector('.gram-legend')) tb.insertAdjacentHTML('beforebegin', '<div class="gram-legend small"><label title="Colour each word by part of speech, from the STEPBible morphology codes"><input type="checkbox" class="gram-tg"' + (on ? ' checked' : '') + '> Grammar colours</label> <span class="gram-key">' + GL.map(([k, l]) => '<span class="gp-' + k + '"><b>' + l + '</b></span>').join(' ') + '</span></div>');
    const tg = wb.querySelector('.gram-tg'); if (tg) tg.onchange = () => { localStorage.setItem('be.gram', tg.checked ? '1' : '0'); wb.classList.toggle('gram-on', tg.checked); };
  }
  // ---- topic browser
  async function topics(src, letter, q) {
    src = src || localStorage.getItem('be.topic.src') || 'nave'; letter = letter || localStorage.getItem('be.topic.letter') || 'A';
    localStorage.setItem('be.topic.src', src); localStorage.setItem('be.topic.letter', letter);
    $('#drawer').hidden = false; $('#drawer').classList.add('wide'); $('#drawer-title').textContent = 'Topics: ' + (src === 'nave' ? "Nave's Topical Bible" : "Torrey's New Topical Textbook");
    const d = await api('ref/topics?source=' + src + (q ? '&q=' + encodeURIComponent(q) : '&letter=' + letter));
    const letters = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'.split('');
    $('#drawer-body').innerHTML = '<div class="tp-bar"><label><input type="radio" name="tpsrc" value="nave"' + (src === 'nave' ? ' checked' : '') + "> Nave's (1896)</label> <label><input type=\"radio\" name=\"tpsrc\" value=\"torrey\"" + (src === 'torrey' ? ' checked' : '') + "> Torrey's (1897)</label> <input type=\"search\" id=\"tp-q\" placeholder=\"Filter topics\" value=\"" + esc(q || '') + '"></div><div class="tp-letters">' + letters.map(l => '<a href="#" data-l="' + l + '"' + (l === letter && !q ? ' class="on"' : '') + '>' + l + '</a>').join('') + '</div>' +
      '<p class="dim small">' + d.items.length + ' topics. Public-domain topical indexes; the verse lists are their compilers\' choices. Click a topic to open it with its verses.</p><ul class="tp-list">' + d.items.map(i => '<li><a href="#" data-id="' + i.id + '">' + esc(i.title) + '</a> <span class="dim">' + (i.n_refs || 0) + ' refs</span></li>').join('') + '</ul>';
    const b = $('#drawer-body');
    b.onclick = ev => { const l = ev.target.closest('a[data-l]'); if (l) { ev.preventDefault(); topics(src, l.dataset.l); return; } const a = ev.target.closest('a[data-id]'); if (a) { ev.preventDefault(); window.BERef.openEntry(+a.dataset.id); } };
    b.onchange = ev => { if (ev.target.name === 'tpsrc') topics(ev.target.value, letter); };
    const qi = $('#tp-q'); qi.onkeydown = ev => { if (ev.key === 'Enter') topics(src, letter, qi.value.trim()); };
  }
  const _load = load;
  load = async function () { await _load(); const r = document.getElementById('reader-body'); if (r) delete r.dataset.spk;
    if (!$('#spk-btn') && $('#hist-sel')) { $('#hist-sel').insertAdjacentHTML('beforebegin', '<button type="button" id="spk-btn" title="Colour verses by who is speaking (God, Jesus, angels, the Angel of the LORD, Satan/demons)">Speakers</button><button type="button" id="topics-btn" title="Browse Nave\'s and Torrey\'s topics">Topics</button>');
      $('#spk-btn').onclick = () => { const p = prefs(); p.on = !p.on; save(p); paint(); $('#spk-btn').classList.toggle('on', p.on); }; $('#topics-btn').onclick = () => topics(); }
    $('#spk-btn') && $('#spk-btn').classList.toggle('on', prefs().on); paint(); };
  const _words = words;
  words = async function (osis) { const r = await _words(osis); try { gcolor(); } catch (e) {} return r; };
  window.BESpeakers = { paint, prefs, topics, pos };
})();
