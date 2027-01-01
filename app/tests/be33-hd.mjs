// BE-33: deep zoom prefers vector / 4x images and falls back to the original. Usage: node app/tests/be33-hd.mjs <base> [shots]
// Run against a server whose private dir holds stand-in images only (no ESV pictures in screenshots).
import { spawn } from 'node:child_process'; import fs from 'node:fs'; import path from 'node:path';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const base = process.argv[2] || 'http://127.0.0.1:8799'; const SHOTS = process.argv[3] !== 'noshots';
const prof = 'tmp/be33hd-profile-' + process.pid; try { fs.rmSync(prof, { recursive: true, force: true }); } catch {} fs.mkdirSync(prof);
const chrome = spawn('google-chrome', ['--headless=new', '--no-sandbox', '--disable-gpu', '--remote-debugging-port=0', '--user-data-dir=' + prof, '--no-first-run', '--hide-scrollbars', 'about:blank'], { detached: true, stdio: 'ignore' });
let port; for (let i = 0; i < 100 && !port; i++) { await sleep(100); try { const c = fs.readFileSync(path.join(prof, 'DevToolsActivePort'), 'utf8').split('\n')[0]; const lst = await (await fetch('http://127.0.0.1:' + c + '/json/list')).json(); if (lst.some(t => t.type === 'page')) port = c; } catch {} }
const page = (await (await fetch('http://127.0.0.1:' + port + '/json/list')).json()).find(t => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
let id = 0; const pending = new Map(); const errors = [];
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } if (m.method === 'Runtime.exceptionThrown') errors.push(JSON.stringify(m.params.exceptionDetails).slice(0, 300)); if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') errors.push('console: ' + JSON.stringify(m.params.args).slice(0, 200)); };
const send = (method, params = {}) => new Promise(r => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async x => { const r = await send('Runtime.evaluate', { expression: x, awaitPromise: true, returnByValue: true }); if (r.result?.exceptionDetails) errors.push(JSON.stringify(r.result.exceptionDetails).slice(0, 300)); return r.result?.result?.value; };
let fails = 0; const chk = (n, ok, d) => { console.log((ok ? 'PASS ' : 'FAIL ') + n + (ok ? '' : ' | ' + String(d).slice(0, 300))); if (!ok) fails++; };
const shot = async f => { if (!SHOTS) return; const s = await send('Page.captureScreenshot', { format: 'png' }); fs.mkdirSync('./shots', { recursive: true }); fs.writeFileSync('./shots/' + f, Buffer.from(s.result.data, 'base64')); };
await send('Runtime.enable'); await send('Page.enable');
await send('Emulation.setDeviceMetricsOverride', { width: 1600, height: 900, deviceScaleFactor: 1, mobile: false });

async function openImage(q, mid) {
  await send('Page.navigate', { url: base + '/?t=' + Date.now() + '#gallery=' + encodeURIComponent(q) }); await sleep(3000);
  await ev(`(() => { const b = document.querySelector('#gallery-btn'); if (!document.querySelector('.mcard') && b) b.click(); return true; })()`); await sleep(1500);
  await ev(`(() => { const c = document.querySelector('.mcard[data-id="${mid}"]'); if (c) c.click(); return !!c; })()`); await sleep(2500);
  return ev(`(() => { const img = document.querySelector('.mview .dz-wrap img'); if (!img) return null; const b = document.querySelector('.mview') ? document.querySelector('.dz-bar .dz-hd') : null;
    return { src: img.getAttribute('src'), badge: b && !b.hidden ? b.textContent : '', transform: img.style.transform, w: img.clientWidth }; })()`);
}
async function zoomIn(n) { for (let i = 0; i < n; i++) { await ev(`(() => { const b = document.querySelector('.dz-bar button[data-z="in"]'); b.click(); return true; })()`); await sleep(120); } await sleep(600);
  return ev(`(() => { const img = document.querySelector('.mview .dz-wrap img'); return { transform: img.style.transform, width: img.style.width, cw: img.clientWidth }; })()`); }

// API
const api = async id => (await fetch(base + '/api/media/hd?id=' + encodeURIComponent(id))).json();
const aMap = await api('esvsb:map-40-06'), aHd = await api('esvsb:illustration-babylon'), aOrig = await api('esvsb:illustration-rome');
chk('api: map -> vector', aMap.variant === 'vector', JSON.stringify(aMap));
chk('api: illustration with 4x -> hd', aHd.variant === 'hd', JSON.stringify(aHd));
chk('api: illustration without 4x -> original (fallback)', aOrig.variant === 'original', JSON.stringify(aOrig));
const hdr = async u => { const r = await fetch(base + u); return r.status + ' ' + r.headers.get('content-type') + ' ' + (r.headers.get('x-be-image-variant') || ''); };
chk('media-hd map serves SVG', (await hdr('/media-hd/esvsb:map-40-06')).startsWith('200 image/svg+xml vector'), await hdr('/media-hd/esvsb:map-40-06'));
chk('media-hd hd serves PNG', (await hdr('/media-hd/esvsb:illustration-babylon')).startsWith('200 image/png hd'), await hdr('/media-hd/esvsb:illustration-babylon'));
chk('media-hd without HD file serves the original', (await hdr('/media-hd/esvsb:illustration-rome')).startsWith('200 image/jpeg original'), await hdr('/media-hd/esvsb:illustration-rome'));
chk('media-hd unknown id 404', (await fetch(base + '/media-hd/nope')).status === 404, '');
chk('media-hd path traversal 404', (await fetch(base + '/media-hd/..%2F..%2Fapp%2Fserver.py')).status === 404, '');
chk('/media/ still serves the original', (await hdr('/media/esvsb:map-40-06')).startsWith('200 image/jpeg'), await hdr('/media/esvsb:map-40-06'));

// vector map in deep zoom
let v = await openImage('Jerusalem', 'esvsb:map-40-06');
chk('map view uses the vector version', v && /media-hd\//.test(v.src), JSON.stringify(v));
chk('map view shows the "vector" badge', v && v.badge === 'vector', JSON.stringify(v));
await shot('be33-vector-map-fit.png');
let z = await zoomIn(22);
chk('vector zoom goes past the old 12x limit', z && parseFloat((z.width || '0')) > 12 * (v.w || 1), JSON.stringify(z) + ' fit width ' + v.w);
chk('vector zoom resizes the SVG (not CSS scale), so it stays sharp', z && z.width && !/scale\(/.test(z.transform || ''), JSON.stringify(z));
await shot('be33-vector-map-zoom.png');
await ev(`(() => { const i = document.querySelector('.mview .dz-wrap img'); i.src = i.src.replace('media-hd/', 'media/'); return true; })()`); await sleep(800);
await ev(`(() => { document.querySelector('.dz-bar button[data-z="fit"]').click(); return true; })()`); await sleep(300);
await zoomIn(22); await shot('be33-original-map-zoom-same-level.png');

// HD illustration
v = await openImage('Babylon', 'esvsb:illustration-babylon');
chk('illustration view uses the 4x version', v && /media-hd\//.test(v.src), JSON.stringify(v));
chk('illustration view shows the "HD" badge', v && v.badge === 'HD', JSON.stringify(v));
await shot('be33-hd-illustration-fit.png');
await zoomIn(12); await shot('be33-hd-illustration-zoom.png');

// fallback
v = await openImage('Rome', 'esvsb:illustration-rome');
chk('illustration without HD keeps the original', v && /^media\//.test(v.src), JSON.stringify(v));
chk('no badge on the original', v && !v.badge, JSON.stringify(v));
z = await zoomIn(22);
const k = parseFloat(((z.transform || '').match(/scale\(([\d.]+)\)/) || [])[1] || '0');
chk('original keeps the 12x zoom cap', k > 1 && k <= 12.0001, JSON.stringify(z));

chk('no JS errors', errors.length === 0, errors.join(' || '));
console.log(fails ? fails + ' failed' : 'all passed');
try { process.kill(-chrome.pid); } catch {}
try { fs.rmSync(prof, { recursive: true, force: true }); } catch {}
process.exit(fails ? 1 : 0);
