// BE-28 side-by-side panels. Usage: node app/tests/be28-panels.mjs <base> <prefix> [check] <base>
import { spawn } from 'node:child_process'; import fs from 'node:fs'; import path from 'node:path';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const base = process.argv[2] || 'http://127.0.0.1:8797';
const prof = 'tmp/be29-profile'; fs.rmSync(prof, { recursive: true, force: true }); fs.mkdirSync(prof);
const chrome = spawn('google-chrome', ['--headless=new', '--no-sandbox', '--disable-gpu', '--remote-debugging-port=0', '--user-data-dir=' + prof, '--no-first-run', 'about:blank'], { detached: true });
let port; for (let i = 0; i < 100 && !port; i++) { await sleep(100); try { const c = fs.readFileSync(path.join(prof, 'DevToolsActivePort'), 'utf8').split('\n')[0]; const lst = await (await fetch('http://127.0.0.1:' + c + '/json/list')).json(); if (lst.some(t => t.type === 'page')) port = c; } catch {} }
const page = (await (await fetch('http://127.0.0.1:' + port + '/json/list')).json()).find(t => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
let id = 0; const pending = new Map(); const errors = [];
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } if (m.method === 'Runtime.exceptionThrown') errors.push(JSON.stringify(m.params.exceptionDetails).slice(0, 300)); };
const send = (method, params = {}) => new Promise(r => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async x => { const r = await send('Runtime.evaluate', { expression: x, awaitPromise: true, returnByValue: true }); if (r.result?.exceptionDetails) errors.push(JSON.stringify(r.result.exceptionDetails).slice(0, 300)); return r.result?.result?.value; };
const prefix = process.argv[3] || 'be28'; const check = process.argv[4] === 'check';
const shot = async f => { const s = await send('Page.captureScreenshot', { format: 'png' }); fs.writeFileSync('./shots/' + f, Buffer.from(s.result.data, 'base64')); };
let fails = 0; const chk = (n, ok, d) => { if (!check) return; console.log((ok ? 'PASS ' : 'FAIL ') + n + (ok ? '' : ' | ' + String(d).slice(0, 300))); if (!ok) fails++; };
const rects = "(() => { const g = s => { const e = document.querySelector(s); if (!e || e.hidden || !e.offsetParent && getComputedStyle(e).position !== 'fixed') return null; const r = e.getBoundingClientRect(); return { l: Math.round(r.left), r: Math.round(r.right), w: Math.round(r.width), t: Math.round(r.top) }; }; return { map: g('#map-panel'), drawer: g('#drawer'), ref: g('#ref-panel'), reader: g('#reader'), vw: innerWidth, mapSize: (() => { const m = document.querySelector('#map-leaflet'); return m ? [m.clientWidth, m.clientHeight] : null; })() }; })()";
const info = `(() => { const m = BEMap.M; const c = document.querySelector('#map-filter-chip'); return { mode: m.mode, ref: (typeof S!=='undefined'?S.ref:null), restrict: m.restrict ? m.restrict.size : null, items: (m.items||[]).length, routes: m.gRoutes.getLayers().length, chip: c && !c.hidden ? c.textContent : null, empty: (()=>{const e=document.querySelector('#map-filter-empty'); return e && !e.hidden ? e.textContent : null})(), st: BEMapFilter.state() } })()`;
const steps = JSON.parse(process.argv[3] || '[]');
await send('Emulation.setDeviceMetricsOverride', { width: 1600, height: 900, deviceScaleFactor: 1, mobile: false }); await send('Runtime.enable');
await send('Page.navigate', { url: base + '/#ref=John+3' }); await sleep(4500);
await ev("document.querySelector('#map-btn').click(); true"); await sleep(4500);
console.log('start', JSON.stringify(await ev(info)));
for (const [name, code, wait, sh] of steps) { if (code) { const v = await ev(code); if (v !== true && v !== undefined) console.log('  ret', JSON.stringify(v)); } await sleep(wait || 2500); console.log(name, JSON.stringify(await ev(info))); if (sh) await shot(sh); }
console.log('errors', JSON.stringify(errors));
chrome.kill(); process.exit(0);
