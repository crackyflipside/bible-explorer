// UI surfaces sweep. Usage: node app/tests/ui-surfaces.mjs <base> <prefix> [widths] <base>
import { spawn } from 'node:child_process'; import fs from 'node:fs'; import path from 'node:path';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const base = process.argv[2] || 'http://127.0.0.1:8797';
const prof = 'tmp/uisurf-profile'; fs.rmSync(prof, { recursive: true, force: true }); fs.mkdirSync(prof);
const chrome = spawn('google-chrome', ['--headless=new', '--no-sandbox', '--disable-gpu', '--remote-debugging-port=0', '--user-data-dir=' + prof, '--no-first-run', 'about:blank'], { detached: true });
let port; for (let i = 0; i < 100 && !port; i++) { await sleep(100); try { const c = fs.readFileSync(path.join(prof, 'DevToolsActivePort'), 'utf8').split('\n')[0]; const lst = await (await fetch('http://127.0.0.1:' + c + '/json/list')).json(); if (lst.some(t => t.type === 'page')) port = c; } catch {} }
const page = (await (await fetch('http://127.0.0.1:' + port + '/json/list')).json()).find(t => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
let id = 0; const pending = new Map(); const errors = [];
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } if (m.method === 'Runtime.exceptionThrown') errors.push(JSON.stringify(m.params.exceptionDetails).slice(0, 300)); };
const send = (method, params = {}) => new Promise(r => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async x => { const r = await send('Runtime.evaluate', { expression: x, awaitPromise: true, returnByValue: true }); if (r.result?.exceptionDetails) errors.push(JSON.stringify(r.result.exceptionDetails).slice(0, 300)); return r.result?.result?.value; };
const prefix = process.argv[3] || 'ui-s'; const widths = (process.argv[4] || '1280,1920').split(',').map(Number);
const shot = async f => { const s = await send('Page.captureScreenshot', { format: 'png' }); fs.writeFileSync('./shots/' + f, Buffer.from(s.result.data, 'base64')); };
const fn = f => '(' + f.toString() + ')()';
let issues = 0; const note = (w, name, msg) => { issues++; console.log('ISSUE ' + w + ' ' + name + ': ' + msg); };
const overflow = fn(() => { const out = []; document.querySelectorAll('#drawer-body, #reader-body, #words-body, #xref-body, #ents-body, #notes-body, #ask-out').forEach(e => { if (e.offsetParent && e.scrollWidth > e.clientWidth + 4) out.push(e.id + ' ' + e.scrollWidth + '>' + e.clientWidth); }); return out; });
const surfaces = [
  ['reader', "S.ref = 'Judges 6'; S.sel = 'Judg.6.12'; load().then(() => { select('Judg.6.12'); return true; })", 2500, false],
  ['speakers', "localStorage.setItem('be.speakers', JSON.stringify({on:true, red:true})); delete document.querySelector('#reader-body').dataset.spk; BESpeakers.paint().then(() => { const r = document.querySelector('#reader-body tr[data-o=\"Judg.6.12\"]'); if (r) r.scrollIntoView({block:'center'}); return true; })", 2500, false],
  ['alt-orig', "S.alt = 'orig'; words('Judg.6.12').then(() => true)", 2000, false],
  ['alt-lat', "document.querySelector('#alt-sw button:nth-child(3)') && document.querySelector('#alt-sw button:nth-child(3)').click(); true", 2000, false],
  ['guide', "localStorage.setItem('be.speakers', JSON.stringify({on:false})); BEGuide(); true", 4000, true],
  ['topics', "BESpeakers.topics('nave','F'); true", 2500, true],
  ['search-all', "BEExplore.searchAll('grace faith').then(() => true)", 4000, true],
  ['timeline', "BEExplore.timeline().then(() => true)", 3000, true],
  ['family', "BEExplore.family('person:david').then(() => true)", 2500, true],
  ['help', "document.querySelector('#help-btn').click(); true", 2500, true],
  ['reference', "document.querySelector('#drawer').hidden = true; document.querySelector('#ref-btn').click(); true", 3000, false],
  ['reference-and-guide', "BEGuide(); true", 3500, true],
  ['reference-closed', "BERef.close(); document.querySelector('#drawer').hidden = true; true", 800, false],
];
for (const W of widths) {
  await send('Emulation.setDeviceMetricsOverride', { width: W, height: 900, deviceScaleFactor: 1, mobile: false }); await send('Runtime.enable');
  await send('Page.navigate', { url: base + '/#ref=Judges+6&sel=Judg.6.12' }); await sleep(4500);
  for (const [name, js, wait, drawer] of surfaces) {
    if (!drawer) await ev("document.querySelector('#drawer').hidden = true; true");
    const before = errors.length; await ev(js); await sleep(wait);
    const o = await ev(overflow); if (o && o.length) note(W, name, 'horizontal overflow ' + JSON.stringify(o));
    const clipped = await ev(fn(() => { const out = []; const lim = document.querySelector('#drawer').hidden ? innerWidth : document.querySelector('#drawer').getBoundingClientRect().left; document.querySelectorAll('#main *, #toolbar *').forEach(e => { if (!e.offsetParent || e.closest('#drawer')) return; const b = e.getBoundingClientRect(); if (b.width && b.right > lim + 2 && ['BUTTON','SELECT','A'].includes(e.tagName) && !e.closest('.bemenu-pop')) out.push((e.id || e.textContent || '').slice(0, 20)); }); return out.slice(0, 5); }));
    if (clipped && clipped.length) note(W, name, 'controls under the drawer / off-screen ' + JSON.stringify(clipped));
    if (errors.length > before) note(W, name, 'console errors ' + errors.slice(before).map(e => e.slice(0, 160)).join(' | '));
    await shot(prefix + '-' + name + '-' + W + '.png');
  }
}
console.log('RESULT: ' + issues + ' issues; errors total ' + errors.length);
ws.close(); try { process.kill(-chrome.pid, 'SIGTERM'); } catch {} process.exit(0);
