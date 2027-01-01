import { spawn } from 'node:child_process'; import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const prof = fs.mkdtempSync(path.join(os.tmpdir(), 'bshoot-'));
const chrome = spawn('google-chrome', ['--headless=new', '--no-sandbox', '--disable-gpu', '--remote-debugging-port=0', '--user-data-dir=' + prof, '--no-first-run', 'about:blank']);
let port; for (let i = 0; i < 100 && !port; i++) { await sleep(100); try { port = fs.readFileSync(path.join(prof, 'DevToolsActivePort'), 'utf8').split('\n')[0]; } catch {} }
const page = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find(t => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
let id = 0; const pending = new Map();
const send = (method, params = {}) => new Promise(r => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } };
const ev = async x => (await send('Runtime.evaluate', { expression: x, awaitPromise: true, returnByValue: true })).result?.result?.value;
await send('Page.enable');
await send('Emulation.setDeviceMetricsOverride', { width: 1600, height: 950, deviceScaleFactor: 1, mobile: false });
await send('Page.navigate', { url: 'http://127.0.0.1:8797/' }); await sleep(3500);
await ev(`localStorage.setItem('bible_side_w','530')`); await send('Page.reload'); await sleep(3500);
await ev(`(()=>{window.__log=[]; for (const t of ['pointerdown','pointerup','click','dblclick']) document.addEventListener(t, e => window.__log.push(t+':'+(e.target.id||e.target.className)), true);})()`);
console.log(await ev(`JSON.stringify({side:localStorage.getItem('bible_side_w'), css:getComputedStyle(document.documentElement).getPropertyValue('--side-w'), w:document.querySelector('#side').getBoundingClientRect().width,
 top: (()=>{const r=document.querySelector('#rz-side').getBoundingClientRect(); const e=document.elementFromPoint(r.left+4, r.top+300); return e.id||e.className})()})`));

await ev(`(()=>{window.__log=[]; for (const t of ['pointerdown','pointerup','click','dblclick']) document.addEventListener(t, e => window.__log.push(t+':'+(e.target.id||e.target.className)), true);})()`);
const r = await ev(`(()=>{const r=document.querySelector('#rz-side').getBoundingClientRect(); return [r.left+r.width/2, r.top+r.height/2]})()`);
for (const c of [1,2]) { await send('Input.dispatchMouseEvent', { type: 'mousePressed', x: r[0], y: r[1], button: 'left', clickCount: c }); await send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: r[0], y: r[1], button: 'left', clickCount: c }); }
await sleep(500);
console.log('events', await ev(`JSON.stringify(window.__log)`));
console.log('after dbl', await ev(`JSON.stringify({side:localStorage.getItem('bible_side_w'), w:document.querySelector('#side').getBoundingClientRect().width})`));
ws.close(); chrome.kill(); process.exit(0);
