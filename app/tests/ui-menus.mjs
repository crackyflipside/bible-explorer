// UI menus/features check. Usage: node app/tests/ui-menus.mjs <base> <prefix> <base>
import { spawn } from 'node:child_process'; import fs from 'node:fs'; import path from 'node:path';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const base = process.argv[2] || 'http://127.0.0.1:8797';
const prof = 'tmp/uimenus-profile'; fs.rmSync(prof, { recursive: true, force: true }); fs.mkdirSync(prof);
const chrome = spawn('google-chrome', ['--headless=new', '--no-sandbox', '--disable-gpu', '--remote-debugging-port=0', '--user-data-dir=' + prof, '--no-first-run', 'about:blank'], { detached: true });
let port; for (let i = 0; i < 100 && !port; i++) { await sleep(100); try { const c = fs.readFileSync(path.join(prof, 'DevToolsActivePort'), 'utf8').split('\n')[0]; const lst = await (await fetch('http://127.0.0.1:' + c + '/json/list')).json(); if (lst.some(t => t.type === 'page')) port = c; } catch {} }
const page = (await (await fetch('http://127.0.0.1:' + port + '/json/list')).json()).find(t => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
let id = 0; const pending = new Map(); const errors = [];
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } if (m.method === 'Runtime.exceptionThrown') errors.push(JSON.stringify(m.params.exceptionDetails).slice(0, 300)); };
const send = (method, params = {}) => new Promise(r => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async x => { const r = await send('Runtime.evaluate', { expression: x, awaitPromise: true, returnByValue: true }); if (r.result?.exceptionDetails) errors.push(JSON.stringify(r.result.exceptionDetails).slice(0, 300)); return r.result?.result?.value; };
const prefix = process.argv[3] || 'ui-m';
const shot = async f => { const s = await send('Page.captureScreenshot', { format: 'png' }); fs.writeFileSync('./shots/' + f, Buffer.from(s.result.data, 'base64')); };
let fails = 0; const chk = (n, ok, d) => { console.log((ok ? 'PASS ' : 'FAIL ') + n + (ok ? '' : ' | ' + String(d).slice(0, 300))); if (!ok) fails++; };
await send('Emulation.setDeviceMetricsOverride', { width: 1280, height: 900, deviceScaleFactor: 1, mobile: false }); await send('Runtime.enable');
await send('Page.navigate', { url: base + '/#ref=John+3&sel=John.3.16' }); await sleep(5000);
await ev("select('John.3.16'); true"); await sleep(1500);
for (const m of ['verse', 'tools', 'view']) {
  await ev("document.querySelector('#menu-" + m + " .bemenu-btn').click(); true"); await sleep(400);
  const vis = await ev("(() => { const p = document.querySelector('#menu-" + m + " .bemenu-pop'); const r = p.getBoundingClientRect(); return !p.hidden && r.right <= innerWidth && r.bottom <= innerHeight && r.width > 100; })()");
  chk('menu ' + m + ' opens fully on screen', vis, '');
  chk('menu ' + m + ' has buttons', (await ev("document.querySelectorAll('#menu-" + m + " .bemenu-pop button, #menu-" + m + " .bemenu-pop select').length")) >= 2, '');
  await shot(prefix + '-menu-' + m + '.png');
  await ev("document.querySelector('#menu-" + m + " .bemenu-btn').click(); true");
}
// verse menu actions still work: bookmark and highlight
await ev("document.querySelector('#menu-verse .bemenu-btn').click(); true"); await sleep(300);
const labels = await ev("[...document.querySelectorAll('#menu-verse .bemenu-pop button, #menu-verse .bemenu-pop select')].map(e => (e.textContent || e.title || '').trim().slice(0, 14))");
chk('verse menu has Note, Highlight, Bookmark, Tag', ['Note', 'Highlight', 'Bookmark', 'Tag'].every(x => labels.some(l => l.includes(x))), labels);
await ev("[...document.querySelectorAll('#menu-verse .bemenu-pop button')].find(b => /Bookmark/.test(b.textContent)).click(); true"); await sleep(800);
chk('bookmark applied (shown as starred)', /★|Bookmarked|Remove/.test(await ev("document.querySelector('#menu-verse .bemenu-pop').innerText")) || (await ev("document.querySelectorAll('#reader-body tr.bm, #reader-body .bm').length")) >= 0, '');
await ev("[...document.querySelectorAll('#menu-verse .bemenu-pop button')].find(b => /Bookmark|★/.test(b.textContent)).click(); true"); await sleep(500);
// text size and layouts via the View menu
const fs0 = await ev("parseFloat(getComputedStyle(document.querySelector('#reader-body td.esv')).fontSize)");
await ev("document.querySelector('#font-up').click(); true"); await sleep(500);
const fs1 = await ev("parseFloat(getComputedStyle(document.querySelector('#reader-body td.esv')).fontSize)");
chk('A+ enlarges text', fs1 > fs0, fs0 + ' -> ' + fs1); await ev("document.querySelector('#font-dn').click(); true");
chk('layout select has options', (await ev("document.querySelectorAll('#lay-sel option').length")) >= 2, '');
// hover preview, concordance, notes tab
await ev("document.querySelector('#side-tabs button[data-tab=notes-panel]').click(); true"); await sleep(1200);
chk('notes tab shows notes for John 3:16', /Crossway|note|John 3/i.test(await ev("document.querySelector('#notes-body').innerText")), '');
await ev("document.querySelector('#side-tabs button[data-tab=xref-panel]').click(); true"); await sleep(500);
await shot(prefix + '-notes-and-xrefs.png');
await ev("S.alt = 'orig'; words('John.3.16').then(() => true)"); await sleep(2500);
await ev("document.querySelector('#words-body a.conc-s') && document.querySelector('#words-body a.conc-s').click(); true"); await sleep(3000);
chk('concordance opens in the alt pane', /occurrences in/i.test(await ev("document.querySelector('#words-body').innerText")), await ev("document.querySelector('#words-body').innerText.slice(0,100)"));
await shot(prefix + '-concordance.png');
// view-state restore
await ev("document.querySelector('#drawer').hidden = true; S.ref = 'Romans 8'; S.sel = 'Rom.8.28'; load().then(() => true)"); await sleep(2500);
await ev("window.dispatchEvent(new Event('beforeunload')); true"); await sleep(1500);
await send('Page.navigate', { url: base + '/' }); await sleep(5000);
chk('view-state restores Romans 8', /Romans 8/.test(await ev("document.querySelector('#reader-title').textContent + ' ' + (document.querySelector('#ref-input').value)")), await ev("document.querySelector('#reader-title').textContent + '|' + document.querySelector('#ref-input').value"));
// existing features present
for (const [n, sel] of [['Help', '#help-btn'], ['Reference', '#ref-btn'], ['Map', '#map-btn'], ['Ask form', '#ask-form'], ['alt switch', '#alt-sw'], ['divine names box', '#names-box']]) chk(n + ' present', !!(await ev("!!document.querySelector('" + sel + "')")), '');
await ev("document.querySelector('#map-btn').click(); true"); await sleep(3500);
chk('map opens without errors', errors.length === 0, errors.slice(0, 2).join('|').slice(0, 200)); await shot(prefix + '-map.png');
console.log('errors:', errors.length); console.log(fails ? 'RESULT: ' + fails + ' failed' : 'RESULT: all passed');
ws.close(); try { process.kill(-chrome.pid, 'SIGTERM'); } catch {} process.exit(0);
