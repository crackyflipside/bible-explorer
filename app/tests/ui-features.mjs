// UI existing-feature check. Usage: node app/tests/ui-features.mjs <base> <prefix> <base>
import { spawn } from 'node:child_process'; import fs from 'node:fs'; import path from 'node:path';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const base = process.argv[2] || 'http://127.0.0.1:8797';
const prof = 'tmp/uifeat-profile'; fs.rmSync(prof, { recursive: true, force: true }); fs.mkdirSync(prof);
const chrome = spawn('google-chrome', ['--headless=new', '--no-sandbox', '--disable-gpu', '--remote-debugging-port=0', '--user-data-dir=' + prof, '--no-first-run', 'about:blank'], { detached: true });
let port; for (let i = 0; i < 100 && !port; i++) { await sleep(100); try { const c = fs.readFileSync(path.join(prof, 'DevToolsActivePort'), 'utf8').split('\n')[0]; const lst = await (await fetch('http://127.0.0.1:' + c + '/json/list')).json(); if (lst.some(t => t.type === 'page')) port = c; } catch {} }
const page = (await (await fetch('http://127.0.0.1:' + port + '/json/list')).json()).find(t => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
let id = 0; const pending = new Map(); const errors = [];
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } if (m.method === 'Runtime.exceptionThrown') errors.push(JSON.stringify(m.params.exceptionDetails).slice(0, 300)); };
const send = (method, params = {}) => new Promise(r => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async x => { const r = await send('Runtime.evaluate', { expression: x, awaitPromise: true, returnByValue: true }); if (r.result?.exceptionDetails) errors.push(JSON.stringify(r.result.exceptionDetails).slice(0, 300)); return r.result?.result?.value; };
const prefix = process.argv[3] || 'ui-f';
const shot = async f => { const s = await send('Page.captureScreenshot', { format: 'png' }); fs.writeFileSync('./shots/' + f, Buffer.from(s.result.data, 'base64')); };
let fails = 0; const chk = (n, ok, d) => { console.log((ok ? 'PASS ' : 'FAIL ') + n + (ok ? '' : ' | ' + String(d).slice(0, 300))); if (!ok) fails++; };
for (const W of [1280, 1920]) {
await send('Emulation.setDeviceMetricsOverride', { width: W, height: 900, deviceScaleFactor: 1, mobile: false }); await send('Runtime.enable');
await send('Page.navigate', { url: base + '/#ref=John+3&sel=John.3.16' }); await sleep(5000);
// hover details on a cross reference
await ev("select('John.3.16'); true"); await sleep(1500);
await ev("(() => { const a = document.querySelector('#xref-body a.r[data-o]'); if (a) a.dispatchEvent(new PointerEvent('pointerover', {bubbles: true})); return true; })()"); await sleep(1500);
chk(W + ' hover preview appears with verse text', /\w{4,}/.test(await ev("(document.querySelector('#vprev') || {}).innerText || ''")), await ev("(document.querySelector('#vprev') || {}).innerText || 'none'"));
await shot(prefix + '-hover-' + W + '.png');
// divine names toggle
const dn0 = await ev("document.querySelectorAll('#reader-body .dnw, #reader-body td.dn').length");
await ev("document.querySelector('#names-box').click(); true"); await sleep(1500);
const dn1 = await ev("document.querySelectorAll('#reader-body td.dn').length");
chk(W + ' divine names toggle changes the column', dn0 !== dn1, dn0 + '/' + dn1); await ev("document.querySelector('#names-box').click(); true"); await sleep(800);
// help
await ev("document.querySelector('#help-btn').click(); true"); await sleep(2500);
const ht = await ev("document.querySelector('#drawer-body').innerText");
chk(W + ' help opens with topics', /Ask how to use/.test(ht), ht.slice(0, 80));
chk(W + ' help chat box present', !!(await ev("!!document.querySelector('#drawer-body textarea, #drawer-body input[type=text], #drawer-body input:not([type])')")), '');
await shot(prefix + '-help-' + W + '.png'); await ev("document.querySelector('#drawer-close').click(); true");
// Reference panel with Wikipedia tab
await ev("document.querySelector('#ref-btn').click(); true"); await sleep(2500);
chk(W + ' reference panel opens with Wikipedia and dictionaries', !(await ev("document.querySelector('#ref-panel').hidden")) && /Wikipedia/.test(await ev("document.querySelector('#ref-panel').innerText")), '');
await shot(prefix + '-reference-' + W + '.png'); await ev("BERef.close(); true");
// ask panel: mode list, scope button
chk(W + ' ask panel controls', (await ev("document.querySelectorAll('#ask-mode option').length")) >= 5 && !!(await ev("!!document.querySelector('#ask-input') && !!document.querySelector('#ask-btn')")), '');
// view-state remembered after drawer panels: speakers off by default
chk(W + ' speaker colours off by default', !(await ev("document.querySelector('#reader-body').classList.contains('spk-on')")), '');
}
console.log('errors:', errors.length, errors.slice(0, 2).map(e => e.slice(0, 160))); console.log(fails ? 'RESULT: ' + fails + ' failed' : 'RESULT: all passed');
ws.close(); try { process.kill(-chrome.pid, 'SIGTERM'); } catch {} process.exit(0);
