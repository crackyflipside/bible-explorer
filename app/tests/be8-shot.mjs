// BE-8 screenshots: ESV default + divine names + ESV xref preview; Ask and Map panels resized.
import { spawn } from 'node:child_process'; import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path';
const outDir = process.argv[2] || './shots'; const sleep = ms => new Promise(r => setTimeout(r, ms));
const prof = fs.mkdtempSync(path.join(os.tmpdir(), 'bshoot-'));
const chrome = spawn('google-chrome', ['--headless=new', '--no-sandbox', '--disable-gpu', '--hide-scrollbars', '--remote-debugging-port=0', '--user-data-dir=' + prof, '--no-first-run', 'about:blank']);
let port; for (let i = 0; i < 100 && !port; i++) { await sleep(100); try { port = fs.readFileSync(path.join(prof, 'DevToolsActivePort'), 'utf8').split('\n')[0]; } catch {} }
const page = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find(t => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
let id = 0; const pending = new Map(); const errors = [];
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
  if (m.method === 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails?.exception?.description);
  if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') errors.push(m.params.args.map(a => a.value).join(' ')); };
const send = (method, params = {}) => new Promise(r => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async x => { const r = await send('Runtime.evaluate', { expression: x, awaitPromise: true, returnByValue: true }); if (r.result?.exceptionDetails) errors.push(JSON.stringify(r.result.exceptionDetails).slice(0, 300)); return r.result?.result?.value; };
await send('Runtime.enable'); await send('Page.enable');
await send('Emulation.setDeviceMetricsOverride', { width: 1600, height: 950, deviceScaleFactor: 1, mobile: false });
const go = async (url, wait) => { await send('Page.navigate', { url: 'about:blank' }); await sleep(200); await send('Page.navigate', { url }); for (let i = 0; i < 60; i++) { await sleep(400); try { if (await ev(wait)) return true; } catch {} } return false; };
const shot = async n => { const s = await send('Page.captureScreenshot', { format: 'png' }); fs.writeFileSync(path.join(outDir, n + '.png'), Buffer.from(s.result.data, 'base64')); console.log('saved', n); };
const mouse = (type, x, y, extra = {}) => send('Input.dispatchMouseEvent', { type, x, y, button: 'left', clickCount: 1, ...extra });
async function drag(x1, y1, x2, y2) { await mouse('mouseMoved', x1, y1); await mouse('mousePressed', x1, y1); for (let i = 1; i <= 10; i++) { await mouse('mouseMoved', x1 + (x2 - x1) * i / 10, y1 + (y2 - y1) * i / 10, { button: 'left' }); await sleep(40); } await mouse('mouseReleased', x2, y2); }
const base = 'http://127.0.0.1:8797/';
const only = process.argv[3] || 'all';

if (only === 'all' || only === 'reader') {
  await go(base, 'document.querySelector("table.rd tr[data-o]")');
  await ev('localStorage.clear()');
  await go(base + '#ref=Exodus%203&sel=Exod.3.15', 'document.querySelector("table.rd tr[data-o]") && document.querySelector("#xref-body .xr")');
  await sleep(800);
  console.log('reader cols:', await ev('[...document.querySelectorAll("table.rd thead th")].map(t=>t.textContent.trim()).join(" | ")'));
  console.log('names checked:', await ev('document.querySelector("#names-box").checked'), 'tr boxes:', await ev('[...document.querySelectorAll("#tr-boxes input")].map(i=>i.value+(i.checked?"*":"")).join(",")'));
  console.log('xref label:', await ev('document.querySelector("#xref-body .dim")?.textContent'));
  const r = await ev('(()=>{const a=document.querySelector("#xref-body a.r"); const b=a.getBoundingClientRect(); return [b.left+b.width/2, b.top+b.height/2, a.textContent]})()');
  console.log('hover target', r);
  await mouse('mouseMoved', r[0] - 30, r[1] + 40); await mouse('mouseMoved', r[0], r[1]); await sleep(1200);
  console.log('preview:', await ev('(()=>{const p=document.querySelector("#vprev"); return p && !p.hidden ? p.textContent : "none"})()'));
  await shot('be8-esv-default-names-xref-preview');
}
if (only === 'all' || only === 'ask') {
  await go(base + '#ref=John%203', 'document.querySelector("table.rd tr[data-o]")');
  const h0 = await ev('document.querySelector("#ask-panel").getBoundingClientRect().height');
  const hd = await ev('(()=>{const b=document.querySelector("#ask-resize").getBoundingClientRect(); return [b.left+b.width/2, b.top+b.height/2]})()');
  await drag(hd[0], hd[1], hd[0], hd[1] - 260); await sleep(500);
  const h1 = await ev('document.querySelector("#ask-panel").getBoundingClientRect().height');
  console.log('ask height before/after drag:', h0, h1, 'saved:', await ev('localStorage.getItem("bible_ask_h")'), 'input h:', await ev('document.querySelector("#ask-input").getBoundingClientRect().height'));
  await ev(`(()=>{const o=document.querySelector('#ask-out'); o.innerHTML='<div class="turn user"><div class="who">You</div><div class="qt">What does John 3:16 say about God?</div></div><div class="turn ai"><div class="who">AI</div><div class="ans">(sample text: the answer area grows when the Ask panel is made taller) <a class="cite" data-ref="John 3:16">[John 3:16]</a></div></div>'; return o.children.length;})()`).then(n => console.log('sample inserted, children:', n));
  await shot('be8-ask-panel-resized');
  // reload keeps size
  await go(base, 'document.querySelector("table.rd tr[data-o]")'); await sleep(500);
  console.log('ask height after reload:', await ev('document.querySelector("#ask-panel").getBoundingClientRect().height'));
  // double-click resets
  const hd2 = await ev('(()=>{const b=document.querySelector("#ask-resize").getBoundingClientRect(); return [b.left+b.width/2, b.top+b.height/2]})()');
  await mouse('mousePressed', hd2[0], hd2[1], { clickCount: 1 }); await mouse('mouseReleased', hd2[0], hd2[1], { clickCount: 1 });
  await mouse('mousePressed', hd2[0], hd2[1], { clickCount: 2 }); await mouse('mouseReleased', hd2[0], hd2[1], { clickCount: 2 }); await sleep(300);
  console.log('ask height after dblclick:', await ev('document.querySelector("#ask-panel").getBoundingClientRect().height'), 'saved:', await ev('localStorage.getItem("bible_ask_h")'));
}
if (only === 'all' || only === 'map') {
  await go(base + '#ref=Acts%2027', 'document.querySelector("table.rd tr[data-o]")');
  await ev('document.querySelector("#map-btn") && document.querySelector("#map-btn").click()'); await sleep(4000);
  if (process.env.MAP_FULL) { await ev(`(()=>{const p=document.querySelector('#map-panel'); if (p.classList.contains('docked')) document.querySelector('#map-dock').click();})()`); await sleep(2500); }
  if (process.env.MAP_PLACE) { await ev(`(()=>{const i=document.querySelector('#map-q'); i.value=${JSON.stringify(process.env.MAP_PLACE)}; i.dispatchEvent(new Event('change'));})()`); await sleep(2500); }
  const info = () => ev('(()=>{const p=document.querySelector("#map-panel"); if(!p) return "no map"; const b=p.getBoundingClientRect(); const m=window.BEMap; return JSON.stringify({docked:p.classList.contains("docked"), left:Math.round(b.left), width:Math.round(b.width), savedD:localStorage.getItem("bible_map_w_docked"), savedF:localStorage.getItem("bible_map_w_full")})})()');
  console.log('map before:', await info());
  const hd = await ev('(()=>{const b=document.querySelector("#map-resize").getBoundingClientRect(); return [b.left+b.width/2, b.top+300]})()');
  const dx = process.env.MAP_FULL ? 350 : -300;
  await drag(Math.max(hd[0], 2), hd[1], Math.max(hd[0], 2) + dx, hd[1]); await sleep(2500);
  console.log('map after drag', dx, ':', await info());
  await shot(process.env.MAP_FULL ? 'be8-map-full-resized' : 'be8-map-panel-resized');
}
if (errors.length) console.log('JS errors:', errors.join(' | ').slice(0, 1500));
ws.close(); chrome.kill(); process.exit(0);
