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
await send('Runtime.enable'); await send('Page.enable');
await send('Emulation.setDeviceMetricsOverride', { width: 1600, height: 950, deviceScaleFactor: 1, mobile: false });
await send('Page.navigate', { url: 'http://127.0.0.1:8797/#ref=Acts%2013' }); await sleep(3500);
await ev('document.querySelector("#map-btn").click()'); await sleep(3500);
await ev(`(()=>{const i=document.querySelector('#map-q'); i.value='Jerusalem · place:jerusalem'; i.dispatchEvent(new Event('change'));})()`); await sleep(3000);
console.log('place card buttons:', await ev(`[...document.querySelectorAll('#map-side .refbtn')].map(b=>b.textContent).join(' | ')`));
await shot('be8-place-card-reference-wikipedia.png');
// Reference button on place card
await ev(`[...document.querySelectorAll('#map-side .refbtn')].find(b=>b.textContent==='Reference').click()`); await sleep(3500);
const st = () => ev(`JSON.stringify({drawer:!document.querySelector('#map-drawer').hidden, hosted:document.querySelector('#ref-panel').classList.contains('hosted'), map:!document.querySelector('#map-panel').hidden, globalDrawer: document.querySelector('#drawer') ? !document.querySelector('#drawer').hidden : null, title:document.querySelector('#ref-title').textContent, tabs:[...document.querySelectorAll('#ref-tabs button')].map(b=>b.textContent+(b.classList.contains('on')?'*':'')).join(' | ')})`);
console.log('Reference button:', await st());
// verse link inside dictionary entry
console.log('dict verse links:', await ev(`document.querySelectorAll('#ref-body a.bref').length`));
await ev(`document.querySelector('#ref-body a.bref')?.click()`); await sleep(2000);
console.log('after dict verse click:', await st(), '| body:', await ev(`document.querySelector('#ref-body').textContent.replace(/\\s+/g,' ').slice(0,120)`));
await shot('be8-drawer-dict-verse.png');
// Wikipedia button on card
await ev(`document.querySelector('#ref-mapback').click()`); await sleep(500);
await ev(`[...document.querySelectorAll('#map-side .refbtn')].find(b=>b.textContent==='Wikipedia').click()`); await sleep(4000);
console.log('Wikipedia button:', await st());
// ontology chip
await ev(`document.querySelector('#ref-mapback').click()`); await sleep(500);
await ev(`document.querySelector('#map-side a.chip.ent')?.click()`); await sleep(3500);
console.log('ontology chip:', await st());
// esv map link
await ev(`document.querySelector('#ref-mapback').click()`); await sleep(500);
console.log('esv map links:', await ev(`document.querySelectorAll('#map-side a.esvmap').length`));
await ev(`document.querySelector('#map-side a.esvmap')?.click()`); await sleep(3500);
console.log('esv map:', await st(), '| img:', await ev(`document.querySelectorAll('#ref-body .sbview img').length`));
await shot('be8-drawer-esv-map.png');
if (errors.length) console.log('errors', errors);
ws.close(); chrome.kill(); process.exit(0);
