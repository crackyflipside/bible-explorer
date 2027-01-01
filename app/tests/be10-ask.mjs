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

const PORT = process.env.TPORT || '8799';
await send('Page.navigate', { url: `http://127.0.0.1:${PORT}/` }); await sleep(3500);
await ev(`BERef.open({id:'place:capernaum', name:'Capernaum', type:'Place', tab:''})`); await sleep(2000);
await ev(`(()=>{const q=document.querySelector('#sm-q'); q.value='Where was Capernaum, and do the sources agree on the site?'; document.querySelector('#sm-go').click();})()`);
let t0 = Date.now(), done = false;
while (Date.now() - t0 < 420000) { await sleep(3000); const st = await ev(`(()=>{const o=document.querySelector('#sm-out'); return o ? (o.querySelector('.ans')&&!o.querySelector('#sm-wait') ? 'done' : (document.querySelector('#sm-wait')?.textContent||'')) : 'none'})()`); if (st === 'done') { done = true; break; } }
console.log('done:', done, Math.round((Date.now()-t0)/1000)+'s');
await ev(`document.querySelector('#sm-out').scrollIntoView()`); await sleep(500);
console.log(await ev(`document.querySelector('#sm-out').innerText.slice(0,1800)`));
const s = await send('Page.captureScreenshot', { format: 'png' }); fs.writeFileSync('./shots/be10-entity-ask-capernaum.png', Buffer.from(s.result.data, 'base64'));
// tab switch keeps the answer; source chip jumps to that dictionary
await ev(`document.querySelector('#ref-tabs button[data-rtab=isbe]').click()`); await sleep(1200);
await ev(`document.querySelector('#ref-tabs button[data-rtab=summary]').click()`); await sleep(1500);
console.log('answer kept after tab switch:', await ev(`!!document.querySelector('#sm-out .ans')`));
await ev(`document.querySelector('a.chip[data-askentry]')?.click()`); await sleep(1500);
console.log('chip jump active tab:', await ev(`document.querySelector('#ref-tabs button.on')?.textContent`));
if (errors.length) console.log('errors', errors);
ws.close(); chrome.kill(); process.exit(0);
