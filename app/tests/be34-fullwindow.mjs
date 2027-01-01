// BE-34: large image frame (lightbox) for opened study-Bible images. Usage: node app/tests/be34-fullwindow.mjs <base> [shots|noshots]
// Screenshots replace the private study-Bible picture with a synthetic stand-in drawing, so no ESV image is saved.
import { spawn } from 'node:child_process'; import fs from 'node:fs'; import path from 'node:path';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const base = process.argv[2] || 'http://127.0.0.1:8797'; const SHOTS = process.argv[3] !== 'noshots';
const prof = 'tmp/be34fw-profile-' + process.pid; try { fs.rmSync(prof, { recursive: true, force: true }); } catch {} fs.mkdirSync(prof);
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
// ---------- Gallery ----------
const mid = await openFromGallery('esvsb:chart-07-02');
let s = await state();
chk('gallery: image opens docked with a Full window button in its toolbar', s.dockedImg && /Full window/.test(s.dockBar) && !s.lb, JSON.stringify(s) + ' ' + mid);
await shot('be34-fw-1-docked-gallery.png');
await ev(`document.querySelector('.mview .dz-bar button[data-z="in"]').click()`); await sleep(200);
let c = await center('.mview .dz-wrap'); const before = (await state()).dockedT;
await drag(c.x, c.y, c.x - 60, c.y - 40); await sleep(600);
s = await state();
chk('gallery: dragging the docked image pans and does not open the frame', !s.lb && s.dockedT !== before, JSON.stringify({ s, before }));
await ev(`document.querySelector('.mview .dz-bar button[data-z="fit"]').click()`); await sleep(200);
c = await center('.mview .dz-wrap');
for (const cc of [1, 2]) { await send('Input.dispatchMouseEvent', { type: 'mousePressed', x: c.x, y: c.y, button: 'left', clickCount: cc }); await send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: c.x, y: c.y, button: 'left', clickCount: cc }); }
await sleep(700);
s = await state(); chk('double-click on the docked image does not open the frame (still fits)', !s.lb, JSON.stringify(s));
c = await center('.mview .dz-wrap'); await click(c.x, c.y); await sleep(900);
s = await state();
chk('gallery: quick click inside the docked image opens the large frame', s.lb && s.drawerOpen && s.dockedImg, JSON.stringify(s));
chk('frame covers about 93% of the window', s.frame && s.frame.w > 0.9 && s.frame.w < 0.96 && s.frame.h > 0.9 && s.frame.h < 0.96, JSON.stringify(s.frame));
chk('frame toolbar has zoom controls and no Full window button; title shown', /Fit/.test(s.lbBar) && /1:1/.test(s.lbBar) && !/Full window/.test(s.lbBar) && s.title.length > 0, JSON.stringify(s));
await shot('be34-fw-2-large-frame.png');
let lc = await center('.dz-lb .dz-wrap'); await wheel(lc.x, lc.y, -300); await sleep(300); const z1 = (await state()).lbT;
await drag(lc.x, lc.y, lc.x - 80, lc.y + 50); await sleep(300); const z2 = (await state()).lbT;
await click(lc.x, lc.y); await sleep(700);
s = await state();
chk('frame: wheel zoom and drag pan work, and a click inside the frame does not close it', s.lb && z1 !== z2, JSON.stringify({ s, z1, z2 }));
await ev(`document.querySelector('.dz-lb .dz-bar button[data-z="in"]').click()`); await sleep(200);
chk('frame: + button zooms', (await state()).lbT !== z2, '');
await shot('be34-fw-3-large-frame-zoomed.png');
lc = await center('.dz-lb .dz-wrap'); const fr = await ev(`(() => { const r = document.querySelector('.dz-lb-frame').getBoundingClientRect(); return { l: r.left, t: r.top }; })()`);
await drag(lc.x, lc.y, Math.max(4, fr.l / 2), lc.y); await sleep(500);
chk('frame: a pan drag that ends on the backdrop does not close the frame', (await state()).lb, '');
await ev(`document.querySelector('.dz-lb-x').click()`); await sleep(400);
s = await state(); chk('x button closes the frame and keeps the docked image', !s.lb && s.drawerOpen && s.dockedImg, JSON.stringify(s));
await ev(`document.querySelector('.mview .dz-bar button.dz-full').click()`); await sleep(600);
chk('Full window button opens the frame', (await state()).lb, '');
await click(Math.max(4, fr.l / 2), 450); await sleep(400);
s = await state(); chk('clicking the dimmed backdrop closes the frame, docked image stays', !s.lb && s.drawerOpen && s.dockedImg, JSON.stringify(s));
await ev(`document.querySelector('.mview .dz-bar button.dz-full').click()`); await sleep(600);
await key('Escape'); await sleep(400); s = await state();
chk('Escape closes the frame but not the docked panel', !s.lb && s.drawerOpen && s.dockedImg, JSON.stringify(s));
await key('Escape'); await sleep(400); s = await state();
chk('Escape again closes the drawer (old behaviour kept)', !s.drawerOpen, JSON.stringify(s));
await openFromGallery('esvsb:chart-07-02');
const dockBadge = await ev(`(() => { const b = document.querySelector('.mview .dz-hd'); return b && !b.hidden ? b.textContent : ''; })()`);
await ev(`document.querySelector('.mview .dz-bar button.dz-full').click()`); await sleep(1500);
s = await state(); chk('frame keeps the HD/vector version badge of the docked view', s.lb && s.lbBadge === dockBadge, JSON.stringify({ s, dockBadge }));
await key('Escape'); await sleep(300);
await ev(`document.querySelector('.mview .dz-bar button.dz-full').click()`); await sleep(600);
await ev(`document.querySelector('#drawer-close').click()`); await sleep(500);
s = await state(); chk('closing the drawer while the frame is open closes the frame too', !s.lb && !s.drawerOpen, JSON.stringify(s));
// ---------- Maps & media tab ----------
await send('Page.navigate', { url: base + '/?t=' + Date.now() }); await sleep(3000);
await ev(`(() => { const b = document.querySelector('#side-tabs button[data-tab="media-panel"]'); if (b) b.click(); return !!b; })()`); await sleep(2000);
const mm = await ev(`(() => { const c = document.querySelector('#media-body .mcard'); if (c) c.click(); return c ? c.dataset.id : null; })()`); await sleep(2500);
s = await state(); chk('Maps & media: opened image has the Full window button', !!mm && s.dockedImg && /Full window/.test(s.dockBar), JSON.stringify(s) + ' ' + mm);
await shot('be34-fw-4-docked-maps-media.png');
c = await center('.mview .dz-wrap'); if (c) await click(c.x, c.y); await sleep(900);
s = await state(); chk('Maps & media: quick click inside the image opens the frame', s.lb, JSON.stringify(s));
await shot('be34-fw-5-large-frame-maps-media.png');
await key('Escape'); await sleep(300);
await ev(`document.documentElement.setAttribute('data-theme','dark')`);
await ev(`document.querySelector('.mview .dz-bar button.dz-full') && document.querySelector('.mview .dz-bar button.dz-full').click()`); await sleep(600);
await shot('be34-fw-6-large-frame-dark.png'); await key('Escape'); await sleep(200);
await send('Emulation.setDeviceMetricsOverride', { width: 1100, height: 700, deviceScaleFactor: 1, mobile: false });
await ev(`document.querySelector('.mview .dz-bar button.dz-full') && document.querySelector('.mview .dz-bar button.dz-full').click()`); await sleep(600);
s = await state(); chk('frame fits after a window resize', s.lb && s.frame.w > 0.9 && s.frame.w < 0.96, JSON.stringify(s.frame));
chk('no JS errors', errors.length === 0, errors.join(' || '));
console.log(`${passes} passed, ${fails} failed`);
try { process.kill(-chrome.pid); } catch {}
try { fs.rmSync(prof, { recursive: true, force: true }); } catch {}
process.exit(fails ? 1 : 0);
