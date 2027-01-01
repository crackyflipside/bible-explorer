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
const tabs = () => ev(`[...document.querySelectorAll('#ref-tabs button')].map(b=>b.textContent+(b.classList.contains('on')?'*':'')+(b.dataset.none?'(faded)':'')).join(' | ')`);
await send('Runtime.enable'); await send('Page.enable');
await send('Emulation.setDeviceMetricsOverride', { width: 1600, height: 950, deviceScaleFactor: 1, mobile: false });
await send('Page.navigate', { url: 'http://127.0.0.1:8797/#ref=Acts%2013' }); await sleep(3500);
// reference reader (no map)
await ev(`BERef.open({id:'person:job', type:'Person'})`); await sleep(2500);
console.log('reader Job tabs:', await tabs(), '| back visible:', await ev(`getComputedStyle(document.querySelector('#ref-mapback')).display`), '| arrows:', await ev(`!!document.querySelector('#ref-back,#ref-fwd')`));
await shot('be8-ref-reader-dictionaries-first.png');
await ev(`BERef.close()`);
// map
await ev('document.querySelector("#map-btn").click()'); await sleep(3500);
await ev(`(()=>{const s=document.querySelector('#map-journey'); s.value='journey:paul-1'; s.dispatchEvent(new Event('change'));})()`); await sleep(3500);
await ev(`(()=>{const r=[...document.querySelectorAll('#map-jinfo .stoprow')].find(r=>r.textContent.includes('Antioch (Pisidia)')); r && r.querySelector('b.stopname').click();})()`); await sleep(2500);
await shot('be8-journey-stop-expanded.png');
await ev(`document.querySelector('#map-jinfo .stoprow.open [data-viewmore]').click()`); await sleep(3500);
console.log('View more tabs:', await tabs(), '| back visible:', await ev(`getComputedStyle(document.querySelector('#ref-mapback')).display`), '| drawer header rows:', await ev(`document.querySelectorAll('#map-drawer > .md-h').length`));
await shot('be8-viewmore-drawer-details.png');
await ev(`document.querySelector('#ref-tabs [data-rtab=studybible]')?.click()`); await sleep(2500);
await shot('be8-viewmore-drawer-studybible.png');
await ev(`document.querySelector('#ref-mapback').click()`); await sleep(800);
console.log('after back: drawer hidden=', await ev(`document.querySelector('#map-drawer').hidden`), '| stop rows=', await ev(`document.querySelectorAll('#map-jinfo .stoprow').length`));
// place card Jerusalem
await ev(`(()=>{const i=document.querySelector('#map-q'); i.value='Jerusalem · place:jerusalem'; i.dispatchEvent(new Event('change'));})()`); await sleep(3000);
console.log('place card buttons:', await ev(`[...document.querySelectorAll('#map-side .refbtn')].map(b=>b.textContent).join(' | ')`));
await shot('be8-place-card-reference-wikipedia.png');
await ev(`[...document.querySelectorAll('#map-side .refbtn')].find(b=>b.textContent==='Reference').click()`); await sleep(3500);
console.log('place card Reference tabs:', await tabs());
await ev(`document.querySelector('#ref-tabs [data-rtab=studybible]')?.click()`); await sleep(2500);
const imgOk = await ev(`Promise.all([...document.querySelectorAll('#ref-body .mcard img')].slice(0,6).map(i => i.complete && i.naturalWidth > 0))`);
console.log('study images loaded:', JSON.stringify(imgOk), '| chart cards:', await ev(`document.querySelectorAll('#ref-body .mcard.sbchart').length`));
await ev(`(()=>{const m=[...document.querySelectorAll('#ref-body .mcard[data-media] img')].find(i=>i.naturalWidth>0); m && m.closest('.mcard').click();})()`); await sleep(1500);
console.log('image view:', await ev(`document.querySelectorAll('#ref-body .sbview img').length`), await ev(`(()=>{const i=document.querySelector('#ref-body .sbview img'); return i ? i.naturalWidth : 0})()`));
await shot('be8-drawer-esv-map.png');
if (errors.length) console.log('errors', errors);
ws.close(); chrome.kill(); process.exit(0);
