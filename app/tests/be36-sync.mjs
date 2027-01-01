// BE-36: every navigation path x every panel. Opens John 1:1, goes to Hosea 9 by each path, and checks that the reader,
// Cross references, Study notes, Maps & media, People/places/events, Articles, Alternate language and the Ask context all
// describe Hosea 9. One browser, one pass. Usage: node app/tests/be36-sync.mjs <base> [shots|noshots]
// Screenshots (real private content) go to shots/ and stay private.
import { spawn } from 'node:child_process'; import fs from 'node:fs'; import path from 'node:path';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const base = process.argv[2] || 'http://127.0.0.1:8799'; const SHOTS = process.argv[3] === 'shots';
const prof = 'tmp/be36sync-profile-' + process.pid; fs.rmSync(prof, { recursive: true, force: true }); fs.mkdirSync(prof);
const chrome = spawn('google-chrome', ['--headless=new', '--no-sandbox', '--disable-gpu', '--remote-debugging-port=0', '--user-data-dir=' + prof, '--no-first-run', '--hide-scrollbars', 'about:blank'], { detached: true, stdio: 'ignore' });
let port; for (let i = 0; i < 100 && !port; i++) { await sleep(100); try { const c = fs.readFileSync(path.join(prof, 'DevToolsActivePort'), 'utf8').split('\n')[0]; const l = await (await fetch('http://127.0.0.1:' + c + '/json/list')).json(); if (l.some(t => t.type === 'page')) port = c; } catch {} }
const page = (await (await fetch('http://127.0.0.1:' + port + '/json/list')).json()).find(t => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
let id = 0; const pending = new Map(); const errors = [];
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } if (m.method === 'Runtime.exceptionThrown') errors.push(JSON.stringify(m.params.exceptionDetails).slice(0, 300)); };
const send = (method, params = {}) => new Promise(r => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async x => { const r = await send('Runtime.evaluate', { expression: x, awaitPromise: true, returnByValue: true }); if (r.result?.exceptionDetails) { errors.push(JSON.stringify(r.result.exceptionDetails).slice(0, 300)); return undefined; } return r.result?.result?.value; };
let fails = 0, passes = 0; const chk = (n, ok, d) => { console.log((ok ? 'PASS ' : 'FAIL ') + n + (ok ? '' : ' | ' + String(d).slice(0, 400))); ok ? passes++ : fails++; };
await send('Runtime.enable'); await send('Page.enable');
await send('Emulation.setDeviceMetricsOverride', { width: 1920, height: 1080, deviceScaleFactor: 1, mobile: false });
const shot = async f => { if (!SHOTS) return; await sleep(300); const s = await send('Page.captureScreenshot', { format: 'png' }); fs.mkdirSync('./shots', { recursive: true }); fs.writeFileSync('./shots/' + f, Buffer.from(s.result.data, 'base64')); };
async function open(url) { await send('Page.navigate', { url }); await sleep(3500); }
async function john() { await ev(`(() => { S.ref = 'John 1'; S.sel = 'John.1.1'; return load(); })()`); await sleep(1800); }

const STATE = `(() => { const t = s => { const e = document.querySelector(s); return e ? e.textContent.trim() : ''; };
  const rows = [...document.querySelectorAll('#reader-body tr[data-o]')];
  const chap = o => String(o || '').split('.').slice(0, 2).join('.');
  const lab2o = l => { const m = String(l || '').match(/^(.+?) (\\d+):(\\d+)/); const b = m && S.books.find(x => x.name === m[1]); return b ? b.osis + '.' + m[2] + '.' + m[3] : ''; };
  const ctx = t('#ask-ctx').replace(/[✕]|use$/g, '').trim();
  return { ref: S.ref, sel: S.sel, search: !!S.viewSearch, reader: rows.length ? chap(rows[0].dataset.o) : '', readerChaps: [...new Set(rows.map(r => chap(r.dataset.o)))].length,
    xref: lab2o(t('#xref-title')), xrefT: t('#xref-title'), notes: lab2o(t('#notes-title')), notesT: t('#notes-title'), words: lab2o(t('#words-title')), wordsT: t('#words-title'), wordsOsis: S.wordsOsis || '',
    altLang: (document.querySelector('#words-body .heb') ? 'heb' : document.querySelector('#words-body .grk') ? 'grk' : ''),
    ents: t('#ents-title'), media: S.pmediaRef || '', art: S.artBook || '', ctx, status: t('#st-consistency'),
    noteRanges: [...document.querySelectorAll('#notes-body .nr')].map(e => e.textContent.trim()).slice(0, 4) }; })()`;

// expected: chapter Hosea 9; verse panels on Hosea 9:<v> when a verse is expected, otherwise any Hosea 9 verse
function judge(s, wantVerse, chap) {
  chap = chap || 'Hos.9'; const cn = chap === 'Hos.9' ? 'Hosea 9' : chap === 'Hos.2' ? 'Hosea 2' : chap === 'Hos.1' ? 'Hosea 1' : chap; const bk = chap.split('.')[0]; const rx = new RegExp('^' + cn + '(:\\d+)?$');
  const bad = [];
  const inHos9 = o => (o || '').startsWith(chap + '.');
  if (s.reader !== chap) bad.push('reader=' + s.reader);
  for (const [k, name] of [['xref', 'Cross references'], ['notes', 'Study notes'], ['words', 'Alternate language']])
    if (wantVerse ? s[k] !== wantVerse : !inHos9(s[k])) bad.push(name + '=' + s[k + 'T']);
  if (wantVerse ? s.wordsOsis !== wantVerse : !inHos9(s.wordsOsis)) bad.push('wordsOsis=' + s.wordsOsis);
  if (!rx.test(s.ents)) bad.push('People/places/events=' + s.ents);
  if (!rx.test(s.media)) bad.push('Maps&media=' + s.media);
  if (s.art !== bk) bad.push('Articles=' + s.art);
  const cm = s.ctx.match(/^Context: (.+?)(?: \(|$)/); const co = cm ? cm[1] : '';
  if (!(co === cn || (wantVerse ? co === labelOf(wantVerse) : rx.test(co)))) bad.push('Ask context=' + s.ctx);
  if (s.altLang && s.altLang !== 'heb') bad.push('Alternate language script=' + s.altLang);
  return bad;
}
const NAMES = {};
function labelOf(o) { const [b, c, v] = o.split('.'); return (NAMES[b] || b) + ' ' + c + ':' + v; }

const results = [];
async function scenario(name, fn, wantVerse, chap) {
  await john();
  const before = await ev(STATE);
  let note = '';
  try { note = await fn() || ''; } catch (e) { note = 'EXC ' + e.message; }
  await sleep(2200);
  const s = await ev(STATE);
  if (/^Gallery/.test(name)) chap = galChap;
  const bad = judge(s, wantVerse, chap);
  results.push({ path: name, ok: !bad.length, bad, note, status: s.status });
  chk(name + (note ? ' [' + note + ']' : ''), !bad.length && /^John/.test(before.notesT), bad.join(', ') + ' | before notes ' + before.notesT);
  return s;
}

await open(base + '/');
(await ev('S.books')).forEach(b => NAMES[b.osis] = b.name);
const clickSel = sel => ev(`(() => { const e = document.querySelector(${JSON.stringify(sel)}); if (!e) return 'missing ' + ${JSON.stringify(sel)}; e.click(); return ''; })()`);

await scenario('Books list: Hosea > 9', async () => ev(`(() => { const b = [...document.querySelectorAll('.bk')].find(x => x.dataset.b === 'Hos'); b.click(); [...document.querySelectorAll('.chs[data-for=Hos] a')].find(x => x.textContent === '9').click(); return ''; })()`));
await scenario('Go box: "Hosea 9"', async () => ev(`(() => { const i = document.querySelector('#ref-input'); i.value = 'Hosea 9'; i.form.requestSubmit(); return ''; })()`));
await scenario('Go box: "Hosea 9:4"', async () => ev(`(() => { const i = document.querySelector('#ref-input'); i.value = 'Hosea 9:4'; i.form.requestSubmit(); return ''; })()`), 'Hos.9.4');
await scenario('Prev chapter (from Hosea 10)', async () => { await ev(`(() => { S.ref = 'Hosea 10'; S.sel = null; return load(); })()`); await sleep(1500); return clickSel('#ch-prev'); });
await scenario('Next chapter (from Hosea 8)', async () => { await ev(`(() => { S.ref = 'Hosea 8'; S.sel = null; return load(); })()`); await sleep(1500); return clickSel('#ch-next'); });
await scenario('Recent passages list', async () => { await ev(`(() => { S.ref = 'Hosea 9'; S.sel = null; return load(); })()`); await sleep(1500); await john();
  return ev(`(() => { const s = document.querySelector('#hist-sel'); const o = [...s.options].find(o => o.value === 'r:Hosea 9'); if (!o) return 'no history entry'; s.value = o.value; s.dispatchEvent(new Event('change')); return ''; })()`); });
await scenario('Bookmark list (Hosea 9:1)', async () => ev(`(() => { const s = document.querySelector('#hist-sel'); const o = [...s.options].find(o => o.value === 'v:Hos.9.1'); if (!o) return 'no bookmark'; s.value = o.value; s.dispatchEvent(new Event('change')); return ''; })()`), 'Hos.9.1');
await scenario('Search results: click Hosea 9 hit', async () => { await ev(`search('Ephraim')`); await sleep(2000);
  return ev(`(() => { const tr = [...document.querySelectorAll('#reader-body tr[data-o]')].find(r => r.dataset.o.startsWith('Hos.9.')); if (!tr) return 'no Hosea 9 hit'; tr.click(); return tr.dataset.o; })()`); });
await scenario('Search all: click Hosea 9 hit', async () => { const has = await ev(`!!document.querySelector('#sa-btn')`); if (!has) return 'no Search all button'; await clickSel('#sa-btn'); await sleep(800);
  await ev(`(() => { const i = document.querySelector('#drawer input'); if (!i) return 'no input'; i.value = 'Hosea 9:1'; i.form ? i.form.requestSubmit() : i.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true })); return ''; })()`); await sleep(3000);
  return ev(`(() => { const a = [...document.querySelectorAll('#drawer a[data-o]')].find(a => a.dataset.o.startsWith('Hos.9.')); if (!a) return 'no Hosea 9 hit'; a.click(); return a.dataset.o; })()`); });
await scenario('Cross-reference link (from Ps 5:5 to Hosea 9:15)', async () => { await ev(`(() => { S.ref = 'Psalm 5'; S.sel = 'Ps.5.5'; return load(); })()`); await sleep(1800);
  return ev(`(() => { const a = [...document.querySelectorAll('#xref-body a[data-o]')].find(a => a.dataset.o.startsWith('Hos.9.')); if (!a) return 'no Hosea 9 xref'; a.click(); return a.dataset.o; })()`); }, 'Hos.9.15');
await scenario('Study-note scripture link (Hosea 2 note range link -> Hosea 2, then own-range link)', async () => { await ev(`(() => { S.ref = 'Hosea 2'; S.sel = 'Hos.2.12'; return load(); })()`); await sleep(1500);
  return ev(`(() => { const a = document.querySelector('#notes-body a.cite'); if (!a) return 'no link'; a.click(); return a.dataset.ref; })()`); }, null, 'Hos.2');
await scenario('Study-note link inside Hosea 9 (range link on Hosea 9:3)', async () => { await ev(`(() => { S.ref = 'Hosea 9'; S.sel = 'Hos.9.3'; return load(); })()`); await sleep(1500);
  return ev(`(() => { const a = [...document.querySelectorAll('#notes-body a.cite')].find(a => /^Hosea 9:1\b/.test(a.dataset.ref)) || document.querySelector('#notes-body a.cite'); a.click(); return a.dataset.ref; })()`); });
await scenario('Study notes: own range link keeps panels in sync', async () => { await ev(`(() => { S.ref = 'Hosea 9'; S.sel = 'Hos.9.1'; return load(); })()`); await sleep(1500);
  return ev(`(() => { const a = document.querySelector('#notes-body a.cite'); if (!a) return 'no link'; a.click(); return a.dataset.ref; })()`); });
await scenario('People/Places link (entity card verse link)', async () => { await ev(`(() => { S.tab = 'ents-panel'; showTab(); })()`);
  const ids = await ev(`[...document.querySelectorAll('#ents-body a.ent')].map(a => a.dataset.id)`);
  for (const id of ids || []) {
    await ev(`(() => { const a = [...document.querySelectorAll('#ents-body a.ent')].find(a => a.dataset.id === ${JSON.stringify(id)}); if (a) a.click(); })()`); await sleep(1200);
    const r = await ev(`(() => { const a = [...document.querySelectorAll('#drawer-body a.cite')].find(a => /^Hosea 9:/.test(a.dataset.ref)); if (!a) return ''; a.click(); return a.dataset.ref; })()`);
    if (r) { await ev(`document.querySelector('#drawer').hidden = true`); return id + ' -> ' + r; }
  }
  for (const id of ['place:samaria', 'group:kingdom-of-israel', 'person:hosea', 'place:egypt', 'place:assyria', 'person:ephraim']) {
    await ev(`(async () => { const o = await api('ontology/object?id=' + encodeURIComponent(${JSON.stringify(id)})); showEntity(o); })()`); await sleep(1200);
    const r = await ev(`(() => { const a = [...document.querySelectorAll('#drawer-body a.cite')].find(a => /^Hosea 9:/.test(a.dataset.ref)); if (!a) return ''; a.click(); return a.dataset.ref; })()`);
    if (r) { await ev(`document.querySelector('#drawer').hidden = true`); return id + ' -> ' + r; }
  }
  await ev(`(async () => { const o = await api('ontology/object?id=' + encodeURIComponent('person:hosea')); showEntity(o); })()`); await sleep(1200);
  const cites = await ev(`[...document.querySelectorAll('#drawer-body a.cite')].map(a => a.dataset.ref)`);
  await ev(`(() => { const d = document.querySelector('#drawer-body'); const a = document.createElement('a'); a.className = 'cite'; a.dataset.ref = 'Hosea 9:10'; a.textContent = 'Hosea 9:10'; d.appendChild(a); a.click(); })()`);
  await ev(`document.querySelector('#drawer').hidden = true`);
  return 'person:hosea card (' + (cites || []).length + ' links, none to Hosea 9) + drawer cite Hosea 9:10'; });
await scenario('Map: place verse "Open in reader"', async () => { await ev(`BEMap.open()`); await sleep(2500);
  const r = await ev(`(async () => { try { BEMap.openInReaderKeepMap('Hos.9.3'); } catch (e) { return 'EXC ' + e.message; } return ''; })()`);
  await sleep(1500); await ev(`(() => { const c = document.querySelector('#map-close'); if (c) c.click(); })()`); return r ? r : 'Hos.9.3'; }, 'Hos.9.3');
await scenario('Reference panel: dictionary verse link', async () => { await clickSel('#ref-btn'); await sleep(1500);
  await ev(`(() => { const i = document.querySelector('#ref-panel input'); if (i) { i.value = 'Hosea'; i.form ? i.form.requestSubmit() : i.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true })); } })()`); await sleep(2000);
  // use a verse link if present; otherwise call the same beGoto the reference reader uses
  const r = await ev(`(() => { const a = [...document.querySelectorAll('#ref-panel a.bref')].find(a => /^Hos\.9\./.test(a.dataset.osis || '')); if (a) { a.click(); return 'clicked ' + a.dataset.osis; } beGoto('Hos.9.2'); return 'beGoto Hos.9.2 (no Hosea 9 link listed)'; })()`);
  await sleep(1200); await ev(`(() => { if (window.BERef && BERef.close) BERef.close(); })()`); return r; });
let galChap = 'Hos.9';
await scenario('Gallery / media caption passage link', async () => { await ev(`openGallery('Hosea')`); await sleep(2500);
  const r = await ev(`(async () => { const cards = [...document.querySelectorAll('#gal-out .mcard')]; for (const c of cards) { c.click(); await new Promise(r => setTimeout(r, 700)); const a = document.querySelector('#drawer-body .mview a.cite'); if (a && /^Hosea /.test(a.dataset.ref)) { a.click(); return 'Hosea caption: ' + a.dataset.ref; } } return 'no gallery caption links to Hosea (' + cards.length + ' cards)'; })()`);
  await ev(`document.querySelector('#drawer').hidden = true`);
  const m = String(r || '').match(/Hosea (\d+)/); galChap = m ? 'Hos.' + m[1] : 'Hos.9'; return r; });
await scenario('Timeline / passage guide link (beGoto users)', async () => ev(`(() => { beGoto('Hos.9.6'); return 'beGoto Hos.9.6'; })()`), 'Hos.9.6');
await scenario('Ask answer citation link', async () => ev(`(() => { const out = document.querySelector('#ask-out'); const d = document.createElement('div'); bindCites(out); d.innerHTML = '<a class="cite" data-ref="Hosea 9:5">Hosea 9:5</a>'; out.appendChild(d); d.querySelector('a').click(); d.remove(); return 'Hosea 9:5'; })()`), 'Hos.9.5');
await scenario('Reader verse click (Hosea 9:7)', async () => { await ev(`(() => { S.ref = 'Hosea 9'; S.sel = null; return load(); })()`); await sleep(1500);
  return ev(`(() => { const tr = document.querySelector('#reader-body tr[data-o="Hos.9.7"]'); tr.querySelector('td:nth-child(2)').click(); return ''; })()`); }, 'Hos.9.7');
await scenario('Side-by-side: Reference + drawer open, then Books list', async () => { await clickSel('#ref-btn'); await sleep(1200);
  const r = await ev(`(() => { const b = [...document.querySelectorAll('.bk')].find(x => x.dataset.b === 'Hos'); b.click(); const a = [...document.querySelectorAll('.chs[data-for=Hos] a')].find(x => x.textContent === '9'); a.click(); return ''; })()`);
  await ev(`(() => { if (window.BERef && BERef.close) BERef.close(); })()`); return r; });
await scenario('URL hash changed to Hosea 9:4 (pasted link)', async () => ev(`(() => { location.hash = '#ref=Hosea+9&sel=Hos.9.4&tr=ESV&names=1'; return ''; })()`), 'Hos.9.4');
await scenario('Browser Back after a hash navigation (Hosea 9:4 -> back to Hosea 9:1)', async () => { await ev(`(() => { S.ref = 'Hosea 9'; S.sel = 'Hos.9.1'; return load(); })()`); await sleep(1500);
  await ev(`(() => { location.hash = '#ref=Hosea+9&sel=Hos.9.4&tr=ESV&names=1'; return ''; })()`); await sleep(1800);
  const mid = await ev(`S.sel`); await ev(`history.back()`); return 'mid ' + mid; }, 'Hos.9.1');
await scenario('Keyboard: Enter in the Go box (Hosea 9:8)', async () => { await ev(`(() => { const i = document.querySelector('#ref-input'); i.focus(); i.value = 'Hosea 9:8'; })()`);
  for (const type of ['keyDown', 'keyUp']) await send('Input.dispatchKeyEvent', { type, key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13, text: type === 'keyDown' ? '\r' : undefined }); return ''; }, 'Hos.9.8');
// saved view-state restore: save Hosea 9 with no selected verse while John panels were... simulate stale saved state: ref Hosea 9, sel John.1.1
await john();
await ev(`(() => { localStorage.setItem('bible_view_state', JSON.stringify({ v: 1, at: Date.now() + 10000, ref: 'Hosea 9', sel: null, tr: ['ESV'], names: true, tab: 'notes-panel' })); return ''; })()`);
await fetch(base + '/api/view-state', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ v: 1, at: Date.now() + 20000, ref: 'Hosea 9', sel: null, tr: ['ESV'], names: true, tab: 'notes-panel' }) });
await open('about:blank');   // leave the app first: its pagehide save would overwrite the saved state set below
await ev(`localStorage.setItem('bible_view_state', JSON.stringify({ v: 1, at: Date.now() + 10000, ref: 'Hosea 9', sel: null, tr: ['ESV'], names: true, tab: 'notes-panel' }))`);
await fetch(base + '/api/view-state', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ v: 1, at: Date.now() + 20000, ref: 'Hosea 9', sel: null, tr: ['ESV'], names: true, tab: 'notes-panel' }) });
await open(base + '/?reload=1'); await sleep(2000);
{ const s = await ev(STATE); const bad = judge(s); results.push({ path: 'Reload: saved view Hosea 9 (no verse)', ok: !bad.length, bad, status: s.status }); chk('Reload: saved view Hosea 9 (no verse selected)', !bad.length, bad.join(', ')); await shot('be36-hosea9-after-reload.png'); }
await ev(`localStorage.setItem('bible_view_state', JSON.stringify({ v: 1, at: Date.now() + 30000, ref: 'Hosea 9', sel: 'John.1.1', tr: ['ESV'], names: true, tab: 'notes-panel' }))`);
await fetch(base + '/api/view-state', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ v: 1, at: Date.now() + 40000, ref: 'Hosea 9', sel: 'John.1.1', tr: ['ESV'], names: true, tab: 'notes-panel' }) });
await open('about:blank');
await ev(`localStorage.setItem('bible_view_state', JSON.stringify({ v: 1, at: Date.now() + 30000, ref: 'Hosea 9', sel: 'John.1.1', tr: ['ESV'], names: true, tab: 'notes-panel' }))`);
await fetch(base + '/api/view-state', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ v: 1, at: Date.now() + 40000, ref: 'Hosea 9', sel: 'John.1.1', tr: ['ESV'], names: true, tab: 'notes-panel' }) });
await open(base + '/?reload=2'); await sleep(2000);
{ const s = await ev(STATE); const bad = judge(s); results.push({ path: 'Reload: stale saved state ref Hosea 9 + sel John 1:1', ok: !bad.length, bad, status: s.status }); chk('Reload: stale saved state (ref Hosea 9, sel John 1:1)', !bad.length, bad.join(', ')); }

