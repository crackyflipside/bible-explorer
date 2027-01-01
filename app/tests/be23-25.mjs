// BE-23/24/25 smoke test + screenshots. Usage: node app/tests/be23-25.mjs <base> [--ask]
import { spawn } from 'node:child_process'; import fs from 'node:fs'; import path from 'node:path';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const base = process.argv[2] || 'http://127.0.0.1:8797'; const doAsk = process.argv.includes('--ask');
const prof = 'tmp/be2325-profile'; fs.rmSync(prof, { recursive: true, force: true }); fs.mkdirSync(prof);
const chrome = spawn('google-chrome', ['--headless=new', '--no-sandbox', '--disable-gpu', '--remote-debugging-port=0', '--user-data-dir=' + prof, '--no-first-run', 'about:blank'], { detached: true });
let port; for (let i = 0; i < 100 && !port; i++) { await sleep(100); try { const c = fs.readFileSync(path.join(prof, 'DevToolsActivePort'), 'utf8').split('\n')[0]; const lst = await (await fetch('http://127.0.0.1:' + c + '/json/list')).json(); if (lst.some(t => t.type === 'page')) port = c; } catch {} }
const page = (await (await fetch('http://127.0.0.1:' + port + '/json/list')).json()).find(t => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
let id = 0; const pending = new Map(); const errors = [];
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } if (m.method === 'Runtime.exceptionThrown') errors.push(JSON.stringify(m.params.exceptionDetails).slice(0, 300)); };
const send = (method, params = {}) => new Promise(r => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async x => { const r = await send('Runtime.evaluate', { expression: x, awaitPromise: true, returnByValue: true }); if (r.result?.exceptionDetails) errors.push(JSON.stringify(r.result.exceptionDetails).slice(0, 300)); return r.result?.result?.value; };
await send('Emulation.setDeviceMetricsOverride', { width: 1600, height: 1000, deviceScaleFactor: 1, mobile: false });
await send('Runtime.enable');
await send('Page.navigate', { url: base + '/' }); await sleep(3500);
await ev("localStorage.clear(); localStorage.setItem('bible_words_h', '560'); localStorage.setItem('bible_side_w', '600'); true");
await send('Page.navigate', { url: base + '/' }); await sleep(4000);
const shot = async name => { const s = await send('Page.captureScreenshot', { format: 'png' }); fs.writeFileSync('./shots/' + name + '.png', Buffer.from(s.result.data, 'base64')); };
let fails = 0; const chk = (n, ok, d) => { console.log((ok ? 'PASS ' : 'FAIL ') + n + (ok ? '' : ' | ' + String(d).slice(0, 300))); if (!ok) fails++; };
async function go(ref, sel) { await ev("S.ref = " + JSON.stringify(ref) + "; S.sel = " + JSON.stringify(sel) + "; load()"); await sleep(3000); }
const pane = () => ev("document.querySelector('#words-panel').innerText");
// BE-24
await go('1 John 5', '1John.5.7'); await ev("document.querySelector('#alt-sw button[data-alt=\"orig\"]').click(); true"); await sleep(2500);
let t = await pane(); chk('BE-24 variants box at 1 John 5:7 (TR only)', /Textual variants/.test(t) && /Not in:/.test(t) && /TR/.test(t), t.slice(-500));
chk('BE-24 TV mark in reader at 1 John 5:7', !!(await ev("!!document.querySelector('#reader-body tr[data-o=\"1John.5.7\"] .tvb')")), '');
await shot('be24-variants-1john5');
await go('John 8', 'John.8.7'); t = await pane(); chk('BE-24 John 8:7 variants listed', /Textual variants/.test(t), t.slice(-300));
await shot('be24-variants-john8');
// BE-25
await go('John 3', 'John.3.16');
chk('BE-25 prev/next + history controls', !!(await ev("!!document.querySelector('#ch-prev') && !!document.querySelector('#ch-next') && !!document.querySelector('#hist-sel')")), '');
await ev("BEStudy.data.notes['John.3.16'] = 'Test note: God gave his Son.'; BEStudy.data.highlights['John.3.16'] = 'yellow'; BEStudy.data.bookmarks = ['John.3.16']; BEStudy.data.tags = {promises: ['John.3.16']}; BEStudy.save(); load()"); await sleep(3500);
await ev("select('John.3.16')"); await sleep(2000);
chk('BE-25 note shown under verse', /Test note/.test(await ev("document.querySelector('#reader-body').innerText")), '');
chk('BE-25 highlight class', !!(await ev("!!document.querySelector('#reader-body tr.hl-yellow')")), '');
chk('BE-25 study bar shows Bookmarked', /Bookmarked/.test(await ev("document.querySelector('#study-bar').innerText")), await ev("document.querySelector('#study-bar').innerText"));
t = await pane(); chk('BE-25 plain-English parsing shown', /verb, aorist active indicative/.test(t), t.slice(0, 400));
chk('BE-25 hover details (title has lemma/translit/gloss/parsing)', /parsing:/.test(await ev("document.querySelector('#words-body table.wd tr').title")), await ev("document.querySelector('#words-body table.wd tr').title"));
await shot('be25-study-john3');
await ev("document.querySelector('#words-body a.conc-s').click(); true"); await sleep(2500);
t = await pane(); chk('BE-25 concordance opens with counts', /occurrences in/.test(t), t.slice(0, 300)); await shot('be25-concordance');
await ev("document.querySelector('#ch-next').click(); true"); await sleep(3000);
chk('BE-25 next chapter -> John 4', (await ev("S.ref")) === 'John 4', await ev("S.ref"));
chk('BE-25 history has John 3', /John 3/.test(await ev("document.querySelector('#hist-sel').innerText")), '');
await ev("document.querySelector('#search-input').value = 'G26'; document.querySelector('#search-form').requestSubmit(); true"); await sleep(3500);
t = await ev("document.querySelector('#reader-body').innerText"); chk('BE-25 Strong\'s search G26', /G0026/.test(t), t.slice(0, 300)); await shot('be25-search-strongs');
await ev("document.querySelector('#search-input').value = 'λογος'; document.querySelector('#search-form').requestSubmit(); true"); await sleep(4500);
t = await ev("document.querySelector('#reader-body').innerText"); chk('BE-25 Greek script search', /logos/.test(t), t.slice(0, 300)); await shot('be25-search-greek');
await send('Page.navigate', { url: base + '/' }); await sleep(4500);
chk('BE-25 study data survives reload (server copy)', /Test note/.test(JSON.stringify(await ev("fetch('api/study').then(r => r.json())"))), '');
if (doAsk) {
  await ev("document.querySelector('#ask-input').value = 'What does the Bible teach about salvation, and can a believer be sure of it?'; document.querySelector('#ask-form').requestSubmit(); true");
  for (let i = 0; i < 120; i++) { await sleep(5000); const d = await ev("!document.querySelector('#ask-stop') || document.querySelector('#ask-stop').hidden || document.querySelector('#ask-stop').disabled"); if (d && i > 2) break; }
  await sleep(2000); await ev("document.querySelector('#ask-out').scrollTop = 0; true"); await shot('be23-salvation-answer');
  t = await ev("document.querySelector('#ask-out').innerText"); chk('BE-23 answer rendered', t.length > 200, t.slice(0, 200));
}
console.log('errors:', errors); console.log(fails ? 'RESULT: ' + fails + ' failed' : 'RESULT: all passed');
// clean up the test data
await ev("fetch('api/study', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: '{}'})");
ws.close(); try { process.kill(-chrome.pid, 'SIGTERM'); } catch {}
process.exit(0);
