import { spawn } from 'node:child_process'; import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const prof = fs.mkdtempSync(path.join(os.tmpdir(), 'bshoot-'));
const chrome = spawn('google-chrome', ['--headless=new', '--no-sandbox', '--disable-gpu', '--remote-debugging-port=0', '--user-data-dir=' + prof, '--no-first-run', 'about:blank']);
let port; for (let i = 0; i < 100 && !port; i++) { await sleep(100); try { port = fs.readFileSync(path.join(prof, 'DevToolsActivePort'), 'utf8').split('\n')[0]; } catch {} }
const page = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find(t => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
let id = 0; const pending = new Map(); const errors = [];
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } if (m.method === 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails?.exception?.description); };
const send = (method, params = {}) => new Promise(r => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async x => { const r = await send('Runtime.evaluate', { expression: x, awaitPromise: true, returnByValue: true }); if (r.result?.exceptionDetails) errors.push(r.result.exceptionDetails.exception?.description); return r.result?.result?.value; };
await send('Runtime.enable'); await send('Page.enable');
await send('Emulation.setDeviceMetricsOverride', { width: 1600, height: 950, deviceScaleFactor: 1, mobile: false });
const mouse = (type, x, y, extra = {}) => send('Input.dispatchMouseEvent', { type, x, y, button: 'left', clickCount: 1, ...extra });
async function drag(x1, y1, x2, y2) { await mouse('mouseMoved', x1, y1); await mouse('mousePressed', x1, y1); for (let i = 1; i <= 10; i++) { await mouse('mouseMoved', x1 + (x2 - x1) * i / 10, y1 + (y2 - y1) * i / 10, { button: 'left' }); await sleep(40); } await mouse('mouseReleased', x2, y2); }
const info = () => ev(`(()=>{const p=document.querySelector('#map-panel'); const b=p.getBoundingClientRect(); const lf=document.querySelector('#map-leaflet').getBoundingClientRect(); return JSON.stringify({docked:p.classList.contains('docked'), width:Math.round(b.width), leafletW:Math.round(lf.width), labels: window.BEMap ? undefined : undefined, savedD:localStorage.getItem('bible_map_w_docked'), savedF:localStorage.getItem('bible_map_w_full')})})()`);
await send('Page.navigate', { url: 'http://127.0.0.1:8797/#ref=Acts%2027' }); await sleep(3000);
await ev('localStorage.clear()'); await send('Page.navigate', { url: 'http://127.0.0.1:8797/#ref=Acts%2027' }); await sleep(3000);
await ev('document.querySelector("#map-btn").click()'); await sleep(4000);
const hd = async () => ev('(()=>{const b=document.querySelector("#map-resize").getBoundingClientRect(); return [Math.max(2,b.left+b.width/2), b.top+300]})()');
console.log('docked default:', await info());
let h = await hd(); await drag(h[0], h[1], h[0] - 250, h[1]); await sleep(2000);
console.log('docked after drag:', await info());
await ev('document.querySelector("#map-dock").click()'); await sleep(2500);
console.log('switch to full:', await info());
h = await hd(); await drag(h[0], h[1], h[0] + 300, h[1]); await sleep(2000);
console.log('full after drag:', await info());
await ev('document.querySelector("#map-dock").click()'); await sleep(2500);
console.log('back to docked (should restore docked width):', await info());
await send('Page.navigate', { url: 'http://127.0.0.1:8797/#ref=Acts%2027' }); await sleep(3000);
await ev('document.querySelector("#map-btn").click()'); await sleep(4000);
console.log('after reload:', await info());
h = await hd();
for (const cc of [1, 2]) { await mouse('mousePressed', h[0], h[1], { clickCount: cc }); await mouse('mouseReleased', h[0], h[1], { clickCount: cc }); }
await sleep(1500);
console.log('after dblclick on handle:', await info());
if (errors.length) console.log('errors', errors);
ws.close(); chrome.kill(); process.exit(0);
