// UI sweep: node app/tests/ui-sweep.mjs <base> <prefix> <base>
import { spawn } from 'node:child_process'; import fs from 'node:fs'; import path from 'node:path';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const base = process.argv[2] || 'http://127.0.0.1:8797';
const prof = 'tmp/uisweep-profile'; fs.rmSync(prof, { recursive: true, force: true }); fs.mkdirSync(prof);
const chrome = spawn('google-chrome', ['--headless=new', '--no-sandbox', '--disable-gpu', '--remote-debugging-port=0', '--user-data-dir=' + prof, '--no-first-run', 'about:blank'], { detached: true });
let port; for (let i = 0; i < 100 && !port; i++) { await sleep(100); try { const c = fs.readFileSync(path.join(prof, 'DevToolsActivePort'), 'utf8').split('\n')[0]; const lst = await (await fetch('http://127.0.0.1:' + c + '/json/list')).json(); if (lst.some(t => t.type === 'page')) port = c; } catch {} }
const page = (await (await fetch('http://127.0.0.1:' + port + '/json/list')).json()).find(t => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
let id = 0; const pending = new Map(); const errors = [];
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } if (m.method === 'Runtime.exceptionThrown') errors.push(JSON.stringify(m.params.exceptionDetails).slice(0, 300)); };
const send = (method, params = {}) => new Promise(r => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async x => { const r = await send('Runtime.evaluate', { expression: x, awaitPromise: true, returnByValue: true }); if (r.result?.exceptionDetails) errors.push(JSON.stringify(r.result.exceptionDetails).slice(0, 300)); return r.result?.result?.value; };
const prefix = process.argv[3] || 'ui';
const shot = async f => { const s = await send('Page.captureScreenshot', { format: 'png' }); fs.writeFileSync('./shots/' + f, Buffer.from(s.result.data, 'base64')); };
let issues = 0;
for (const W of [1280, 1600, 1920]) {
  await send('Emulation.setDeviceMetricsOverride', { width: W, height: 900, deviceScaleFactor: 1, mobile: false }); await send('Runtime.enable');
  await send('Page.navigate', { url: base + '/#ref=Judges+6&sel=Judg.6.12' }); await sleep(4500);
  for (const drawer of [false, true]) {
    await ev("(() => { const d = document.querySelector('#drawer'); if (" + drawer + ") { d.hidden = false; d.classList.add('wide'); document.querySelector('#drawer-title').textContent = 'Check'; } else d.hidden = true; return true; })()"); await sleep(600);
    const bad = await ev("(" + (() => { const out = []; const rb = document.querySelector('#reader').getBoundingClientRect(); const dr = document.querySelector('#drawer'); const dl = dr.hidden ? 1e9 : dr.getBoundingClientRect().left;
      const lim = Math.min(innerWidth, dl); const mainR = document.querySelector('#main').getBoundingClientRect().right; if (mainR > lim + 1) out.push('main right ' + Math.round(mainR) + '>' + Math.round(lim));
      document.querySelectorAll('#toolbar *, #reader > .ph *, .study-bar *').forEach(e => { if (e.hidden || !e.offsetParent) return; const b = e.getBoundingClientRect(); if (b.width === 0) return; if (['BUTTON','SELECT','INPUT','LABEL','A'].includes(e.tagName) && (b.right > lim + 1 || b.left < 0 || b.bottom > innerHeight)) out.push((e.id || e.textContent || e.tagName).trim().slice(0, 24) + '@' + Math.round(b.right) + '>' + Math.round(lim)); });
      const top = [...document.querySelectorAll('#reader > .ph, .study-bar')].map(e => e.scrollWidth > e.clientWidth + 1 ? (e.className || e.id) + ' scroll ' + e.scrollWidth + '>' + e.clientWidth : '').filter(Boolean);
      return out.concat(top); }).toString() + ")()");
    const n = (bad || []).length; issues += n;
    console.log((n ? 'ISSUE ' : 'ok    ') + W + ' drawer=' + drawer + (n ? ' ' + JSON.stringify(bad).slice(0, 400) : ''));
    await shot(prefix + '-' + W + (drawer ? '-drawer' : '') + '.png');
  }
}
console.log('errors:', errors.length, errors.map(e => e.slice(0, 200)).slice(0, 3)); console.log('RESULT: ' + issues + ' layout issues');
ws.close(); try { process.kill(-chrome.pid, 'SIGTERM'); } catch {} process.exit(0);
