// BE-34: map opens in Terrain mode by default; an explicit Plain / Satellite choice is remembered. Usage: node app/tests/be34-fullwindow.mjs <base> [shots|noshots]
// Screenshots replace the private study-Bible picture with a synthetic stand-in drawing, so no ESV image is saved.
import { spawn } from 'node:child_process'; import fs from 'node:fs'; import path from 'node:path';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const base = process.argv[2] || 'http://127.0.0.1:8797'; const SHOTS = process.argv[3] !== 'noshots';
const prof = 'tmp/be34terr-profile-' + process.pid; try { fs.rmSync(prof, { recursive: true, force: true }); } catch {} fs.mkdirSync(prof);
const chrome = spawn('google-chrome', ['--headless=new', '--no-sandbox', '--disable-gpu', '--remote-debugging-port=0', '--user-data-dir=' + prof, '--no-first-run', '--hide-scrollbars', 'about:blank'], { detached: true, stdio: 'ignore' });
let port; for (let i = 0; i < 100 && !port; i++) { await sleep(100); try { const c = fs.readFileSync(path.join(prof, 'DevToolsActivePort'), 'utf8').split('\n')[0]; const lst = await (await fetch('http://127.0.0.1:' + c + '/json/list')).json(); if (lst.some(t => t.type === 'page')) port = c; } catch {} }
const page = (await (await fetch('http://127.0.0.1:' + port + '/json/list')).json()).find(t => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
let id = 0; const pending = new Map(); const errors = [];
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } if (m.method === 'Runtime.exceptionThrown') errors.push(JSON.stringify(m.params.exceptionDetails).slice(0, 300)); };
const send = (method, params = {}) => new Promise(r => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async x => { const r = await send('Runtime.evaluate', { expression: x, awaitPromise: true, returnByValue: true }); if (r.result?.exceptionDetails) errors.push(JSON.stringify(r.result.exceptionDetails).slice(0, 300)); return r.result?.result?.value; };
let fails = 0, passes = 0; const chk = (n, ok, d) => { console.log((ok ? 'PASS ' : 'FAIL ') + n + (ok ? '' : ' | ' + String(d).slice(0, 300))); ok ? passes++ : fails++; };
await send('Runtime.enable'); await send('Page.enable');
await send('Emulation.setDeviceMetricsOverride', { width: 1600, height: 900, deviceScaleFactor: 1, mobile: false });
const STANDIN = `(() => { const svg = '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="800"><rect width="100%" height="100%" fill="#f3ecd8"/><path d="M0 520 C300 420 500 640 1200 460 L1200 800 L0 800Z" fill="#bcd3a4"/><path d="M120 120 H520 V330 H120Z" fill="none" stroke="#7a5a2a" stroke-width="10"/><circle cx="860" cy="220" r="110" fill="none" stroke="#2b5d8a" stroke-width="10"/><text x="600" y="740" font-size="54" text-anchor="middle" fill="#444" font-family="sans-serif">Synthetic test image (stand-in)</text></svg>';
  const u = 'data:image/svg+xml;utf8,' + encodeURIComponent(svg);
  document.querySelectorAll('.dz-wrap img, .mcard img').forEach(i => { i.removeAttribute('srcset'); i.onload = null; i.src = u; i.style.width = i.style.height = ''; });
  document.querySelectorAll('.mview .cap, .mview .src').forEach(e => { e.textContent = 'Synthetic stand-in (no study-Bible image shown)'; });
  const t = document.querySelector('#drawer-title'); if (t) t.textContent = 'Sample chart - test stand-in';
  document.querySelectorAll('.dz-lb-title').forEach(e => e.textContent = 'Sample chart - test stand-in');
  return true; })()`;
const shot = async f => { if (!SHOTS) return; await ev(STANDIN); await sleep(400); const s = await send('Page.captureScreenshot', { format: 'png' }); fs.mkdirSync('./shots', { recursive: true }); fs.writeFileSync('./shots/' + f, Buffer.from(s.result.data, 'base64')); };
const mouse = async (type, x, y, extra = {}) => send('Input.dispatchMouseEvent', { type, x, y, button: type === 'mouseMoved' ? 'none' : 'left', clickCount: type === 'mouseMoved' ? 0 : 1, ...extra });
async function click(x, y) { await mouse('mouseMoved', x, y); await mouse('mousePressed', x, y); await mouse('mouseReleased', x, y); }
async function drag(x1, y1, x2, y2) { await mouse('mouseMoved', x1, y1); await mouse('mousePressed', x1, y1); for (let i = 1; i <= 8; i++) await mouse('mouseMoved', x1 + (x2 - x1) * i / 8, y1 + (y2 - y1) * i / 8, { button: 'left' }); await mouse('mouseReleased', x2, y2); }
async function wheel(x, y, dy) { await send('Input.dispatchMouseEvent', { type: 'mouseWheel', x, y, deltaX: 0, deltaY: dy }); }
const key = async k => { await send('Input.dispatchKeyEvent', { type: 'keyDown', key: k, code: k, windowsVirtualKeyCode: 27 }); await send('Input.dispatchKeyEvent', { type: 'keyUp', key: k, code: k, windowsVirtualKeyCode: 27 }); };
const center = sel => ev(`(() => { const e = document.querySelector(${JSON.stringify(sel)}); if (!e) return null; const r = e.getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2, w: r.width, h: r.height, l: r.left, t: r.top }; })()`);
const state = () => ev(`(() => { const lb = document.querySelector('.dz-lb'); const d = document.querySelector('#drawer'); const dw = document.querySelector('.mview .dz-wrap'); const lw = lb && lb.querySelector('.dz-wrap');
  const fr = lb && lb.querySelector('.dz-lb-frame').getBoundingClientRect();
  return { lb: !!lb, drawerOpen: !d.hidden, dockedImg: !!dw, dockedT: dw ? dw.querySelector('img').style.transform : null, lbT: lw ? lw.querySelector('img').style.transform + '|' + lw.querySelector('img').style.width : null,
    frame: fr ? { w: fr.width / innerWidth, h: fr.height / innerHeight } : null, title: lb ? lb.querySelector('.dz-lb-title').textContent : '', lbBar: lb ? [...lb.querySelectorAll('.dz-bar button')].map(b => b.textContent.trim()).join(' ') : '',
    dockBar: dw && dw.previousElementSibling ? [...dw.previousElementSibling.querySelectorAll('button')].map(b => b.textContent.trim()).join(' ') : '', lbBadge: lb && lb.querySelector('.dz-hd') && !lb.querySelector('.dz-hd').hidden ? lb.querySelector('.dz-hd').textContent : '' }; })()`);
async function openFromGallery(mid) {
  await send('Page.navigate', { url: base + '/?t=' + Date.now() + '#gallery=' }); await sleep(3000);
  await ev(`(() => { const b = document.querySelector('#gallery-btn'); if (!document.querySelector('#gal-out .mcard') && b) b.click(); return true; })()`); await sleep(1800);
  const ok = await ev(`(() => { const c = document.querySelector('#gal-out .mcard[data-id="${mid}"]') || document.querySelector('#gal-out .mcard'); if (c) c.click(); return c ? c.dataset.id : null; })()`); await sleep(2500); return ok;
}
const seg = () => ev(`(() => { const on = document.querySelector('#map-seg button.on'); const cb = document.querySelector('[data-ov="etopo_hillshade"]'); return { on: on ? on.dataset.g : null, shade: cb ? cb.checked : null, mode: localStorage.getItem('bible_map_mode'), base: localStorage.getItem('bible_map_base') }; })()`);
async function load(clear) { await send('Page.navigate', { url: base + '/?t=' + Date.now() + '#ref=John+3' }); await sleep(4500); if (clear) { await ev(`(() => { ${clear}; return true; })()`); await send('Page.navigate', { url: base + '/?t=' + Date.now() + '#ref=John+3' }); await sleep(4500); } await ev("document.querySelector('#map-btn').click(); true"); await sleep(5000); }
const pick = async g => { await ev(`document.querySelector('#map-seg button[data-g="${g}"]').click()`); await sleep(1200); };
await load(`localStorage.removeItem('bible_map_mode'); localStorage.removeItem('bible_map_base')`);
let s = await seg(); chk('fresh profile: map opens in Terrain mode with terrain shading on', s.on === 'terrain' && s.shade === true, JSON.stringify(s));
if (SHOTS) { const sc = await send('Page.captureScreenshot', { format: 'png' }); fs.mkdirSync('./shots', { recursive: true }); fs.writeFileSync('./shots/be34-terrain-default.png', Buffer.from(sc.result.data, 'base64')); }
await pick('plain'); s = await seg(); chk('Plain stays selectable', s.on === 'plain' && s.shade === false && s.mode === 'plain', JSON.stringify(s));
await load(); s = await seg(); chk('after reload, explicit Plain choice is kept', s.on === 'plain' && s.shade === false, JSON.stringify(s));
await pick('terrain'); await load(); s = await seg(); chk('after reload, explicit Terrain choice is kept', s.on === 'terrain' && s.shade === true, JSON.stringify(s));
await pick('satellite'); await load(); s = await seg(); chk('after reload, explicit Satellite choice is kept', s.on === 'satellite', JSON.stringify(s));
await load(`localStorage.removeItem('bible_map_mode'); localStorage.setItem('bible_map_base', 'plain')`);
s = await seg(); chk('older profile with saved plain base and no mode choice: Terrain by default', s.on === 'terrain' && s.shade === true, JSON.stringify(s));
chk('no JS errors', errors.length === 0, errors.join(' || '));
console.log(`${passes} passed, ${fails} failed`);
try { process.kill(-chrome.pid); } catch {}
try { fs.rmSync(prof, { recursive: true, force: true }); } catch {}
process.exit(fails ? 1 : 0);
