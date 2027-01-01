// BE-26 (a) Passage guide: one page gathering, for the open passage and selected verse, the ESV Study Bible notes, cross references with votes,
// people/places/events/themes, key original-language words, textual notes/variants and maps & media. Reads existing app APIs only.
(function () {
  async function guide() {
    const first = document.querySelector('#reader-body tr[data-o]'); if (!first) return;
    const osis = S.sel || first.dataset.o; const ref = S.ref;
    $('#drawer').hidden = false; $('#drawer').classList.add('wide'); $('#drawer-title').textContent = 'Passage guide: ' + ref + ' (verse ' + label(osis) + ')';
    $('#drawer-body').innerHTML = '<p class="wait">Gathering…</p>';
    const safe = p => p.catch(() => null);
    const [nt, xr, ont, w, md, vr, tn] = await Promise.all([safe(api('notes?osis=' + osis)), safe(api('xrefs?osis=' + osis)), safe(api('ontology/passage?ref=' + encodeURIComponent(ref))),
      safe(api('words?osis=' + osis)), safe(api('media?ref=' + encodeURIComponent(ref))), safe(api('variants?osis=' + osis)), safe(api('alt?osis=' + osis + '&lang=lat-vul'))]);
    const sec = (t, body, src) => '<section class="pg"><h4>' + esc(t) + '</h4>' + (body || '<p class="dim">Nothing in the data for this.</p>') + (src ? '<div class="dim small">' + esc(src) + '</div>' : '') + '</section>';
    let h = '<p class="dim small">Selected verse: ' + esc(label(osis)) + '. Select another verse in the reader and reopen the guide to change it. Interpretation (study notes) is labelled as such.</p>';
    if (!(nt && nt.notes && nt.notes.length) && !(window.S && S.meta && S.meta.esv_local)) { /* BE-50: no study notes on this computer: leave the empty licensed section out */ } else
    h += sec('ESV Study Bible notes (interpretation)', nt && nt.notes && nt.notes.length ? nt.notes.slice(0, 6).map(n => '<div class="pgn"><b>' + esc(n.start_osis === n.end_osis ? label(n.start_osis) : label(n.start_osis) + '–' + label(n.end_osis)) + '</b> ' + esc(String(n.text).slice(0, 700)) + (String(n.text).length > 700 ? '…' : '') + '</div>').join('') : '', 'ESV Study Bible (Crossway), private copy on this computer.');
    const cm = await safe(api('commentary?osis=' + osis));
    h += sec('Commentaries (each commentator\'s view)', cm && cm.items && cm.items.length ? cm.items.map(c => '<details class="pgc-c"' + (c.source_id === 'jfb' ? ' open' : '') + '><summary><b>' + esc(c.author) + '</b> on ' + esc(c.start_osis === c.end_osis ? label(c.start_osis) : label(c.start_osis) + '–' + label(c.end_osis).split(':').pop()) + ' <span class="dim">— ' + esc(c.name) + '. This is the commentator\'s interpretation.</span></summary><div class="cm-t">' + esc(c.text).replace(/\n/g, '<br>') + (c.truncated ? ' …' : '') + '</div></details>').join('') : '', "Matthew Henry (CrossWire SWORD module), Jamieson-Fausset-Brown (1871, CrossWire SWORD module) and John Gill (MySword module): all public-domain texts. The Gill module file states no license of its own; the text is by John Gill (died 1771).");
    h += sec('Cross references', xr && xr.items && xr.items.length ? '<ol>' + xr.items.slice(0, 12).map(x => '<li><a href="#" data-o="' + esc(x.to) + '">' + esc(x.ref) + '</a> <span class="dim">(' + x.votes + ' votes)</span> ' + esc(String(x.text || '').slice(0, 160)) + '</li>').join('') + '</ol>' : '', 'OpenBible.info cross references (CC BY), votes = how many people found the link helpful.');
    const E = (ont && ont.entities) || {}; const groups = [['person', 'People'], ['place', 'Places'], ['event', 'Events'], ['theme', 'Themes'], ['covenant', 'Covenants'], ['prophecy', 'Prophecies']];
    h += sec('People, places, events and themes', groups.filter(([k]) => (E[k] || []).length).map(([k, l]) => '<div><b>' + l + ':</b> ' + E[k].slice(0, 15).map(e => '<a href="#" class="pge" data-id="' + esc(e.id) + '">' + esc(e.label) + '</a>' + (e.interp ? ' <span class="dim">(debated)</span>' : '')).join(', ') + '</div>').join(''), 'Ontology (Theographic CC BY-SA 4.0 and app extraction).');
    const ws = (w && w.words || []).filter(x => x.strong && !/^(T-|CONJ|PREP|PRT|HTd|HC|HR)/.test(x.morph || '') && !/^(H9|G3588|G2532|G1161)/.test(x.strong));
    h += sec('Key original-language words', ws.length ? ws.slice(0, 10).map(x => '<div><b>' + esc(x.translit) + '</b> <span class="' + (x.lang === 'hbo' ? 'heb' : 'grk') + '">' + esc(x.surface) + '</span> "' + esc(x.gloss) + '" <a href="#" class="pgc" data-s="' + esc(x.strong) + '">' + esc(x.strong) + '</a> <span class="dim">' + esc(window.BEStudy && BEStudy.parsing ? BEStudy.parsing(x.morph, x.lang === 'hbo') : x.morph) + '</span></div>').join('') : '', 'STEPBible TAHOT/TAGNT (CC BY 4.0). Click a Strong\'s number for every occurrence.');
    const vb = (vr && vr.variants && vr.variants.length ? vr.variants.map(x => '<div><span class="grk">' + esc(x.greek) + '</span> <span class="dim">"' + esc(x.english) + '"</span> — in ' + esc(x.in.join(', ')) + (x.not_in.length ? '; not in ' + esc(x.not_in.join(', ')) : '') + '</div>').join('') : '') +
      ((tn && tn.notes || []).map(n => '<div><b>Textual note:</b> ' + esc(n.title) + '. ' + esc(n.note) + '</div>').join(''));
    h += sec('Textual notes and variants', vb, 'STEPBible TAGNT edition tags (CC BY 4.0); Vulgate textual notes cite public-domain works.');
    h += sec('Maps and media', md && md.items && md.items.length ? '<ul>' + md.items.slice(0, 12).map(m => '<li>' + esc(m.title || m.caption || m.id) + ' <span class="dim">(' + esc(m.kind) + ')</span></li>').join('') + '</ul><p class="dim">Open them in the Maps &amp; media tab.</p>' : '', 'ESV Study Bible maps and charts (private) and the app map.');
    $('#drawer-body').innerHTML = h;
    $('#drawer-body').onclick = ev => {
      const a = ev.target.closest('a[data-o]'); if (a) { ev.preventDefault(); $('#drawer').hidden = true; S.ref = label(a.dataset.o).replace(/:\d+$/, ''); S.sel = a.dataset.o; load(); return; }
      const e = ev.target.closest('a.pge'); if (e) { ev.preventDefault(); api('ontology/object?id=' + encodeURIComponent(e.dataset.id)).then(showEntity); return; }
      const c = ev.target.closest('a.pgc'); if (c) { ev.preventDefault(); $('#drawer').hidden = true; S.alt = 'orig'; words(osis).then(() => { const l = document.querySelector('#words-body a.conc-s[data-s="' + c.dataset.s + '"]'); if (l) l.click(); }); }
    };
  }
  const _load = load;
  load = async function () { await _load(); if (!$('#guide-btn') && $('#hist-sel')) { $('#hist-sel').insertAdjacentHTML('beforebegin', '<button type="button" id="guide-btn" title="One page with notes, cross references, people, places, words, variants and media for this passage">Passage guide</button>'); $('#guide-btn').onclick = guide; } };
  window.BEGuide = guide;
})();
