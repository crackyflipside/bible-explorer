// BE-27 graphics views. Usage: node app/tests/be27-gpu.mjs <base> [shots]
import { spawn } from 'node:child_process'; import fs from 'node:fs'; import path from 'node:path';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const base = process.argv[2] || 'http://127.0.0.1:8798'; const SHOTS = process.argv[3] !== 'noshots';
const prof = 'tmp/be27gpu-profile'; fs.rmSync(prof, { recursive: true, force: true }); fs.mkdirSync(prof);
const chrome = spawn('google-chrome', ['--headless=new', '--no-sandbox', '--enable-unsafe-swiftshader', '--use-angle=swiftshader', '--remote-debugging-port=0', '--user-data-dir=' + prof, '--no-first-run', '--hide-scrollbars', 'about:blank'], { detached: true, stdio: 'ignore' });
let port; for (let i = 0; i < 100 && !port; i++) { await sleep(100); try { const c = fs.readFileSync(path.join(prof, 'DevToolsActivePort'), 'utf8').split('\n')[0]; const lst = await (await fetch('http://127.0.0.1:' + c + '/json/list')).json(); if (lst.some(t => t.type === 'page')) port = c; } catch {} }
const page = (await (await fetch('http://127.0.0.1:' + port + '/json/list')).json()).find(t => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
let id = 0; const pending = new Map(); const errors = [];
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } if (m.method === 'Runtime.exceptionThrown') errors.push(JSON.stringify(m.params.exceptionDetails).slice(0, 300)); if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') errors.push('console: ' + JSON.stringify(m.params.args).slice(0, 200)); };
const send = (method, params = {}) => new Promise(r => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async x => { const r = await send('Runtime.evaluate', { expression: x, awaitPromise: true, returnByValue: true }); if (r.result?.exceptionDetails) errors.push(JSON.stringify(r.result.exceptionDetails).slice(0, 300)); return r.result?.result?.value; };
let fails = 0; const chk = (n, ok, d) => { console.log((ok ? 'PASS ' : 'FAIL ') + n + (ok ? '' : ' | ' + String(d).slice(0, 300))); if (!ok) fails++; };
const shot = async f => { if (!SHOTS) return; const s = await send('Page.captureScreenshot', { format: 'png' }); fs.writeFileSync('./shots/' + f, Buffer.from(s.result.data, 'base64')); };
const closeDrawer = () => ev("(() => { document.querySelector('#drawer-close').click(); return true; })()");
const cvInfo = () => ev("(() => { const c = document.querySelector('#drawer-body canvas.vz-gl'); if (!c) return null; const r = c.getBoundingClientRect(); return { w: Math.round(r.width), h: Math.round(r.height), mode: BEViz.active() }; })()");
await send('Runtime.enable');
for (const W of [1280, 1600, 1920]) {
  await send('Emulation.setDeviceMetricsOverride', { width: W, height: 900, deviceScaleFactor: 1, mobile: false });
  await send('Page.navigate', { url: base + '/#ref=John+3&sel=John.3.16' }); await sleep(5000);
  chk(W + ' menu has Graphs section', !!(await ev("!!document.querySelector('#menu-tools #vz-sec #vz-arcs-btn')")), '');
  const views = [['arcs', "BEViz.arcs({src:'xref', votes:5, book:''})"], ['links', "BEViz.arcs({src:'links'})"], ['network', "BEViz.network('John.3.16', {hops:2, votes:10})"], ['people', "BEViz.people('person:abraham')"], ['family', "BEViz.family('person:abraham', {up:2, down:3, path:''})"], ['timeline', "BEViz.timeline()"]];
  for (const [name, call] of views) {
    await ev(call + ".then(() => true)"); await sleep(name === 'arcs' ? 2500 : 1500);
    const ci = await cvInfo(); chk(W + ' ' + name + ' canvas drawn (GPU)', ci && ci.w > 200 && ci.h > 200 && ci.mode.includes('webgl2'), JSON.stringify(ci));
    if (W === 1600) await shot('be27-' + name + '-1600.png');
  }
  chk(W + ' only one GPU context alive after switching views', (await ev("BEViz.active().length")) === 1, await ev("JSON.stringify(BEViz.active())"));
  await closeDrawer(); await sleep(400);
  chk(W + ' GPU contexts released on close', (await ev("BEViz.active().length")) === 0, await ev("JSON.stringify(BEViz.active())"));
}
// arc hover + click details
await send('Emulation.setDeviceMetricsOverride', { width: 1600, height: 900, deviceScaleFactor: 1, mobile: false });
await ev("BEViz.arcs({src:'links'}).then(() => true)"); await sleep(1500);
const found = await ev("(async () => { const h = document.querySelector('#vz-cv'); const r = h.getBoundingClientRect(); for (let y = r.bottom - 40; y > r.top + 20; y -= 6) for (let x = r.left + 20; x < r.right - 20; x += 9) { h.dispatchEvent(new MouseEvent('click', {clientX:x, clientY:y, bubbles:true})); if (document.querySelector('#vz-det a[data-o]')) return document.querySelector('#vz-det').innerText.slice(0, 160); } return ''; })()");
chk('quotation arc click shows source and links', /source/.test(found || '') && /Open/.test(found || ''), found);
await shot('be27-links-detail-1600.png');
// book zoom in arcs
await ev("BEViz.arcs({src:'xref', votes:5, book:'Heb'}).then(() => true)"); await sleep(1500);
chk('verse-level arcs for Hebrews', /cross references/.test(await ev("document.querySelector('#vz-src-note').textContent")), await ev("document.querySelector('#vz-src-note').textContent"));
await shot('be27-arcs-hebrews-1600.png'); await ev("BEViz.arcs({src:'xref', votes:5, book:''}).then(() => true)");
// family path
await ev("BEViz.family('person:abraham', {path:'person:david', pathLabel:'David'}).then(() => true)"); await sleep(2500);
chk('family line Abraham to David', /14 generations/.test(await ev("document.querySelector('#vz-src-note').textContent")), await ev("document.querySelector('#vz-src-note').textContent"));
await shot('be27-family-line-1600.png');
await ev("BEViz.family('person:abraham', {path:''}).then(() => true)"); await sleep(1200);
chk('family list view still works', (await ev("document.querySelector('#vz-flist').click(), new Promise(r => setTimeout(() => r(document.querySelectorAll('#drawer-body .fg-n').length), 1500))")) > 5, '');
// heatmaps
await ev("BEViz.heatmap({kind:'word', q:'G26', q2:'G5368'}).then(() => true)"); await sleep(1500);
chk('word heatmap two grids', (await ev("document.querySelectorAll('#hm-out canvas.hm-cv').length")) === 2 && /G0026/.test(await ev("document.querySelector('#hm-out').innerText")), await ev("document.querySelector('#hm-out').innerText.slice(0,200)"));
await shot('be27-heatmap-word-1600.png');
await ev("BEViz.heatmap({kind:'theme', theme:'theme:covenant'}).then(() => true)"); await sleep(1200);
chk('theme heatmap', /tagged verses/.test(await ev("document.querySelector('#hm-out').innerText")), '');
const tp = await ev("fetch('api/viz/topics?q=Faith').then(r => r.json()).then(d => d.items[0])");
await ev("BEViz.heatmap({kind:'topic', topic:" + tp.id + ", topicLabel:'Faith (nave)'}).then(() => true)"); await sleep(1200);
chk("topic heatmap labelled as the compiler's choice", /compiler/.test(await ev("document.querySelector('#hm-src').textContent")), '');
await shot('be27-heatmap-topic-1600.png');
await ev("document.querySelector('#hm-out canvas').dispatchEvent(new MouseEvent('click', {clientX: document.querySelector('#hm-out canvas').getBoundingClientRect().left + 95, clientY: document.querySelector('#hm-out canvas').getBoundingClientRect().top + 5, bubbles: true})); true"); await sleep(2500);
chk('heatmap click opens Genesis 1', /Genesis 1/.test(await ev("document.querySelector('#reader-title').textContent")), await ev("document.querySelector('#reader-title').textContent"));
// timeline interactions
await ev("localStorage.setItem('be.timeline', JSON.stringify({era:'',book:'',person:'',x0:-2200,x1:100})); BEViz.timeline().then(() => true)"); await sleep(1500);
const tl = await ev("(() => { const h = document.querySelector('#tl-view'); return { h: h.clientHeight, sh: h.scrollHeight }; })()");
chk('timeline fits in its box (no tall scrolling)', tl.sh <= tl.h + 2, JSON.stringify(tl));
await ev("document.querySelector('#tl2-era').value = 'United kingdom'; document.querySelector('#tl2-era').dispatchEvent(new Event('change')); true"); await sleep(800);
chk('timeline era zoom saved for the map filter', (await ev("JSON.parse(localStorage.getItem('be.timeline')).x1 - JSON.parse(localStorage.getItem('be.timeline')).x0")) < 300, await ev("localStorage.getItem('be.timeline')"));
await shot('be27-timeline-united-kingdom-1600.png');
const clicked = await ev("(async () => { const h = document.querySelector('#tl-view'); const r = h.getBoundingClientRect(); for (let y = r.top + 40; y < r.bottom - 40; y += 5) for (let x = r.left + 10; x < r.right - 10; x += 12) { h.dispatchEvent(new MouseEvent('click', {clientX:x, clientY:y, bubbles:true})); if (document.querySelector('#tl2-det b')) return document.querySelector('#tl2-det').innerText.slice(0,120); } return ''; })()");
chk('timeline event click shows details', clicked.length > 5, clicked);
await ev("document.querySelector('#tl2-classic').click(); true"); await sleep(1200);
chk('classic timeline still available', (await ev("document.querySelectorAll('#tl-in-c .tl-it').length")) > 5, '');
// side by side: map + timeline (half width)
await ev("BEMap.open({ref:'Acts 13'})"); await sleep(3500); await ev("BEViz.timeline().then(() => true)"); await sleep(2000);
const half = await ev("(() => { const c = document.querySelector('#drawer-body canvas.vz-gl').getBoundingClientRect(), m = document.querySelector('#map-panel').getBoundingClientRect(); return { cw: Math.round(c.width), mapW: Math.round(m.width), vw: innerWidth, mapHidden: document.querySelector('#map-panel').hidden }; })()");
chk('timeline works in the half-width panel beside the map', !half.mapHidden && half.cw > 300 && half.cw < 820 && half.mapW > 300, JSON.stringify(half));
await shot('be27-map-and-timeline-1600.png');
await closeDrawer(); await sleep(300);
// journey playback
await ev("(() => { const s = document.querySelector('#map-journey'); s.value = 'journey:paul-1'; s.dispatchEvent(new Event('change')); return true; })()"); await sleep(2500);
chk('journey play controls shown', !!(await ev("!!document.querySelector('#jp-play') && !document.querySelector('#jp-bar').hidden")), '');
await ev("document.querySelector('#jp-speed').value = '2.5'; document.querySelector('#jp-play').click(); true"); await sleep(5000);
const js = await ev("JSON.stringify(Object.assign(BEJourney.state(), {cap: (document.querySelector('#jp-cap')||{}).innerText}))");
chk('journey playback moves through stops and says reconstruction', JSON.parse(js).i >= 1 && /reconstruction/.test(JSON.parse(js).cap), js);
await shot('be27-journey-playback-1600.png');
await ev("document.querySelector('#jp-play').click(); document.querySelector('#map-close').click(); true"); await sleep(500);
// 2D fallback
await ev("localStorage.setItem('be.viz.force2d','1'); location.reload(); true"); await sleep(5000);
await ev("BEViz.arcs({src:'xref', votes:5, book:''}).then(() => true)"); await sleep(2500);
chk('2D fallback draws arcs without WebGL', JSON.stringify(await ev("BEViz.active()")) === '["2d"]' && /2D/.test(await ev("document.querySelector('#vz-mode').innerText")), await ev("JSON.stringify(BEViz.active())"));
await shot('be27-arcs-2d-fallback-1600.png');
await ev("BEViz.family('person:abraham', {path:''}).then(() => true)"); await sleep(1500);
chk('2D fallback family', (await ev("JSON.stringify(BEViz.active())")) === '["2d"]', '');
await ev("localStorage.removeItem('be.viz.force2d'); true"); await closeDrawer();
// dark theme arcs
await ev("location.reload(); true"); await sleep(5000);
await ev("document.querySelector('#theme-btn').click(); BEViz.arcs({src:'xref', votes:5, book:''}).then(() => true)"); await sleep(2500);
await shot('be27-arcs-dark-1600.png'); await ev("document.querySelector('#theme-btn').click(); true");
// concordance heatmap button
await send('Page.navigate', { url: base + '/#ref=John+3&sel=John.3.16' }); await sleep(5000);
await ev("(() => { const a = document.querySelector('#words-body a.conc-s'); if (a) a.click(); return !!a; })()"); await sleep(2000);
chk('concordance has Heatmap button', !!(await ev("!!document.querySelector('#words-body .vz-heat-c')")), await ev("document.querySelector('#words-body').innerText.slice(0,120)"));
console.log('errors:', errors.length, JSON.stringify(errors).slice(0, 800));
if (errors.length) fails++;
console.log(fails ? 'RESULT: ' + fails + ' failed' : 'RESULT: all passed');
try { process.kill(-chrome.pid); } catch {}
process.exit(0);
