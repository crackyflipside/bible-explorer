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
await ev(`localStorage.clear()`); await send('Page.reload'); await sleep(4000);
console.log('initial', await sizes());
console.log('handles', await ev(`JSON.stringify(['#rz-books','#rz-side','#ask-resize','#rz-words'].map(s=>{const e=document.querySelector(s); if(!e) return s+':missing'; const r=e.getBoundingClientRect(); return s+':'+[Math.round(r.left),Math.round(r.top),Math.round(r.width),Math.round(r.height)].join(',')+' '+getComputedStyle(e).cursor}))`));
await drag('#rz-books', 120, 0); console.log('books +120', await sizes());
await drag('#rz-side', -150, 0); console.log('side +150', await sizes());
await drag('#ask-resize', 0, -120); console.log('ask +120', await sizes());
await drag('#rz-words', 0, -100); console.log('words +100', await sizes());
const ls = await ev(`JSON.stringify(Object.fromEntries(Object.keys(localStorage).filter(k=>k.startsWith('bible_')).map(k=>[k,localStorage.getItem(k)])))`); console.log('localStorage', ls);
await send('Page.reload'); await sleep(4000); console.log('after reload', await sizes());
// highlight handles on hover: move mouse to books handle
const rb = await rect('#rz-books'); await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: rb[0] + 4, y: rb[1] + 300 }); await sleep(300);
await shot('be11-main-handles-resized.png');
await ev(`(()=>{window.__log=[]; for (const t of ['pointerdown','pointerup','dblclick']) document.addEventListener(t, e => window.__log.push(t+':'+(e.target.id||e.target.className)), true);})()`);
for (const h of ['#rz-books', '#rz-side', '#ask-resize', '#rz-words']) { const r0 = await rect(h); console.log(h, 'rect', r0, 'at centre:', await ev(`(()=>{const e=document.elementFromPoint(${r0[0]+r0[2]/2}, ${r0[1]+r0[3]/2}); return e.id||e.className})()`)); await dbl(h); console.log('events', await ev(`JSON.stringify(window.__log)`)); await ev('window.__log=[]'); console.log('reset', h, await sizes(), await ev(`JSON.stringify(Object.keys(localStorage).filter(k=>k.startsWith('bible_')))`)); }
 await dbl('#ask-resize'); await dbl('#rz-words'); console.log('after double-click resets', await sizes());
console.log('localStorage after reset', await ev(`JSON.stringify(Object.keys(localStorage).filter(k=>k.startsWith('bible_')))`));
// scrollbars
console.log('scroll', await ev(`JSON.stringify(['#rail','#reader-body','#xref-body','#words-body','#ask-out'].map(s=>{const e=document.querySelector(s); return s+':'+getComputedStyle(e).overflowY+' '+(e.scrollHeight>e.clientHeight?'scrolls':'fits')}))`));
if (errors.length) console.log('errors', errors);
ws.close(); chrome.kill(); process.exit(0);
