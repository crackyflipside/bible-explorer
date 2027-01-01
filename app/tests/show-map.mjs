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
await ev(`localStorage.clear()`);
await send('Page.reload'); await sleep(4000);
await ev('document.querySelector("#map-btn").click()'); await sleep(3000);
if (await ev(`document.querySelector('#map-panel').classList.contains('docked')`)) { await ev(`document.querySelector('#map-dock').click()`); await sleep(2500); }
console.log('docked:', await ev(`document.querySelector('#map-panel').classList.contains('docked')`));
await ev(`document.querySelector('#map-seg button[data-g=satellite]')?.click()`); await sleep(5000);
await ev(`(()=>{const s=document.querySelector('#map-journey'); s.value='journey:paul-2'; s.dispatchEvent(new Event('change'));})()`); await sleep(5000);
const STOP = process.env.STOP || 'Athens';
await ev(`(()=>{const r=[...document.querySelectorAll('#map-jinfo .stoprow')].find(r=>r.querySelector('.stopname')?.textContent.includes(${JSON.stringify(STOP)})); r && r.querySelector('b.stopname').click();})()`); await sleep(3500);
console.log('expanded:', await ev(`(()=>{const x=document.querySelector('#map-jinfo .stoprow.open .stopexp'); return x ? x.textContent.replace(/\\s+/g,' ').slice(0,300) : 'none'})()`));
await ev(`document.querySelector('#map-jinfo .stoprow.open [data-viewmore]')?.click()`); await sleep(5000);
console.log('drawer tabs:', await ev(`[...document.querySelectorAll('#map-drawer #ref-tabs button')].map(b=>b.textContent+(b.classList.contains('on')?'*':'')).join(' | ')`));
await ev(`document.querySelector('#map-drawer #ref-tabs [data-rtab=${JSON.stringify(process.env.TAB||'summary')}]')?.click()`); await sleep(5000);
console.log('active tab:', await ev(`[...document.querySelectorAll('#map-drawer #ref-tabs button.on')].map(b=>b.textContent).join()`));
if (process.env.FIT) { await ev(`document.querySelector('#map-fit').click()`); await sleep(4000); }
if (process.env.ZOOMOUT) { for (let i=0;i<+process.env.ZOOMOUT;i++){ await ev(`document.querySelector('.leaflet-control-zoom-out').click()`); await sleep(1500);} }
if (process.env.PAN) { const [dx,dy]=process.env.PAN.split(',').map(Number); const r=await ev(`(()=>{const b=document.querySelector('#map-panel .leaflet-container').getBoundingClientRect(); return [b.left+b.width/2,b.top+b.height/2]})()`); await send('Input.dispatchMouseEvent',{type:'mousePressed',x:r[0],y:r[1],button:'left',clickCount:1}); for(let k=1;k<=10;k++){await send('Input.dispatchMouseEvent',{type:'mouseMoved',x:r[0]+dx*k/10,y:r[1]+dy*k/10,button:'left'}); await sleep(40);} await send('Input.dispatchMouseEvent',{type:'mouseReleased',x:r[0]+dx,y:r[1]+dy,button:'left',clickCount:1}); await sleep(3000); }
await send('Input.dispatchMouseEvent',{type:'mouseMoved',x:20,y:600}); await sleep(800);
await sleep(2000);
await shot(process.env.OUT || 'show-map-probe2.png');
if (errors.length) console.log('errors', errors);
ws.close(); chrome.kill(); process.exit(0);
