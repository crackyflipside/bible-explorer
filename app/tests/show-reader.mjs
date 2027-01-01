import { spawn } from 'node:child_process'; import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const prof = fs.mkdtempSync(path.join(os.tmpdir(), 'bshow-'));
const chrome = spawn('google-chrome', ['--headless=new', '--no-sandbox', '--disable-gpu', '--remote-debugging-port=0', '--user-data-dir=' + prof, '--no-first-run', '--window-size=1600,1000', 'about:blank']);
console.log('chrome pid', chrome.pid);
let port; for (let i = 0; i < 100 && !port; i++) { await sleep(100); try { port = fs.readFileSync(path.join(prof, 'DevToolsActivePort'), 'utf8').split('\n')[0]; } catch {} }
const page = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find(t => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
let id = 0; const pending = new Map(); const errors = [];
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } if (m.method === 'Runtime.exceptionThrown') errors.push(JSON.stringify(m.params).slice(0,300)); };
const send = (method, params = {}) => new Promise(r => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async x => { const r = await send('Runtime.evaluate', { expression: x, awaitPromise: true, returnByValue: true }); if (r.result?.exceptionDetails) errors.push(JSON.stringify(r.result.exceptionDetails).slice(0,300)); return r.result?.result?.value; };
const shot = async n => { const s = await send('Page.captureScreenshot', { format: 'png' }); fs.writeFileSync('./shots/' + n, Buffer.from(s.result.data, 'base64')); };
await send('Runtime.enable'); await send('Page.enable');
await send('Emulation.setDeviceMetricsOverride', { width: 1600, height: 1000, deviceScaleFactor: 1, mobile: false });
await send('Page.navigate', { url: 'http://127.0.0.1:8797/' }); await sleep(4000);
await ev(`localStorage.clear()`); await ev(`(()=>{const L=JSON.parse(process.env.LS||'{}'); for(const k in L) localStorage.setItem(k,L[k]);})()`);
const ref = process.env.REF || 'Numbers 24';
await send("Page.reload"); await sleep(4000);
await send('Page.navigate', { url: 'http://127.0.0.1:8797/#ref=' + encodeURIComponent(ref) }); await ev(`(()=>{const i=document.querySelector('#ref-input'); i.value=${JSON.stringify(ref)}; i.form.requestSubmit();})()`); await sleep(4000);
console.log('boxes:', await ev(`[...document.querySelectorAll('#reader-head input[type=checkbox], header input[type=checkbox]')].map(i=>(i.id||'')+':'+(i.parentElement.textContent.trim())+'='+i.checked).join(' | ')`));
console.log('sel result', await ev(`(()=>{const SEL=${JSON.stringify(process.env.SEL||'')}; if(!SEL) return 'none'; const tr=[...document.querySelectorAll('#reader-body tr')].find(t=>t.dataset.o && t.dataset.o.endsWith('.'+SEL)); if(tr){const c=tr.querySelector('td')||tr; c.click(); tr.scrollIntoView({block:'center'});} return tr?tr.dataset.o:'no';})()`));
const SEL = null;
if (SEL) { await ev(`(()=>{const tr=[...document.querySelectorAll('#reader-body tr')].find(t=>t.dataset.o && t.dataset.o.endsWith('.'+${JSON.stringify(SEL)})); if(tr){const c=tr.querySelector('td')||tr; c.click(); tr.scrollIntoView({block:'center'});} return tr?tr.dataset.o:'no';})()`); await sleep(3000); }
await send('Input.dispatchMouseEvent',{type:'mouseMoved',x:5,y:995}); await sleep(500);
if (process.env.SCROLLTO) { await ev(`(()=>{const tr=document.querySelector('#reader-body tr[data-o=${JSON.stringify(process.env.SCROLLTO)}]'); const rb=document.querySelector('#reader-body'); if(tr){rb.scrollTop += tr.getBoundingClientRect().top - rb.getBoundingClientRect().top - (+(process.env.SCROLLPAD||10));}})()`); await sleep(800); }
if (process.env.HOVER) { const r=await ev(`(()=>{const tr=document.querySelector('#reader-body tr[data-o=${JSON.stringify(process.env.HOVER)}]'); const c=[...tr.querySelectorAll('.dnc')].find(x=>x.textContent.includes(process.env.HOVERNAME||'')); if(!c) return null; const b=c.getBoundingClientRect(); return [b.left+b.width/2,b.top+b.height/2, c.title]})()`); console.log('hover', r); if(r){ await send('Input.dispatchMouseEvent',{type:'mouseMoved',x:r[0],y:r[1]}); await sleep(2500);} }
await shot(process.env.OUT || 'show-reader-probe1.png');
if (errors.length) console.log('errors', errors);
ws.close(); chrome.kill(); process.exit(0);
