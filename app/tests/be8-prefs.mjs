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
const go = async url => { await send('Page.navigate', { url: 'about:blank' }); await sleep(200); await send('Page.navigate', { url }); for (let i = 0; i < 40; i++) { await sleep(300); if (await ev('!!document.querySelector("table.rd tr[data-o]")')) break; } await sleep(300); };
const st = async () => ev(`JSON.stringify({cols:[...document.querySelectorAll('table.rd thead th')].map(t=>t.textContent.trim()).filter(Boolean), boxes:[...document.querySelectorAll('#tr-boxes input')].filter(i=>i.checked).map(i=>i.id||i.value), hash:location.hash, ls_tr:localStorage.getItem('bible_tr'), ls_names:localStorage.getItem('bible_names'), ls_ask:localStorage.getItem('bible_ask_h')})`);
const base = 'http://127.0.0.1:8797/';
await go(base); await ev('localStorage.clear()');
await go(base); console.log('fresh:', await st());
// user ticks KJV and unticks Divine names
await ev(`(()=>{const b=[...document.querySelectorAll('#tr-boxes input')]; b.find(i=>i.value==='KJV').click();})()`); await sleep(800);
await ev(`document.querySelector('#names-box').click()`); await sleep(800);
console.log('after KJV on, names off:', await st());
await go(base); console.log('reload no hash:', await st());
await go(base + '#ref=John%203&tr=WEB'); console.log('explicit tr=WEB:', await st());
await go(base + '#ref=John%203&names=1'); console.log('explicit names=1 (saved names off):', await st());
// ask resize persistence across window resize
await ev(`localStorage.setItem('bible_ask_h','600')`); await go(base);
const ah = () => ev('Math.round(document.querySelector("#ask-panel").getBoundingClientRect().height)');
console.log('ask h (saved 600):', await ah());
await send('Emulation.setDeviceMetricsOverride', { width: 1200, height: 600, deviceScaleFactor: 1, mobile: false }); await sleep(500);
console.log('ask h after window -> 1200x600:', await ah(), 'reader h:', await ev('Math.round(document.querySelector("#reader").getBoundingClientRect().height)'));
await send('Emulation.setDeviceMetricsOverride', { width: 1600, height: 950, deviceScaleFactor: 1, mobile: false }); await sleep(500);
console.log('ask h after window back 1600x950:', await ah());
if (errors.length) console.log('errors', errors);
ws.close(); chrome.kill(); process.exit(0);
