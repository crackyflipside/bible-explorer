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

// 1. reference reader for Paul
await ev(`BERef.open({id:'person:paul', type:'Person'})`); await sleep(2500);
console.log('ref header buttons:', await ev(`[...document.querySelectorAll('#ref-panel .ph button')].map(b=>b.id+':'+b.textContent).join(' | ')`));
console.log('ref tabs:', await ev(`[...document.querySelectorAll('#ref-tabs button')].map(b=>b.textContent+(b.classList.contains('on')?'*':'')).join(' | ')`));
console.log('why lines:', await ev(`[...document.querySelectorAll('#ref-panel details.why')].map(d=>d.open+' '+d.querySelector('summary').textContent.slice(0,60)).join(' || ')`));
await shot('be8-ref-reader-dictionaries-first.png');
await ev(`document.querySelector('#ref-wiki').click()`); await sleep(3500);
console.log('after Wikipedia button: title=', await ev(`document.querySelector('#ref-title').textContent`), '| tabs=', await ev(`[...document.querySelectorAll('#ref-tabs button')].map(b=>b.textContent+(b.classList.contains('on')?'*':'')).join(' | ')`));
console.log('why article:', await ev(`[...document.querySelectorAll('#ref-panel details.why')].map(d=>'open='+d.open+' '+d.querySelector('summary').textContent.slice(0,70)).join(' || ')`));
await shot('be8-ref-reader-wikipedia-separate.png');
await ev(`document.querySelector('#ref-tabs [data-rtab=studybible]')?.click()`); await sleep(2500);
console.log('study tab:', await ev(`document.querySelector('#ref-body').textContent.slice(0,200)`));
await shot('be8-ref-reader-studybible-tab.png');
await ev(`BERef.close()`);

// 2. map journey
await ev('document.querySelector("#map-btn").click()'); await sleep(3500);
await ev(`(()=>{const s=document.querySelector('#map-journey'); s.value='journey:paul-1'; s.dispatchEvent(new Event('change'));})()`); await sleep(3500);
console.log('stop rows:', await ev(`document.querySelectorAll('#map-jinfo .stoprow').length`), '| journey select:', await ev(`document.querySelector('#map-journey')?.value`));
await ev(`(()=>{const r=[...document.querySelectorAll('#map-jinfo .stoprow')].find(r=>r.textContent.includes('Antioch (Pisidia)')); r && r.querySelector('b.stopname').click();})()`); await sleep(2500);
console.log('expanded:', await ev(`(()=>{const x=document.querySelector('#map-jinfo .stoprow.open .stopexp'); return x ? x.textContent.replace(/\\s+/g,' ').slice(0,300) : 'none'})()`));
console.log('map visible:', await ev(`!document.querySelector('#map-panel').hidden`), '| hash:', await ev('location.hash'));
await shot('be8-journey-stop-expanded.png');
await ev(`document.querySelector('#map-jinfo .stoprow.open [data-viewmore]').click()`); await sleep(3500);
console.log('drawer open:', await ev(`!document.querySelector('#map-drawer').hidden`), '| hosted:', await ev(`document.querySelector('#ref-panel').classList.contains('hosted')`), '| parent:', await ev(`document.querySelector('#ref-panel').parentElement.id`));
console.log('drawer tabs:', await ev(`[...document.querySelectorAll('#ref-tabs button')].map(b=>b.textContent+(b.classList.contains('on')?'*':'')).join(' | ')`));
console.log('drawer back:', await ev(`document.querySelector('#ref-mapback').textContent`), '| ref back/fwd:', await ev(`!!document.querySelector('#ref-back,#ref-fwd')`));
await shot('be8-viewmore-drawer-details.png');
await ev(`document.querySelector('#ref-tabs [data-rtab=studybible]')?.click()`); await sleep(2500);
await shot('be8-viewmore-drawer-studybible.png');
await shot('be8-viewmore-drawer-studybible.png');
console.log('details tab present:', await ev(`!!document.querySelector('#ref-tabs [data-rtab=details]')`));
await ev(`document.querySelector('#ref-tabs [data-rtab=details]')?.click()`); await sleep(2000);
console.log('details text:', await ev(`document.querySelector('#ref-body').textContent.replace(/\\s+/g,' ').slice(0,260)`));
await shot('be8-viewmore-drawer-details.png');
await ev(`document.querySelector('#ref-mapback').click()`); await sleep(800);
console.log('after back: drawer hidden=', await ev(`document.querySelector('#map-drawer').hidden`), '| ref parent=', await ev(`document.querySelector('#ref-panel').parentElement.tagName`), '| stop list rows=', await ev(`document.querySelectorAll('#map-jinfo .stoprow').length`), '| map visible=', await ev(`!document.querySelector('#map-panel').hidden`));
// verse ref in expanded row
await ev(`document.querySelector('#map-jinfo .stoprow.open a.vlink')?.click()`); await sleep(2000);
console.log('verse in drawer:', await ev(`!document.querySelector('#map-drawer').hidden`) , '|', await ev(`document.querySelector('#ref-body').textContent.replace(/\\s+/g,' ').slice(0,200)`));
await shot('be8-drawer-verse.png');
if (errors.length) console.log('errors', errors);
ws.close(); chrome.kill(); process.exit(0);
