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
await send('Page.navigate', { url: 'http://127.0.0.1:8797/#ref=Acts%2013' }); await sleep(4000);
await ev('localStorage.clear()'); await send('Page.reload'); await sleep(4000);
await ev('document.querySelector("#map-btn").click()'); await sleep(3500);
await ev(`(()=>{const s=document.querySelector('#map-journey'); s.value='journey:paul-1'; s.dispatchEvent(new Event('change'));})()`); await sleep(3000);
const ms = async () => JSON.stringify({ docked: await ev(`document.querySelector('#map-panel').classList.contains('docked')`), mapPanel: (await rect('#map-panel'))[2], leaflet: (await rect('#map-leaflet'))[2], side: (await rect('.mapside'))[2],
  leafletSize: await ev(`(()=>{const s=BEMap && null; const c=document.querySelector('#map-leaflet'); return c.clientWidth+'x'+c.clientHeight})()`),
  handles: await ev(`JSON.stringify(['#map-resize','#mapside-resize'].map(s=>{const e=document.querySelector(s); const r=e.getBoundingClientRect(); const b=getComputedStyle(e,'::before'); return s+' '+Math.round(r.left)+','+Math.round(r.top)+' cursor='+getComputedStyle(e).cursor+' hit='+b.width}))`) });
console.log('initial', await ms());
await drag('#map-resize', 150, 0); console.log('map left edge +150 (shrink)', await ms());
await drag('#mapside-resize', -120, 0); console.log('side list +120', await ms());
console.log('ls', await ev(`JSON.stringify(Object.fromEntries(Object.keys(localStorage).filter(k=>/map/.test(k)).map(k=>[k,localStorage.getItem(k)])))`));
for (const h of ['#map-resize', '#mapside-resize']) { const r = await rect(h); await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: r[0] + (h==='#mapside-resize'?0:4), y: r[1] + 300 }); }
await sleep(300);
await shot('be11-map-handles-resized.png');
await send('Page.reload'); await sleep(4000);
await ev('document.querySelector("#map-btn").click()'); await sleep(3500);
await ev(`(()=>{const s=document.querySelector('#map-journey'); s.value='journey:paul-1'; s.dispatchEvent(new Event('change'));})()`); await sleep(3000);
console.log('after reload', await ms());
for (const h of ['#map-resize', '#mapside-resize']) { await dbl(h); console.log('reset', h, await ms()); }
console.log('stop list scroll:', await ev(`(()=>{const e=document.querySelector('#map-side'); return getComputedStyle(e).overflowY+' '+(e.scrollHeight>e.clientHeight?'scrolls':'fits')})()`));
if (errors.length) console.log('errors', errors);
ws.close(); chrome.kill(); process.exit(0);
