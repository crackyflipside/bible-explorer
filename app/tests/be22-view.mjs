// BE-22: remember the last view. Usage: node app/tests/be22-view.mjs <base>
import { spawn } from 'node:child_process'; import fs from 'node:fs'; import path from 'node:path';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const base = process.argv[2] || 'http://127.0.0.1:8797';
const prof = '';
  fs.rmSync('tmp/be22-profile', { recursive: true, force: true }); fs.mkdirSync('tmp/be22-profile'); const prof2 = 'tmp/be22-profile';
let chrome, port;
async function launch() {
  fs.rmSync(path.join(prof2, 'DevToolsActivePort'), { force: true });
  chrome = spawn('google-chrome', ['--headless=new', '--no-sandbox', '--disable-gpu', '--remote-debugging-port=0', '--user-data-dir=' + prof2, '--no-first-run', 'about:blank'], { detached: true });
  port = null; for (let i = 0; i < 100 && !port; i++) { await sleep(100); try { const c = fs.readFileSync(path.join(prof2, 'DevToolsActivePort'), 'utf8').split('\n')[0]; const lst = await (await fetch(`http://127.0.0.1:${c}/json/list`)).json(); if (lst.some(t => t.type === "page")) { port = c; for (const t of lst.filter(t => t.type === 'page').slice(1)) await fetch(`http://127.0.0.1:${c}/json/close/${t.id}`); } } catch {} }
  if (!port) console.log('launch failed, chrome exit', chrome.exitCode, chrome.signalCode);
}
async function quit() { const pid = chrome.pid; try { process.kill(-chrome.pid, 'SIGTERM'); } catch (e) { chrome.kill('SIGTERM'); } await sleep(500); for (let i = 0; i < 50; i++) { try { process.kill(pid, 0); await sleep(100); } catch { break; } } }
let errors = []; const sends = [];
async function open(url) {
  const page = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find(t => t.type === 'page');
  const ws = new WebSocket(page.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
  let id = 0; const pending = new Map();
  ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } if (m.method === 'Runtime.exceptionThrown') errors.push(JSON.stringify(m.params.exceptionDetails).slice(0, 300)); };
  const send = (method, params = {}) => new Promise(r => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
  sends.push(send);
  const ev = async x => { const r = await send('Runtime.evaluate', { expression: x, awaitPromise: true, returnByValue: true }); if (r.result?.exceptionDetails) errors.push(JSON.stringify(r.result.exceptionDetails).slice(0, 300)); return r.result?.result?.value; };
  await send('Emulation.setDeviceMetricsOverride', { width: 1500, height: 900, deviceScaleFactor: 1, mobile: false });
  await send('Page.navigate', { url }); await sleep(4500);
  const shot = async name => { const s = await send('Page.captureScreenshot', { format: 'png' }); fs.writeFileSync(`./shots/be22-${name}.png`, Buffer.from(s.result.data, 'base64')); };
  return { ev, shot, close: () => ws.close() };
}

