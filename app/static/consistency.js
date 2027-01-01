/* BE-36: runtime consistency check. After the panels settle, and periodically while the page is idle, compare every panel that
   follows the open passage with the passage actually shown in the reader. Disagreements are flagged in the status bar and reported
   to the server log (logs/consistency.log). Also shows the result of the server's background data audit. Low cost: a few DOM reads. */
(function () {
  'use strict';
  const C = { last: '', issues: [], dataState: null, checkedAt: 0, runs: 0 };
  window.BEConsistency = C;
  const txt = s => { const e = document.querySelector(s); return e ? e.textContent.trim() : ''; };
  const chapOf = osis => { const p = String(osis || '').split('.'); return p.length >= 2 ? p[0] + '.' + p[1] : ''; };
  function osisOfLabel(lbl) {   // 'Hosea 9:1' -> 'Hos.9.1'
    const m = String(lbl || '').trim().match(/^(.+?) (\d+):(\d+)$/); if (!m) return '';
    const b = (S.books || []).find(x => x.name === m[1]); return b ? b.osis + '.' + m[2] + '.' + m[3] : '';
  }
  function readerChapter() {
    const rows = document.querySelectorAll('#reader-body tr[data-o]');
    if (!rows.length) return '';
    if (S.viewSearch) return '';   // search results are a list of verses, not one passage
    const chs = new Set([...rows].map(r => chapOf(r.dataset.o)));
    return chs.size === 1 ? [...chs][0] : 'multi';
  }
  C.check = function (path, confirmed) {
    const issues = [];
    try {
      const rc = readerChapter();
      if (!rc || rc === 'multi' || !S.passage) { C.issues = []; render(); return []; }
      const pv = (typeof panelVerse === 'function' && panelVerse()) || '';
      const add = (panel, shows, expected) => issues.push({ panel, shows: String(shows), expected: String(expected), ref: S.ref, sel: S.sel || '', path: path || '' });
      // verse-level panels: must describe the panel verse (selected verse if it is in the open passage, else the first verse shown)
      for (const [panel, sel] of [['Cross references', '#xref-title'], ['Study notes', '#notes-title'], ['Alternate language', '#words-title']]) {
        const t = txt(sel); if (!t || !pv) continue;
        if (panel === 'Study notes' && !(S.meta && S.meta.esv_local)) continue;
        const o = osisOfLabel(t);
        if (o !== pv) add(panel, t, label(pv));
      }
      if (S.wordsOsis && pv && S.wordsOsis !== pv) add('Alternate language (loaded verse)', S.wordsOsis, pv);
      if (pv && chapOf(pv) !== rc) add('Panel verse', pv, rc);
      // chapter-level panels
      const et = txt('#ents-title');
      if (et && S.meta && S.meta.ontology) {
        const first = document.querySelector('#reader-body tr[data-o]');
        const rows = [...document.querySelectorAll('#reader-body tr[data-o]')];
        const refChap = (() => { const o = osisOfLabel(et + ':1'); return o ? chapOf(o) : ''; })();
        if (first && refChap && refChap !== chapOf(first.dataset.o) && !(rows.length && et === S.ref && false)) add('People/places/events', et, S.ref);
      }
      if (S.pmediaRef && S.pmediaRef !== S.ref) add('Maps & media', S.pmediaRef, S.ref);
      const bk = rc.split('.')[0];
      if (S.artBook && S.meta && S.meta.esv_local && S.artBook !== bk) add('Articles', S.artBook, bk);
      // Ask context chip
      const chip = txt('#ctx-chip') || ([...document.querySelectorAll('.ctx-chip, #ask-ctx, [id*="ctx"]')].map(e => e.textContent.trim()).find(t => /^Context:/.test(t)) || '');
      const cm = chip.match(/^Context: (.+?)(?: \(|$)/);
      if (cm) {
        const o = osisOfLabel(cm[1]) || osisOfLabel(cm[1] + ':1');
        if (o && chapOf(o) !== rc) add('Ask context', cm[1], rc);
      }
      if (S.sel && !(S.passage.verses || []).some(v => v.osis === S.sel)) add('Selected verse', S.sel, rc);
    } catch (e) { /* never break the app */ }
    C.runs++; C.checkedAt = Date.now();
    const key = JSON.stringify(issues);
    // BE-36: panels load one after another, so a disagreement seen once may be a panel still loading.
    // Report it only if the same disagreement is still there on a second look 1.5 s later.
    if (issues.length && key !== C.last && !confirmed) {
      C.confirming = true;
      setTimeout(() => { C.confirming = false; const again = C.check((path || '') + ' (confirmed)', true); }, 1500);
      C.issues = issues; render(); return issues;
    }
    if (!issues.length) C.pendingKey = '';
    C.issues = issues;
    render();
    if (issues.length && key !== C.last) {
      try { fetch('api/consistency/runtime', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ issues }), credentials: 'same-origin', keepalive: true }).catch(() => {}); } catch (e) {}
    }
    C.last = issues.length ? key : '';
    return issues;
  };
  function render() {
    const el = document.getElementById('st-consistency'); if (!el) return;
    const d = C.dataState;
    const n = C.issues.length;
    let s = 'Checks: ';
    if (n) s += n + ' panel mismatch' + (n > 1 ? 'es' : '');
    else if (!d || d.state === 'pending') s += 'running…';
    else if (d.finding_summary) {   // BE-36: count only findings still open; reviewed (expected/verified/fixed) rows shown separately
      const f = d.finding_summary;
      // BE-50: say plainly whether anything still needs attention; reviewed source differences are shown as reviewed, not as open problems
      const reviewed = (f.classified_findings || 0);
      if (!f.open) s += 'OK' + (reviewed ? ' · ' + reviewed + ' reviewed source difference' + (reviewed === 1 ? '' : 's') : '');
      else {
        s += f.open_findings + ' open finding' + (f.open_findings === 1 ? '' : 's') + ' (' + f.open_errors + ' error row' + (f.open_errors === 1 ? '' : 's') + ', ' + f.open_warnings + ' warning row' + (f.open_warnings === 1 ? '' : 's') + ')';
        if (reviewed) s += ' · ' + reviewed + ' reviewed';
      }
      if (f.runtime_open) s += ', ' + f.runtime_open + ' panel mismatch' + (f.runtime_open === 1 ? '' : 'es') + ' open';
    }
    else if (d.state === 'ok') s += 'OK';
    else s += (d.errors ? d.errors + ' data error' + (d.errors === 1 ? '' : 's') : '') + (d.errors && d.warnings ? ', ' : '') + (d.warnings ? d.warnings + ' data warning' + (d.warnings === 1 ? '' : 's') : '') + (d.runtime_total ? (d.errors || d.warnings ? ', ' : '') + d.runtime_total + ' panel mismatches logged' : '');
    el.textContent = s;
    el.className = n || (d && d.finding_summary ? d.finding_summary.open_errors > 0 : d && d.state === 'error') ? 'chk bad' : (d && d.finding_summary ? d.finding_summary.open_warnings > 0 : d && d.state === 'warn') ? 'chk warn' : 'chk ok';   // BE-50: colour by open findings, not by reviewed rows
    const lines = [];
    if (n) lines.push('Panels that do not match the open passage:', ...C.issues.map(i => '  ' + i.panel + ' shows ' + i.shows + ', expected ' + i.expected));
    if (d && d.finding_summary) { const f = d.finding_summary; lines.push('Findings by status: ' + f.open_errors + ' open error rows, ' + f.open_warnings + ' open warning rows; classified: ' + f.classified_errors + ' error rows, ' + f.classified_warnings + ' warning rows, ' + f.classified_info + ' info rows' + (f.runtime_classified ? '; ' + f.runtime_classified + ' classified panel-mismatch reports' : '')); }
    if (d && d.problems) { lines.push('Data audit (' + (d.at || '') + ', ' + d.n_checks + ' checks, ' + d.seconds + ' s):'); d.problems.forEach(p => lines.push('  [' + p.severity + '] ' + p.id + ': ' + p.count + ' ' + p.check)); }
    if (d && d.runtime_recent && d.runtime_recent.length) { lines.push('Recent panel mismatches logged:'); d.runtime_recent.slice(-5).forEach(r => lines.push('  ' + r.at + ' ' + r.panel + ' showed ' + r.shows + ', expected ' + r.expected)); }
    lines.push('Details: logs/consistency.log. Click to re-check now.');
    el.title = lines.join('\n');
  }
  async function showFindings() {   // BE-36: classified findings and fix tickets from the private findings store
    let d; try { const r = await fetch('api/consistency/findings?group=error_class', { credentials: 'same-origin' }); d = await r.json(); } catch (e) { return; }
    const dr = document.getElementById('drawer'); if (!dr || !d || d.error) return;
    const esc = x => String(x == null ? '' : x).replace(/[&<>"]/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[ch]));
    const tc = d.ticket_counts || {};
    let h = '<p class="dim">Classified findings and fix tickets, stored in the private findings store. Tickets: ' + esc(Object.keys(tc).map(k => tc[k] + ' ' + k).join(', ') || 'none') + '</p>';
    h += '<h4>By class</h4><table class="wd"><tr><th>Class</th><th>Findings</th><th>Rows</th><th>Open</th></tr>' + (d.groups || []).map(g => '<tr><td>' + esc(g.key) + '</td><td>' + g.findings + '</td><td>' + g.rows + '</td><td>' + g.open + '</td></tr>').join('') + '</table>';
    h += '<h4>Findings</h4><table class="wd"><tr><th>Check</th><th>Class</th><th>Severity</th><th>Rows</th><th>Status</th><th>Ticket</th></tr>' + (d.findings || []).map(f => '<tr title="' + esc((f.cause || '') + ' | ' + (f.source || '') + ' | ' + (f.object_type || '')) + '"><td>' + esc(f.id) + '</td><td>' + esc(f.error_class) + '</td><td>' + esc(f.severity) + '</td><td>' + f.count + '</td><td>' + esc(f.status) + '</td><td>' + esc((f.ticket_id || '') + ' ' + (f.ticket_status || '')) + '</td></tr>').join('') + '</table>';
    h += '<h4>Tickets</h4>' + (d.tickets || []).map(t => '<div class="note"><b>' + esc(t.id) + '</b> ' + esc(t.title) + ' <span class="dim">[' + esc(t.status) + ']</span>' + (t.proposed_fix ? '<div>Fix: ' + esc(t.proposed_fix) + '</div>' : '') + (t.verification ? '<div class="dim">Verification: ' + esc(t.verification) + '</div>' : '') + '</div>').join('');
    dr.hidden = false; dr.classList.add('wide'); document.getElementById('drawer-title').textContent = 'Data checks: findings and tickets';
    document.getElementById('drawer-body').innerHTML = h;
  }
  C.showFindings = showFindings;
  async function loadData() {
    try { const r = await fetch('api/consistency', { credentials: 'same-origin' }); if (r.ok) C.dataState = await r.json(); } catch (e) {}
    render();
  }
  function schedule(path, delay) { clearTimeout(C.t); C.t = setTimeout(() => C.check(path), delay || 1200); }
  function start() {
    const st = document.getElementById('status'); if (!st || document.getElementById('st-consistency')) return;
    const el = document.createElement('span'); el.id = 'st-consistency'; el.className = 'chk'; el.style.cssText = 'margin-left:var(--space-2);cursor:pointer';
    el.onclick = () => { C.check('manual'); loadData(); showFindings(); };
    const src = document.getElementById('sources-link'); st.insertBefore(el, src || null);
    const style = document.createElement('style'); style.textContent = '#st-consistency.bad{color:var(--bad);font-weight:bold}#st-consistency.warn{color:var(--warn)}#st-consistency.ok{color:var(--ok)}'; document.head.appendChild(style);
    // after navigation settles: any click/submit/change may navigate; check once things are quiet
    document.addEventListener('click', () => schedule('click'), true);
    document.addEventListener('change', () => schedule('change'), true);
    document.addEventListener('submit', () => schedule('submit'), true);
    window.addEventListener('hashchange', () => schedule('hash'));
    // idle periodic check (every 20 s, only when the tab is visible)
    setInterval(() => { if (document.visibilityState === 'visible') C.check('idle'); }, 20000);
    setInterval(() => { if (document.visibilityState === 'visible') loadData(); }, 60000);
    setTimeout(() => { loadData(); schedule('load', 1500); }, 2500);
    setTimeout(loadData, 12000);   // the first data audit finishes a few seconds after the server starts
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
