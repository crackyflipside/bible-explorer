import { spawn } from 'node:child_process'; import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const prof = fs.mkdtempSync(path.join(os.tmpdir(), 'bshow-'));
const chrome = spawn('google-chrome', ['--headless=new', '--no-sandbox', '--disable-gpu', '--remote-debugging-port=0', '--user-data-dir=' + prof, '--no-first-run', '--window-size=1920,1080', 'about:blank']);
console.log('chrome pid', chrome.pid);
let port; for (let i = 0; i < 100 && !port; i++) { await sleep(100); try { port = fs.readFileSync(path.join(prof, 'DevToolsActivePort'), 'utf8').split('\n')[0]; } catch {} }
const page = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find(t => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
let id = 0; const pending = new Map(); const errors = [];
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } if (m.method === 'Runtime.exceptionThrown') errors.push(JSON.stringify(m.params).slice(0,200)); };
const send = (method, params = {}) => new Promise(r => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async x => { const r = await send('Runtime.evaluate', { expression: x, awaitPromise: true, returnByValue: true }); if (r.result?.exceptionDetails) errors.push(JSON.stringify(r.result.exceptionDetails).slice(0,200)); return r.result?.result?.value; };
const shot = async n => { const s = await send('Page.captureScreenshot', { format: 'png' }); fs.writeFileSync('./shots/' + n, Buffer.from(s.result.data, 'base64')); };
await send('Runtime.enable'); await send('Page.enable');
await send('Emulation.setDeviceMetricsOverride', { width: +(process.env.W||1600), height: +(process.env.H||1000), deviceScaleFactor: 1, mobile: false });
await send('Page.navigate', { url: 'http://127.0.0.1:8797/' }); await sleep(4000);
await ev(`localStorage.clear()`);
const mode = process.env.MODE || 'ai';
if (mode === 'ai') await ev(`localStorage.setItem('bible_ask_h', '${process.env.ASKH || 720}')`);
if (mode === 'reader') await ev(`localStorage.setItem('bible_ask_h', '${process.env.ASKH || 150}')`);
await ev(`(()=>{const L=JSON.parse(process.env.LS||'{}'); for(const k in L) localStorage.setItem(k,L[k]);})()`);
await send('Page.reload'); await sleep(4000);
if (mode === 'ai') {
  await ev(`(()=>{const i=document.querySelector('#ref-input'); i.value='Hebrews 7'; i.form.requestSubmit();})()`); await sleep(3000);
  const cid = process.env.CID;
  await ev(`(()=>{const s=document.querySelector('#ask-convs'); const o=[...s.options].find(o=>o.value.startsWith(${JSON.stringify(cid)})); if(o){s.value=o.value; s.dispatchEvent(new Event('change'));} return o?o.value:'none';})()`).then(v=>console.log('conv', v));
  await sleep(3000);
  await ev(`document.querySelector('#ask-out').scrollTop = 0`); await sleep(500);
} else {
  await ev(`(()=>{const i=document.querySelector('#ref-input'); i.value=${JSON.stringify(process.env.REF || 'Numbers 24')}; i.form.requestSubmit();})()`); await sleep(3500);
  if (process.env.SEL) { console.log('sel', await ev(`(()=>{const tr=document.querySelector('#reader-body tr[data-o=${JSON.stringify(process.env.SEL)}]'); if(tr){(tr.querySelector('td')||tr).click();} return tr?tr.dataset.o:'no';})()`)); await sleep(3000); }
  if (process.env.SCROLLTO) { await ev(`(()=>{const tr=document.querySelector('#reader-body tr[data-o=${JSON.stringify(process.env.SCROLLTO)}]'); const rb=document.querySelector('#reader-body'); if(tr){rb.scrollTop += tr.getBoundingClientRect().top - rb.getBoundingClientRect().top - 30;}})()`); await sleep(800); }
}
if (process.env.SMALLINPUT) { await ev(`document.documentElement.style.setProperty('--ask-input-h','46px')`); await sleep(500); }
await ev(`document.querySelector('#ask-out').scrollTop = 0`);
await send('Input.dispatchMouseEvent',{type:'mouseMoved',x:5,y:995}); await sleep(500);
await shot(process.env.OUT);
console.log('heights', await ev(`JSON.stringify({ask: document.querySelector('#ask-panel').getBoundingClientRect().height, reader: document.querySelector('#reader').getBoundingClientRect().height})`));
if (errors.length) console.log('errors', errors.length);
ws.close(); chrome.kill(); process.exit(0);