// set saved state while the app page is not loaded, so its pagehide save cannot overwrite it
async function preset(localJs, serverBody) {
  const send = sends[sends.length - 1];
  await send('Page.navigate', { url: 'about:blank' }); await sleep(800);
  const origin = new URL(base).origin;
  await send('DOMStorage.setDOMStorageItem', { storageId: { securityOrigin: origin, isLocalStorage: true }, key: 'bible_view_state', value: localJs });
  if (serverBody !== undefined) await fetch(base + '/api/view-state', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: serverBody });
}
const STATE = `JSON.stringify({ref: S.ref, sel: S.sel, tr: S.tr, names: S.names, tab: S.tab, scroll: Math.round($('#reader-body').scrollTop), title: $('#reader-title').textContent, search: $('#search-input').value, conv: S.conv, turns: document.querySelectorAll('#ask-out .turn').length, mode: $('#ask-mode').value, deep: $('#ask-deep').checked, theme: document.documentElement.dataset.theme, model: ($('#ask-model-sel')||{}).value, modelKey: localStorage.getItem('bible_model_ask'), booksW: getComputedStyle(document.documentElement).getPropertyValue('--books-w') || localStorage.getItem('bible_books_w'), sideW: localStorage.getItem('bible_side_w'), askH: localStorage.getItem('bible_ask_h'), wordsH: localStorage.getItem('bible_words_h'), saved: localStorage.getItem('bible_view_state')})`;
const show = async (p, label) => { const s = JSON.parse(await p.ev(STATE)); const sv = s.saved; delete s.saved; console.log(label, JSON.stringify(s)); return s; };
const res = {};
// 1. fresh profile: default
await fetch(base + '/api/view-state', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
await launch(); let p = await open(base + '/');
res.fresh = await show(p, 'fresh:'); await p.shot('fresh-default');
// set up a view
await p.ev(`S.ref = 'Romans 8'; S.sel = 'Rom.8.28'; load()`); await sleep(2500);
await p.ev(`document.querySelector('#side-tabs button[data-tab="notes-panel"]').click(); true`);
await p.ev(`(() => { const ms = document.querySelector('#ask-model-sel'); if (ms) { ms.value = 'qwen3.5:2b'; ms.dispatchEvent(new Event('change')); } document.querySelector('#ask-mode').value = 'topical'; const d = document.querySelector('#ask-deep'); return ms ? ms.value : null; })()`).then(async v => console.log('model picked:', v, 'key', await p.ev(`localStorage.getItem('bible_model_ask')`)));
await p.ev(`localStorage.setItem('bible_books_w', '260'); localStorage.setItem('bible_side_w', '420'); true`);
await p.ev(`document.querySelector('#ask-input').value = 'Who is Paul talking to in Romans 8?'; document.querySelector('#ask-form').requestSubmit(); true`);
for (let i = 0; i < 180; i++) { await sleep(1000); if (!(await p.ev(`!!document.querySelector('#ask-wait')`)) && i > 2) break; }
await p.ev(`$('#reader-body').scrollTop = 600; $('#reader-body').dispatchEvent(new Event('scroll')); true`);
await sleep(2500);
res.before = await show(p, 'before close:');
await p.shot('before-close');
const serverCopy = await p.ev(`fetch('api/view-state').then(r => r.text())`); console.log('server copy:', serverCopy.slice(0, 400));
p.close(); await quit();
// 2. full browser restart, same profile
await launch(); p = await open(base + '/');
res.restart = await show(p, 'after browser restart:'); await p.shot('after-restart');
// 3. reload
await p.ev(`location.reload(); true`); await sleep(4500);
res.reload = await show(p, 'after reload:'); await p.shot('after-reload');
// 4. clear localStorage: server copy restores
await p.ev(`localStorage.clear(); true`); await p.ev(`location.reload(); true`); await sleep(4500);
res.cleared = await show(p, 'after clearing localStorage:'); await p.shot('server-copy-restore');
// 5. stale conversation
{ const cur = JSON.parse(await p.ev(`localStorage.getItem('bible_view_state')`)); cur.conv = 'does-not-exist'; cur.at = Date.now() + 5000; const b2 = JSON.stringify(cur);
  await preset(b2, b2); await p.ev(`location.href = ${JSON.stringify(base + '/')}; true`); await sleep(4500); }
res.stale = await show(p, 'stale conversation:'); await p.shot('stale-conversation');
// 6. bad passage, in both copies
{ const b2 = JSON.stringify({ v: 1, at: Date.now() + 5000, ref: 'Nowhere 99' }); await preset(b2, b2); await p.ev(`location.href = ${JSON.stringify(base + '/')}; true`); await sleep(4500); }
res.bad = await show(p, 'bad passage:'); await p.shot('bad-state-fallback');
{ await preset('not json', 'not json'); await p.ev(`location.href = ${JSON.stringify(base + '/')}; true`); await sleep(4500); }
res.junk = await show(p, 'junk state:');
// 7. search results shown
await p.ev(`(() => { const i = document.querySelector('#search-input'); i.focus(); i.value = 'living water'; i.dispatchEvent(new Event('input', {bubbles: true})); i.form.requestSubmit(); })()`); await sleep(3000);
console.log('S.ref', await p.ev(`S.ref`), 'pages', (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).map(t => t.type + ':' + t.url).join(' | ')); console.log('hook', await p.ev(`(() => { window.__sets = []; const o = Storage.prototype.setItem; Storage.prototype.setItem = function(k, v) { if (k === 'bible_view_state') window.__sets.push(v); return o.call(this, k, v); }; BEView.save(true); return JSON.stringify(window.__sets.map(x => JSON.parse(x).search + '/' + JSON.parse(x).searchShown)) + ' inputs=' + document.querySelectorAll('#search-input').length + ' val=' + document.querySelector('#search-input').value; })()`));
const sBefore = await p.ev(`$('#reader-title').textContent`); console.log('search input now:', JSON.stringify(await p.ev(`$('#search-input').value`)), 'viewSearch', await p.ev(`S.viewSearch`), 'hash', await p.ev(`location.hash`)); await sleep(6500); console.log('getItem', await p.ev(`Storage.prototype.getItem.call(localStorage, 'bible_view_state')`), 'keys', await p.ev(`Object.keys(localStorage).join(',')`)); console.log('sets', await p.ev(`JSON.stringify((window.__sets||[]).map(x => { const j = JSON.parse(x); return j.search + '/' + j.searchShown + '/' + j.ref; }))`)); console.log('now', Date.now(), 'server', await (await fetch(base + '/api/view-state')).text()); console.log('later input:', JSON.stringify(await p.ev(`$('#search-input').value`)), 'viewSearch', await p.ev(`S.viewSearch`), 'title', await p.ev(`$('#reader-title').textContent`)); console.log('saved after search:', await p.ev(`localStorage.getItem('bible_view_state')`));
p.close(); await quit();
await launch(); p = await open(base + '/');
res.search = await show(p, 'search results before close "' + sBefore + '", after restart:');
await p.shot('search-restored');
// 8. explicit link wins
p.close(); await quit(); await launch(); p = await open(base + '/#ref=Psalm%2023');
res.link = await show(p, 'explicit link Psalm 23:');
p.close(); await quit();
console.log('errors:', errors);
process.exit(0);