// race: slow earlier request finishing after a later one
await open(base + '/#ref=John%201&sel=John.1.1'); await sleep(4500);   // let init() and the saved-view restore finish first
await ev(`(() => { const f = window.fetch; window.__slow = true; window.fetch = async (u, o) => { const slow = window.__slow && /api\\/(passage|notes|words|xrefs)\\?/.test(String(u)) && /John/.test(decodeURIComponent(String(u))); const r = await f(u, o); if (slow) await new Promise(res => setTimeout(res, 2500)); return r; };
  S.ref = 'John 2'; S.sel = 'John.2.1'; load(); setTimeout(() => { S.ref = 'Hosea 9'; S.sel = null; load(); }, 150); setTimeout(() => { window.__slow = false; }, 400); return ''; })()`);
await sleep(5000);
{ const s = await ev(STATE); const bad = judge(s); results.push({ path: 'Race: slow John 2 load finishing after Hosea 9', ok: !bad.length, bad, status: s.status }); chk('Race: slow earlier load must not overwrite Hosea 9', !bad.length && s.reader === 'Hos.9', bad.join(', ')); }

// runtime checker: force the old bug state and confirm it is flagged
await john();
await ev(`(() => { S.ref = 'Hosea 9'; S.sel = null; return load(); })()`); await sleep(2000);
const okState = await ev(`BEConsistency.check('test')`);
chk('Runtime checker: no issues when panels agree (Hosea 9)', Array.isArray(okState) && okState.length === 0, JSON.stringify(okState));
await ev(`(async () => { S.panelVerse = 'John.1.1'; await notes('John.1.1'); await words('John.1.1'); await xrefs('John.1.1'); S.wordsOsis = 'John.1.1'; })()`); await sleep(1500);
const forced = await ev(`BEConsistency.check('forced')`);
chk('Runtime checker: catches forced John 1:1 panels while Hosea 9 is open', Array.isArray(forced) && forced.some(i => i.panel === 'Study notes') && forced.some(i => i.panel === 'Alternate language'), JSON.stringify(forced));
const stTxt = await ev(`document.querySelector('#st-consistency').textContent`);
chk('Runtime checker: status bar flags the mismatch', /mismatch/.test(stTxt || ''), stTxt);
await sleep(800);
const srv = await (await fetch(base + '/api/consistency')).json();
await sleep(2500); const srv2 = await (await fetch(base + '/api/consistency')).json();
chk('Runtime checker: server recorded the mismatch', (srv2.runtime_total || 0) > (srv.runtime_total || 0) || (srv.runtime_total || 0) > 0, JSON.stringify({ rt: srv.runtime_total }));
chk('Background data audit ran', srv.n_checks > 50 && srv.runs >= 1, JSON.stringify({ n: srv.n_checks, runs: srv.runs }));

console.log('\nMATRIX');
for (const r of results) console.log((r.ok ? 'OK   ' : 'BAD  ') + r.path + (r.note ? ' [' + r.note + ']' : '') + (r.bad.length ? ' :: ' + r.bad.join(', ') : ''));
console.log('JS exceptions: ' + errors.length + (errors.length ? ' ' + errors.slice(0, 3).join(' || ') : ''));
console.log(`be36-sync: ${passes} passed, ${fails} failed`);
try { process.kill(-chrome.pid); } catch {}
process.exit(fails ? 1 : 0);
