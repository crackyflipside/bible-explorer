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
const mouse = (type, x, y) => send('Input.dispatchMouseEvent', { type, x, y, button: 'left' });
await send('Page.navigate', { url: 'http://127.0.0.1:8797/#ref=Exodus%203' }); await sleep(3000);
await ev('BERef.openEntry(3966)'); await sleep(1500);
const r = await ev(`(()=>{const a=[...document.querySelectorAll('#ref-panel a.bref')].find(a=>a.getBoundingClientRect().width>0); if(!a) return null; a.scrollIntoView({block:'center'}); const b=a.getBoundingClientRect(); return [b.left+b.width/2,b.top+b.height/2,a.textContent,a.dataset.osis]})()`);
console.log('dict verse link:', r);
if (r) { await mouse('mouseMoved', r[0] + 60, r[1] + 60); await mouse('mouseMoved', r[0], r[1]); await sleep(1300);
  console.log('preview:', await ev(`(()=>{const p=document.querySelector('#vprev'); return p && !p.hidden ? p.textContent : 'none'})()`)); }
const s = await send('Page.captureScreenshot', { format: 'png' }); fs.writeFileSync('./shots/be8-dictionary-verse-preview.png', Buffer.from(s.result.data, 'base64'));
// map place card verses
await ev('document.querySelector("#map-btn").click()'); await sleep(3500);
await ev(`(()=>{const i=document.querySelector('#map-q'); i.value='Jerusalem · place:jerusalem'; i.dispatchEvent(new Event('change'));})()`); await sleep(2500);
console.log('place verses label:', await ev(`(()=>{const h=[...document.querySelectorAll('#map-side h4')].find(h=>h.textContent.startsWith('Verses')); return h ? h.textContent + ' | ' + (h.nextElementSibling?.textContent||'').slice(0,120) : 'no verses heading'})()`));
if (errors.length) console.log('errors', errors);
ws.close(); chrome.kill(); process.exit(0);
