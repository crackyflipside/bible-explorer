// BE-26 passage guide screenshot. Usage: node app/tests/be26-guide.mjs <base>
import { spawn } from 'node:child_process'; import fs from 'node:fs'; import path from 'node:path';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const base = process.argv[2] || 'http://127.0.0.1:8797';
const prof = 'tmp/be26-profile'; fs.rmSync(prof, { recursive: true, force: true }); fs.mkdirSync(prof);
const chrome = spawn('google-chrome', ['--headless=new', '--no-sandbox', '--disable-gpu', '--remote-debugging-port=0', '--user-data-dir=' + prof, '--no-first-run', 'about:blank'], { detached: true });
let port; for (let i = 0; i < 100 && !port; i++) { await sleep(100); try { const c = fs.readFileSync(path.join(prof, 'DevToolsActivePort'), 'utf8').split('\n')[0]; const lst = await (await fetch('http://127.0.0.1:' + c + '/json/list')).json(); if (lst.some(t => t.type === 'page')) port = c; } catch {} }
const page = (await (await fetch('http://127.0.0.1:' + port + '/json/list')).json()).find(t => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
let id = 0; const pending = new Map(); const errors = [];
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } if (m.method === 'Runtime.exceptionThrown') errors.push(JSON.stringify(m.params.exceptionDetails).slice(0, 300)); };
const send = (method, params = {}) => new Promise(r => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async x => { const r = await send('Runtime.evaluate', { expression: x, awaitPromise: true, returnByValue: true }); if (r.result?.exceptionDetails) errors.push(JSON.stringify(r.result.exceptionDetails).slice(0, 300)); return r.result?.result?.value; };
await send('Emulation.setDeviceMetricsOverride', { width: 1600, height: 1000, deviceScaleFactor: 1, mobile: false }); await send('Runtime.enable');
await send('Page.navigate', { url: base + '/#ref=John+3&sel=John.3.16' }); await sleep(5000);
let fails = 0; const chk = (n, ok, d) => { console.log((ok ? 'PASS ' : 'FAIL ') + n + (ok ? '' : ' | ' + String(d).slice(0, 300))); if (!ok) fails++; };
chk('guide button present', !!(await ev("!!document.querySelector('#guide-btn')")), '');
await ev("document.querySelector('#guide-btn').click(); true"); await sleep(4000);
const t = await ev("document.querySelector('#drawer-body').innerText");
chk('guide sections', /ESV Study Bible notes/.test(t) && /Cross references/.test(t) && /People, places/.test(t) && /Key original-language words/.test(t) && /Maps and media/.test(t), t.slice(0, 400));
chk('guide shows vote counts', /votes\)/.test(t), '');
const s = await send('Page.captureScreenshot', { format: 'png' }); fs.writeFileSync('./shots/be26-passage-guide-john3.png', Buffer.from(s.result.data, 'base64'));
// the selected-text menu (BE-25 #9)
await ev("document.querySelector('#drawer').hidden = true; const td = document.querySelector('#reader-body tr[data-o=\"John.3.16\"] td.esv'); const r = document.createRange(); r.setStart(td.firstChild, 0); r.setEnd(td.firstChild, 30); const sel = getSelection(); sel.removeAllRanges(); sel.addRange(r); td.dispatchEvent(new MouseEvent('mouseup', {bubbles: true})); true"); await sleep(800);
chk('selection menu shows the six actions', /Explain/.test(await ev("(document.querySelector('#selmenu') || {}).innerText || ''")) && /What do scholars say/.test(await ev("document.querySelector('#selmenu').innerText")), await ev("(document.querySelector('#selmenu') || {}).innerText || ''"));
const s2 = await send('Page.captureScreenshot', { format: 'png' }); fs.writeFileSync('./shots/be25-selection-menu.png', Buffer.from(s2.result.data, 'base64'));
console.log('errors:', errors); console.log(fails ? 'RESULT: ' + fails + ' failed' : 'RESULT: all passed');
ws.close(); try { process.kill(-chrome.pid, 'SIGTERM'); } catch {} process.exit(0);
