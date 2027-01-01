import { spawn } from 'node:child_process'; import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const prof = fs.mkdtempSync(path.join(os.tmpdir(), 'be13-'));
const chrome = spawn('google-chrome', ['--headless=new', '--no-sandbox', '--disable-gpu', '--remote-debugging-port=0', '--user-data-dir=' + prof, '--no-first-run', 'about:blank']);
let port; for (let i = 0; i < 100 && !port; i++) { await sleep(100); try { port = fs.readFileSync(path.join(prof, 'DevToolsActivePort'), 'utf8').split('\n')[0]; } catch {} }
const page = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find(t => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
let id = 0; const pending = new Map(); const errors = [];
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } if (m.method === 'Runtime.exceptionThrown') errors.push(JSON.stringify(m.params.exceptionDetails).slice(0, 300)); };
const send = (method, params = {}) => new Promise(r => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async x => { const r = await send('Runtime.evaluate', { expression: x, awaitPromise: true, returnByValue: true }); if (r.result?.exceptionDetails) errors.push(JSON.stringify(r.result.exceptionDetails).slice(0, 300)); return r.result?.result?.value; };
await send('Emulation.setDeviceMetricsOverride', { width: 1700, height: 1000, deviceScaleFactor: 1, mobile: false });
await send('Page.navigate', { url: 'http://127.0.0.1:8797/#ref=Numbers%2024&names=1&tr=ESV' }); await sleep(5000);
console.log('header:', await ev(`document.querySelector('table.rd thead')?.innerText`));
console.log('chips:', await ev(`JSON.stringify([...document.querySelectorAll('td.dn .dnc')].slice(0,12).map(e=>e.innerText.split(String.fromCharCode(10)).join(' | ')))`));
let s = await send('Page.captureScreenshot', { format: 'png' }); fs.writeFileSync('./shots/be13b-ot.png', Buffer.from(s.result.data, 'base64'));
await send('Page.navigate', { url: 'http://127.0.0.1:8797/?p=nt#ref=Revelation%204&names=1&tr=ESV' }); await sleep(5000);
console.log('NT chips:', await ev(`JSON.stringify([...document.querySelectorAll('td.dn .dnc')].map(e=>e.innerHTML.replace(/<b>/g,'[[').replace(/<\/b>/g,']]').replace(/<[^>]+>/g,' ').replace(/\s+/g,' ').trim()))`));
s = await send('Page.captureScreenshot', { format: 'png' }); fs.writeFileSync('./shots/be13b-nt.png', Buffer.from(s.result.data, 'base64'));
// entity card for El Shaddai (checked separately, not saved)
await ev(`fetch('api/ontology/object?id=divine:kyrios').then(r=>r.json()).then(o=>{showEntity(o); return 1})`); await sleep(800);
console.log('card:', await ev(`document.querySelector('.dn-card')?.innerText.slice(0,700)`));
console.log('errors:', errors);
ws.close(); chrome.kill(); process.exit(0);
