/* BE-45: Distant Kinship Bridges 1-8
   1. Commentary side tab with source chips (Source <-> Commentary, Book/Chapter <-> Commentary)
   2. Cross-reference source & method chips (CrossReference <-> Source)
   3. Source chips on timeline, entity, and quotation rows (Event/Prophecy/Group <-> Source)
   4. Book intro & media icons on the book header (Book <-> Article, Book <-> Media)
   5. Commentary link on map journey stops (Commentary/CrossReference <-> Journey)
   6. Timeline marker on Reader verses (Verse <-> Event)
   7. Entity summary popover in Reader & commentary (Verse/Commentary/Book <-> EntitySummary)
   8. Media thumbnail pill on the active verse (Verse <-> Media)
*/
(function () {
  'use strict';
  const $ = s => document.querySelector(s);
  const E = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const J = async u => {
    const r = await fetch(u, { credentials: 'same-origin' });
    const d = await r.json().catch(() => ({ error: 'bad response' }));
    if (!r.ok && !d.error) d.error = 'HTTP ' + r.status;
    return d;
  };

  const ST = {
    commScope: 'verse',     // 'verse' | 'chapter'
    commSource: '',         // '' = all
    commOsis: '',
    commBook: '',
    commChapter: 0,
    xrefFilter: 'all',      // 'all' | 'openbible' | 'quotes' | 'fulfills' | 'parallel_to' | 'alludes_to'
    lastXrefData: null,
    lastPassageEnts: [],
    popEl: null,
    sourcesCache: null,
    mediaItems: [],
  };

  // ---- Shared: Source Provenance Chip (Bridges 1, 2, 3) ----
  const SRC_LABELS = {
    'src:openbible-xref': 'OpenBible.info',
    'src:theographic': 'Theographic',
    'src:openbible-geo': 'OpenBible Geo',
    'src:stepbible-tahot': 'STEPBible TAHOT',
    'src:stepbible-tagnt': 'STEPBible TAGNT',
    'src:mhc': 'Matthew Henry',
    'src:jfb': 'Jamieson-Fausset-Brown',
    'src:gill': 'John Gill',
    'src:barnes': "Barnes' Notes",
    'src:clarke': 'Adam Clarke',
    'src:grok-extract': 'App ontology (curated)',
  };

  function shortSourceLabel(sid) {
    if (!sid) return 'Sources';
    if (SRC_LABELS[sid]) return SRC_LABELS[sid];
    return String(sid).replace(/^src:/, '').replace(/[-_]/g, ' ');
  }

  function sourceChipHtml(sourceId, method) {
    const sid = sourceId || '';
    const lab = shortSourceLabel(sid);
    const m = method ? ' · ' + method : '';
    return '<button type="button" class="br-src-chip" data-src="' + E(sid) + '" title="View source & license provenance: ' + E(sid || 'all sources') + E(m) + '">Source: ' + E(lab) + (method ? ' <span class="dim">(' + E(method) + ')</span>' : '') + '</button>';
  }

  async function openSourceById(sourceId) {
    if (window.BEApp && window.BEApp.openSources) {
      await window.BEApp.openSources(sourceId);
    } else {
      const link = $('#sources-link');
      if (link) link.click();
    }
    if (!sourceId) return;
    setTimeout(() => {
      const body = $('#drawer-body');
      if (!body) return;
      const needle = String(sourceId).toLowerCase();
      const rows = [...body.querySelectorAll('.note, tr, li, div')];
      for (const el of rows) {
        if ((el.dataset && el.dataset.src === sourceId) || el.textContent.toLowerCase().includes(needle) || el.textContent.toLowerCase().includes(shortSourceLabel(sourceId).toLowerCase())) {
          el.classList.add('br-src-hit');
          el.scrollIntoView({ block: 'center' });
          setTimeout(() => el.classList.remove('br-src-hit'), 2600);
          break;
        }
      }
    }, 260);
  }

  // ---- Bridge 1: Commentary side tab with source chips ----
  async function loadCommentary(osis, book, chapter) {
    if (osis) ST.commOsis = osis;
    if (book) ST.commBook = book;
    if (chapter) ST.commChapter = chapter;
    const body = $('#comm-body');
    const title = $('#comm-title');
    const chips = $('#comm-src-chips');
    if (!body) return;

    const useChapter = ST.commScope === 'chapter' || !ST.commOsis;
    const q = new URLSearchParams();
    if (useChapter && ST.commBook && ST.commChapter) {
      q.set('book', ST.commBook);
      q.set('chapter', String(ST.commChapter));
    } else if (ST.commOsis) {
      q.set('osis', ST.commOsis);
    } else {
      body.innerHTML = '<p class="dim">Select a verse or chapter to read public-domain commentary.</p>';
      return;
    }
    if (ST.commSource) q.set('source', ST.commSource);

    if (title) title.textContent = useChapter ? (ST.commBook + ' ' + ST.commChapter) : ST.commOsis;
    body.innerHTML = '<p class="wait">Loading commentary…</p>';

    const d = await J('api/commentary?' + q.toString());
    if (!d || !d.available) {
      body.innerHTML = '<p class="dim">Public-domain commentary database is not available on this computer.</p>';
      return;
    }

    // Source filter chips
    if (chips) {
      const srcs = d.sources || [];
      let ch = '<button type="button" class="br-filter-chip' + (!ST.commSource ? ' on' : '') + '" data-comm-src="">All sources</button>';
      for (const s of srcs) {
        ch += '<button type="button" class="br-filter-chip' + (ST.commSource === s.id ? ' on' : '') + '" data-comm-src="' + E(s.id) + '" title="' + E((s.author || s.name) + ' (' + (s.license || 'Public Domain') + ')') + '">' + E(s.author || s.name || s.id) + '</button>';
      }
      chips.innerHTML = ch;
    }

    const items = d.items || [];
    const tabBtn = $('#side-tab-comm');
    if (tabBtn) tabBtn.textContent = 'Commentary' + (items.length ? ' (' + items.length + ')' : '');

    if (!items.length) {
      body.innerHTML = '<p class="dim">No commentary entries match this ' + (useChapter ? 'chapter' : 'verse') + (ST.commSource ? ' for the selected source' : '') + '.</p>';
      return;
    }

    // Entity summary chips for quick cross-reference inside commentary (Bridge 7)
    const entStrip = ST.lastPassageEnts.length
      ? '<div class="br-comm-ents"><span class="dim">Entities here:</span> ' +
        ST.lastPassageEnts.slice(0, 6).map(e => '<button type="button" class="br-ent-chip" data-ent-id="' + E(e.id) + '" data-ent-label="' + E(e.label) + '">' + E(e.label) + '</button>').join(' ') +
        '</div>'
      : '';

    body.innerHTML =
      '<div class="lbl interp">Attributed public-domain commentary (interpretation, not Scripture).</div>' +
      entStrip +
      items.map(it => {
        const span = it.start_osis === it.end_osis ? it.start_osis : (it.start_osis + '–' + it.end_osis);
        return '<article class="note br-comm-card">' +
          '<div class="br-card-head"><b>' + E(it.name || it.author || it.source_id) + '</b>' +
          ' <span class="dim">' + E(span) + '</span><span class="sp"></span>' +
          sourceChipHtml(it.source_id, it.license || 'Public Domain') + '</div>' +
          '<div class="br-comm-text">' + E(it.text) + (it.truncated ? '…' : '') + '</div>' +
          (it.attribution ? '<div class="dim br-card-attr">' + E(it.attribution) + '</div>' : '') +
          '</article>';
      }).join('');
  }

  function openCommentaryTab(osis, book, chapter) {
    if (window.BEApp && window.BEApp.state) {
      window.BEApp.state.tab = 'comm-panel';
      window.BEApp.showTab();
    } else {
      const btn = $('#side-tab-comm');
      if (btn) btn.click();
    }
    loadCommentary(osis, book, chapter);
  }

  // ---- Bridge 2: Cross-reference source & method chips ----
  const REL_LABELS = {
    quotes: 'Quotation',
    fulfills: 'Fulfilment',
    parallel_to: 'Parallel',
    alludes_to: 'Allusion',
  };

  function decorateXrefs(data) {
    ST.lastXrefData = data;
    const bar = $('#xref-method-chips');
    const body = $('#xref-body');
    if (!bar || !body || !data) return;

    const ob = data.items || [];
    const cur = data.curated || [];
    const counts = { all: ob.length + cur.length, openbible: ob.length, quotes: 0, fulfills: 0, parallel_to: 0, alludes_to: 0 };
    for (const c of cur) if (counts[c.rel] !== undefined) counts[c.rel]++;

    const opts = [
      ['all', 'All (' + counts.all + ')'],
      ['openbible', 'OpenBible (' + counts.openbible + ')'],
      ['quotes', 'Quotations (' + counts.quotes + ')'],
      ['fulfills', 'Fulfilments (' + counts.fulfills + ')'],
      ['parallel_to', 'Parallels (' + counts.parallel_to + ')'],
      ['alludes_to', 'Allusions (' + counts.alludes_to + ')'],
    ];
    bar.innerHTML = opts
      .filter(([k]) => k === 'all' || k === 'openbible' || counts[k] > 0)
      .map(([k, lab]) => '<button type="button" class="br-filter-chip' + (ST.xrefFilter === k ? ' on' : '') + '" data-xref-f="' + k + '">' + E(lab) + '</button>')
      .join('') + ' ' + sourceChipHtml(data.source_id || 'src:openbible-xref', 'voted');

    renderFilteredXrefs();
  }

  function renderFilteredXrefs() {
    const data = ST.lastXrefData;
    const body = $('#xref-body');
    if (!data || !body) return;
    const f = ST.xrefFilter || 'all';
    const cur = (data.curated || []).filter(c => f === 'all' || f === c.rel);
    const showOb = f === 'all' || f === 'openbible';

    // Remove any previous curated container injected by bridges.js
    body.querySelectorAll('.br-curated-wrap').forEach(n => n.remove());
    // Toggle OpenBible items visibility cleanly
    body.querySelectorAll('.xref, .note.xref, .xr').forEach(n => { n.hidden = !showOb; });

    if (cur.length) {
      const wrap = document.createElement('div');
      wrap.className = 'br-curated-wrap';
      wrap.innerHTML = '<div class="dim br-subhead">Curated ontology links (attributed interpretation)</div>' +
        cur.map(c =>
          '<div class="note br-cur-xref">' +
          '<div class="br-card-head"><span class="br-method-pill">' + E(REL_LABELS[c.rel] || c.rel) + '</span> ' +
          '<a href="#" class="cite" data-ref="' + E(c.ref) + '">' + E(c.ref) + '</a><span class="sp"></span>' +
          sourceChipHtml(c.source_id || 'src:grok-extract', c.method || c.rel) + '</div>' +
          (c.text ? '<div class="dim">' + E(c.text.slice(0, 220)) + '</div>' : '') +
          (c.note ? '<div class="dim">' + E(c.note) + '</div>' : '') +
          '</div>'
        ).join('');
      body.prepend(wrap);
    }
  }

  function attachVizSourceChip(container, sourceId, method) {
    if (!container || container.querySelector('.br-src-chip')) return;
    const span = document.createElement('span');
    span.className = 'br-viz-src';
    span.innerHTML = sourceChipHtml(sourceId, method);
    container.appendChild(span);
  }

  // ---- Bridge 7: Entity summary popover in Reader and commentary ----
  function ensurePopover() {
    if (ST.popEl) return ST.popEl;
    const d = document.createElement('div');
    d.id = 'br-summary-pop';
    d.className = 'br-pop';
    d.setAttribute('role', 'dialog');
    d.setAttribute('aria-label', 'Entity summary');
    d.hidden = true;
    document.body.appendChild(d);
    ST.popEl = d;
    document.addEventListener('keydown', ev => { if (ev.key === 'Escape' && !d.hidden) d.hidden = true; });
    document.addEventListener('click', ev => {
      if (d.hidden) return;
      if (d.contains(ev.target) || ev.target.closest('.br-ent-chip')) return;
      d.hidden = true;
    });
    return d;
  }

  async function openEntitySummaryPopover(entId, entLabel, anchorEl) {
    const pop = ensurePopover();
    pop.hidden = false;
    pop.innerHTML = '<div class="br-pop-head"><b>' + E(entLabel || entId) + '</b><span class="sp"></span><button type="button" id="br-pop-close" aria-label="Close">✕</button></div><div class="br-pop-body"><p class="wait">Loading summary…</p></div>';
    positionPopover(pop, anchorEl);
    const closeBtn = pop.querySelector('#br-pop-close');
    if (closeBtn) closeBtn.onclick = () => { pop.hidden = true; };

    const d = await J('api/ref/summary?id=' + encodeURIComponent(entId));
    const body = pop.querySelector('.br-pop-body');
    if (!body) return;
    const sum = d && (d.summary || d);
    const text = (sum && sum.text) ? sum.text : 'No grounded reference summary is stored for this entry yet.';
    const meaning = (sum && sum.meaning) ? '<div class="dim"><b>Meaning:</b> ' + E(sum.meaning) + '</div>' : '';
    const caveat = (sum && sum.caveat) ? '<div class="dim">' + E(sum.caveat) + '</div>' : '';
    body.innerHTML =
      meaning +
      '<p class="br-pop-text">' + E(text) + '</p>' +
      caveat +
      '<div class="br-pop-actions">' +
      '<button type="button" class="br-act-btn" id="br-pop-card">Open Entity Card</button>' +
      '<button type="button" class="br-act-btn" id="br-pop-ref">Open Reference Panel</button>' +
      '</div>';

    const cardBtn = body.querySelector('#br-pop-card');
    if (cardBtn) cardBtn.onclick = async () => {
      pop.hidden = true;
      if (window.BEApp && window.BEApp.api && window.BEApp.showEntity) {
        const o = await window.BEApp.api('ontology/object?id=' + encodeURIComponent(entId));
        if (o && o.object) window.BEApp.showEntity(o);
      }
    };
    const refBtn = body.querySelector('#br-pop-ref');
    if (refBtn) refBtn.onclick = () => {
      pop.hidden = true;
      if (window.BERef && window.BERef.open) {
        window.BERef.open({ id: entId, name: entLabel });
      } else {
        const rb = $('#ref-btn');
        if (rb) rb.click();
      }
    };
  }

  function positionPopover(pop, anchorEl) {
    const r = anchorEl ? anchorEl.getBoundingClientRect() : { left: 260, bottom: 140, top: 120 };
    const top = Math.min(window.innerHeight - 240, Math.max(48, r.bottom + 8));
    const left = Math.min(window.innerWidth - 360, Math.max(16, r.left));
    pop.style.top = top + 'px';
    pop.style.left = left + 'px';
  }

  function updateReaderEntitiesStrip(entitiesObj) {
    const bar = $('#br-reader-ents');
    const flat = [];
    if (entitiesObj && typeof entitiesObj === 'object') {
      for (const k of ['person', 'place', 'event', 'group', 'theme', 'prophecy', 'covenant', 'divine']) {
        for (const it of (entitiesObj[k] || [])) flat.push(it);
      }
    }
    ST.lastPassageEnts = flat;
    if (!bar) return;
    if (!flat.length) { bar.hidden = true; bar.innerHTML = ''; return; }
    bar.hidden = false;
    const shown = flat.slice(0, 6);
    const more = flat.length - shown.length;
    bar.innerHTML = '<span class="dim">Passage entities:</span> ' +
      shown.map(e => '<button type="button" class="br-ent-chip" data-ent-id="' + E(e.id) + '" data-ent-label="' + E(e.label) + '" title="Show grounded entity summary">' + E(e.label) + '</button>').join(' ') +
      (more > 0 ? ' <button type="button" class="br-ent-more" id="br-ents-more">+' + more + ' more</button>' : '');
    const mBtn = bar.querySelector('#br-ents-more');
    if (mBtn) mBtn.onclick = () => {
      if (window.BEApp && window.BEApp.state) { window.BEApp.state.tab = 'ents-panel'; window.BEApp.showTab(); }
    };
  }

  // ---- Bridge 4: Book intro & media icons on the book header ----
  function updateBookHeaderButtons(bookObj) {
    const introBtn = $('#br-book-intro-btn');
    const mediaBtn = $('#br-book-media-btn');
    if (!bookObj) return;
    if (introBtn) {
      introBtn.dataset.book = bookObj.osis;
      introBtn.dataset.name = bookObj.name;
      introBtn.title = 'Open book introduction for ' + bookObj.name;
      introBtn.hidden = false;
    }
    if (mediaBtn) {
      mediaBtn.dataset.book = bookObj.osis;
      mediaBtn.dataset.name = bookObj.name;
      mediaBtn.title = 'Browse maps, charts, and media for ' + bookObj.name;
      mediaBtn.hidden = false;
    }
    // br-follow-book: a book card in the Reference panel follows the book being read (it stayed on the start-up book, John, after moving to Genesis).
    try {
      const rp = document.getElementById('ref-panel'); const st = window.BERef && BERef.state && BERef.state();
      const cid = st && st.card && st.card.id;
      if (rp && !rp.hidden && !rp.classList.contains('hosted') && cid && /^book:/.test(cid) && cid !== 'book:' + bookObj.osis) BERef.open({ id: 'book:' + bookObj.osis, name: bookObj.name });
    } catch (e) { console.error(e); }
  }

  async function openBookIntro(bookOsis, bookName) {
    const r = await J('api/articles?book=' + encodeURIComponent(bookOsis));
    if (r && r.available && r.items && r.items.length) {
      const intro = r.items.find(a => a.book === bookOsis && a.kind === 'book_introduction') || r.items.find(a => a.book === bookOsis);
      if (intro && window.BEApp && window.BEApp.openArticle) {
        window.BEApp.openArticle(intro.id);
        return;
      }
    }
    // Fallback: switch to Articles tab or open Reference panel for the book
    if (window.BEApp && window.BEApp.state && window.BEApp.state.meta && window.BEApp.state.meta.esv_local) {
      window.BEApp.state.tab = 'art-panel';
      window.BEApp.showTab();
    } else if (window.BERef && window.BERef.open) {
      window.BERef.open({ id: 'book:' + bookOsis, name: bookName || bookOsis });
    }
  }

  function openBookMedia(bookName) {
    if (window.BEApp && window.BEApp.openGallery) {
      window.BEApp.openGallery(bookName || '');
    } else {
      const gb = $('#gallery-btn');
      if (gb) gb.click();
    }
  }

  // ---- Bridge 6: Timeline marker on Reader verses ----
  async function decorateReaderTimeline(bookOsis, chapter) {
    if (!bookOsis || !chapter) return;
    const d = await J('api/timeline/passage?book=' + encodeURIComponent(bookOsis) + '&chapter=' + encodeURIComponent(String(chapter)));
    const map = (d && d.events_by_osis) || {};
    document.querySelectorAll('#reader-body tr[data-o]').forEach(tr => {
      const osis = tr.dataset.o;
      const evs = map[osis];
      if (!evs || !evs.length) return;
      const td = tr.querySelector('td.vn');
      if (!td || td.querySelector('.br-tl-pill')) return;
      const first = evs[0];
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'br-tl-pill';
      b.dataset.evId = first.id;
      b.title = 'Timeline event: ' + first.label + (evs.length > 1 ? ' (+' + (evs.length - 1) + ' more)' : '') + ' — click to open Timeline';
      b.textContent = '⏱' + (evs.length > 1 ? ' ' + evs.length : '');
      b.onclick = ev => {
        ev.stopPropagation();
        if (window.BETimelineOpen) {
          window.BETimelineOpen(first.id);
        } else {
          const tb = $('#tl-btn');
          if (tb) tb.click();
        }
      };
      td.appendChild(b);
    });
  }

  // ---- Bridge 8: Media thumbnail pill on the active verse ----
  async function updateActiveVerseMedia(osis) {
    const pill = $('#br-verse-media-pill');
    if (!pill) return;
    if (!osis) { pill.hidden = true; return; }
    const d = await J('api/media?ref=' + encodeURIComponent(osis));
    const items = (d && d.items) || [];
    ST.mediaItems = items;
    if (!items.length) { pill.hidden = true; return; }
    const first = items[0];
    pill.hidden = false;
    pill.dataset.mediaId = first.id || '';
    pill.title = 'Open media for ' + osis + ': ' + (first.title || first.kind || 'Study media');
    pill.innerHTML = '🗺 Media (' + items.length + ')';
  }

  // ---- Bridge 5: Commentary link on map journey stops ----
  function decorateMapDrawer(container, anchorRef, placeLabel) {
    if (!container) return;
    let bar = container.querySelector('.br-map-comm-bar');
    if (!bar) {
      bar = document.createElement('div');
      bar.className = 'br-map-comm-bar';
      container.prepend(bar);
    }
    const refStr = anchorRef || '';
    bar.innerHTML =
      '<button type="button" id="br-journey-comm-btn" class="br-act-btn" data-ref="' + E(refStr) + '" title="Open Reader & Commentary side tab for this map location or journey stop">Commentary &amp; Cross-Refs' + (placeLabel ? ' (' + E(placeLabel) + ')' : '') + '</button>';
    const btn = bar.querySelector('#br-journey-comm-btn');
    if (btn) btn.onclick = () => {
      const r = btn.dataset.ref;
      if (window.BEMap && window.BEMap.close) window.BEMap.close();
      if (r && window.BEApp && window.BEApp.go) {
        window.BEApp.go(r);
        setTimeout(() => openCommentaryTab(r, r.split('.')[0], parseInt(r.split('.')[1] || '1', 10)), 350);
      } else {
        openCommentaryTab(ST.commOsis, ST.commBook, ST.commChapter);
      }
    };
  }

  // ---- Wire static buttons & delegated handlers once DOM is ready ----
  function init() {
    const scopeSel = $('#comm-scope-sel');
    if (scopeSel) {
      scopeSel.onchange = () => {
        ST.commScope = scopeSel.value || 'verse';
        loadCommentary(ST.commOsis, ST.commBook, ST.commChapter);
      };
    }
    const commChips = $('#comm-src-chips');
    if (commChips) {
      commChips.onclick = ev => {
        const b = ev.target.closest('button[data-comm-src]');
        if (!b) return;
        ST.commSource = b.dataset.commSrc || '';
        loadCommentary(ST.commOsis, ST.commBook, ST.commChapter);
      };
    }
    const xrefChips = $('#xref-method-chips');
    if (xrefChips) {
      xrefChips.onclick = ev => {
        const b = ev.target.closest('button[data-xref-f]');
        if (!b) return;
        ST.xrefFilter = b.dataset.xrefF || 'all';
        xrefChips.querySelectorAll('button[data-xref-f]').forEach(x => x.classList.toggle('on', x.dataset.xrefF === ST.xrefFilter));
        renderFilteredXrefs();
      };
    }
    const introBtn = $('#br-book-intro-btn');
    if (introBtn) introBtn.onclick = () => { const pb = window.BEApp && BEApp.state && BEApp.state.passage && BEApp.state.passage.book; openBookIntro((pb && pb.osis) || introBtn.dataset.book || ST.commBook, (pb && pb.name) || introBtn.dataset.name || ''); };
    const mediaBtn = $('#br-book-media-btn');
    if (mediaBtn) mediaBtn.onclick = () => openBookMedia(mediaBtn.dataset.name || ST.commBook);
    const verseMediaPill = $('#br-verse-media-pill');
    if (verseMediaPill) {
      verseMediaPill.onclick = () => {
        if (ST.mediaItems.length && window.BEApp && window.BEApp.openMedia) {
          window.BEApp.openMedia(ST.mediaItems[0]);
        } else if (window.BEApp && window.BEApp.state) {
          window.BEApp.state.tab = 'media-panel';
          window.BEApp.showTab();
        }
      };
    }

    // Delegated clicks for source chips & entity summary chips across the entire app
    document.addEventListener('click', ev => {
      const sc = ev.target.closest('.br-src-chip');
      if (sc) {
        ev.preventDefault();
        ev.stopPropagation();
        openSourceById(sc.dataset.src || '');
        return;
      }
      const ec = ev.target.closest('.br-ent-chip');
      if (ec) {
        ev.preventDefault();
        ev.stopPropagation();
        openEntitySummaryPopover(ec.dataset.entId || '', ec.dataset.entLabel || ec.textContent, ec);
      }
    });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();

  window.BEBridges = {
    sourceChipHtml,
    openSourceById,
    loadCommentary,
    openCommentaryTab,
    decorateXrefs,
    attachVizSourceChip,
    openEntitySummaryPopover,
    updateReaderEntitiesStrip,
    updateBookHeaderButtons,
    decorateReaderTimeline,
    updateActiveVerseMedia,
    decorateMapDrawer,
  };
})();
