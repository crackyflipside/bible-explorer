import { spawn } from 'node:child_process'; import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const prof = fs.mkdtempSync(path.join(os.tmpdir(), 'bshoot-'));
const chrome = spawn('google-chrome', ['--headless=new', '--no-sandbox', '--disable-gpu', '--remote-debugging-port=0', '--user-data-dir=' + prof, '--no-first-run', 'about:blank']);
let port; for (let i = 0; i < 100 && !port; i++) { await sleep(100); try { port = fs.readFileSync(path.join(prof, 'DevToolsActivePort'), 'utf8').split('\n')[0]; } catch {} }
const page = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find(t => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
let id = 0; const pending = new Map(); const errors = [];
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } if (m.method === 'Runtime.exceptionThrown') errors.push(JSON.stringify(m.params.exceptionDetails).slice(0, 300)); };
const send = (method, params = {}) => new Promise(r => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async x => { const r = await send('Runtime.evaluate', { expression: x, awaitPromise: true, returnByValue: true }); if (r.result?.exceptionDetails) errors.push(JSON.stringify(r.result.exceptionDetails).slice(0, 300)); return r.result?.result?.value; };
const shot = async n => { const s = await send('Page.captureScreenshot', { format: 'png' }); fs.writeFileSync('./shots/' + n, Buffer.from(s.result.data, 'base64')); };
const rect = sel => ev(`(()=>{const e=document.querySelector('${sel}'); if(!e) return null; const r=e.getBoundingClientRect(); return [Math.round(r.left),Math.round(r.top),Math.round(r.width),Math.round(r.height)]})()`);
async function drag(sel, dx, dy) {
  const r = await rect(sel); if (!r) { console.log('no handle', sel); return; }
  const x = r[0] + r[2] / 2, y = r[1] + r[3] / 2;
  await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y });
  await send('Input.dispatchMouseEvent', { type: 'mousePressed', x, y, button: 'left', clickCount: 1 });
  for (let i = 1; i <= 8; i++) await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: x + dx * i / 8, y: y + dy * i / 8, button: 'left' });
  await send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: x + dx, y: y + dy, button: 'left', clickCount: 1 });
  await sleep(400);
}
async function dbl(sel) {
  const r = await rect(sel); const x = r[0] + r[2] / 2, y = r[1] + r[3] / 2;
  await send('Input.dispatchMouseEvent', { type: 'mousePressed', x, y, button: 'left', clickCount: 1 });
  await send('Input.dispatchMouseEvent', { type: 'mouseReleased', x, y, button: 'left', clickCount: 1 });
  await send('Input.dispatchMouseEvent', { type: 'mousePressed', x, y, button: 'left', clickCount: 2 });
  await send('Input.dispatchMouseEvent', { type: 'mouseReleased', x, y, button: 'left', clickCount: 2 });
  await sleep(400);
}
const sizes = async () => JSON.stringify({ books: (await rect('#rail'))[2], reader: (await rect('#reader'))[2], side: (await rect('#side'))[2], readerH: (await rect('#reader'))[3], askH: (await rect('#ask-panel'))[3], xrefH: (await rect('#xref-panel'))[3], wordsH: (await rect('#words-panel'))[3] });

await send('Runtime.enable'); await send('Page.enable');
await send('Emulation.setDeviceMetricsOverride', { width: 1600, height: 950, deviceScaleFactor: 1, mobile: false });
await send('Page.navigate', { url: 'http://127.0.0.1:8797/#ref=Psalms%20119' }); await sleep(4000);
await ev('localStorage.clear()'); await send('Page.reload'); await sleep(4000);
const key = async (k) => { await send('Input.dispatchKeyEvent', { type: 'keyDown', key: k, code: k, windowsVirtualKeyCode: k === 'ArrowRight' ? 39 : 37 }); await send('Input.dispatchKeyEvent', { type: 'keyUp', key: k, code: k }); await sleep(200); };
await ev(`document.querySelector('#rz-books').focus()`); await key('ArrowRight'); await key('ArrowRight');
console.log('books after 2x ArrowRight:', (await rect('#rail'))[2]);
await ev(`document.querySelector('#rz-side').focus()`); await key('ArrowLeft');
console.log('side after ArrowLeft:', (await rect('#side'))[2]);
// touch drag on books handle
const r = await rect('#rz-books'); const x = r[0] + 4, y = r[1] + 300;
await send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x, y }] });
for (let i = 1; i <= 5; i++) await send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [{ x: x + i * 10, y }] });
await send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] }); await sleep(300);
console.log('books after touch drag +50:', (await rect('#rail'))[2]);
// scroll the books list to check sticky testament heading
await ev(`document.querySelector('#rail').scrollTop = 700`); await sleep(300);
console.log('sticky headings:', await ev(`JSON.stringify([...document.querySelectorAll('#book-tree .tg')].map(t=>[t.textContent, getComputedStyle(t).position, Math.round(t.getBoundingClientRect().top - document.querySelector('#rail').getBoundingClientRect().top)]))`));
await shot('be11-books-testament-headings-scrolled.png');
if (errors.length) console.log('errors', errors);
ws.close(); chrome.kill(); process.exit(0);
