// BE-28 side-by-side panels. Usage: node app/tests/be28-panels.mjs <base> <prefix> [check] <base>
import { spawn } from 'node:child_process'; import fs from 'node:fs'; import path from 'node:path';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const base = process.argv[2] || 'http://127.0.0.1:8797';
const prof = 'tmp/be28-profile'; fs.rmSync(prof, { recursive: true, force: true }); fs.mkdirSync(prof);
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
const overlap = (a, b) => a && b && a.l < b.r - 2 && b.l < a.r - 2;
for (const W of [1280, 1600, 1920]) {
  await send('Emulation.setDeviceMetricsOverride', { width: W, height: 900, deviceScaleFactor: 1, mobile: false }); await send('Runtime.enable');
  await send('Page.navigate', { url: base + '/#ref=Judges+6&sel=Judg.6.12' }); await sleep(4500);
  await ev("document.querySelector('#map-btn').click(); true"); await sleep(4500);
  let r = await ev(rects); console.log(W, 'map only', JSON.stringify(r));
  await shot(prefix + '-map-only-' + W + '.png');
  await ev("BEGuide(); true"); await sleep(3500);
  r = await ev(rects); console.log(W, 'map + guide', JSON.stringify(r));
  chk(W + ' map and passage guide both visible side by side', r.map && r.drawer && !overlap(r.map, r.drawer) && r.map.w >= 250 && r.drawer.w >= 250, JSON.stringify(r));
  await shot(prefix + '-map-plus-guide-' + W + '.png');
  await ev("document.querySelector('#drawer').hidden = true; BEExplore.timeline().then(() => true)"); await sleep(3000);
  r = await ev(rects); console.log(W, 'map + timeline', JSON.stringify(r));
  chk(W + ' map and timeline side by side', r.map && r.drawer && !overlap(r.map, r.drawer), JSON.stringify(r));
  await shot(prefix + '-map-plus-timeline-' + W + '.png');
  await ev("document.querySelector('#ref-btn').click(); true"); await sleep(2500);
  r = await ev(rects); console.log(W, 'third panel', JSON.stringify(r));
  const vis = [r.map, r.drawer, r.ref].filter(Boolean);
  let anyOv = false; for (let i = 0; i < vis.length; i++) for (let j = i + 1; j < vis.length; j++) if (overlap(vis[i], vis[j])) anyOv = true;
  chk(W + ' a third panel: at most two side panels, none overlapping', vis.length <= 2 && !anyOv, JSON.stringify(r));
  await shot(prefix + '-third-panel-' + W + '.png');
}
console.log('errors:', errors.length, errors.slice(0, 2).map(e => e.slice(0, 160))); if (check) console.log(fails ? 'RESULT: ' + fails + ' failed' : 'RESULT: all passed');
ws.close(); try { process.kill(-chrome.pid, 'SIGTERM'); } catch {} process.exit(0);
