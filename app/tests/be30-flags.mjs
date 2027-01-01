// BE-30: contested-readings source flags in the drawer, reader badge and AI answer. Usage: node app/tests/be30-flags.mjs <base> [ai]
import { spawn } from 'node:child_process'; import fs from 'node:fs'; import path from 'node:path';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const base = process.argv[2] || 'http://127.0.0.1:8799'; const doAI = process.argv[3] === 'ai';
const prof = 'tmp/be30-profile-' + process.pid; fs.rmSync(prof, { recursive: true, force: true }); fs.mkdirSync(prof);
const chrome = spawn('google-chrome', ['--headless=new', '--no-sandbox', '--disable-gpu', '--remote-debugging-port=0', '--user-data-dir=' + prof, '--no-first-run', '--window-size=1600,1000', 'about:blank'], { detached: true });
let port; for (let i = 0; i < 100 && !port; i++) { await sleep(100); try { const c = fs.readFileSync(path.join(prof, 'DevToolsActivePort'), 'utf8').split('\n')[0]; const lst = await (await fetch('http://127.0.0.1:' + c + '/json/list')).json(); if (lst.some(t => t.type === 'page')) port = c; } catch {} }
const page = (await (await fetch('http://127.0.0.1:' + port + '/json/list')).json()).find(t => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
let id = 0; const pending = new Map(); const errors = [];
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } if (m.method === 'Runtime.exceptionThrown') errors.push(JSON.stringify(m.params.exceptionDetails).slice(0, 300)); };
const send = (method, params = {}) => new Promise(r => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async x => { const r = await send('Runtime.evaluate', { expression: x, awaitPromise: true, returnByValue: true }); if (r.result?.exceptionDetails) errors.push(JSON.stringify(r.result.exceptionDetails).slice(0, 300)); return r.result?.result?.value; };
const shot = async (f, clip) => { const s = await send('Page.captureScreenshot', Object.assign({ format: 'png' }, clip ? { clip: Object.assign({ scale: 1 }, clip) } : {})); if (!s.result?.data) { console.log('screenshot failed', f); return; } fs.writeFileSync('./shots/' + f, Buffer.from(s.result.data, 'base64')); };
await send('Emulation.setDeviceMetricsOverride', { width: 1600, height: 1000, deviceScaleFactor: 1, mobile: false }); await send('Runtime.enable');
let fails = 0; const chk = (n, ok, d) => { console.log((ok ? 'PASS ' : 'FAIL ') + n + (ok ? '' : ' | ' + String(d).slice(0, 400))); if (!ok) fails++; };
const drawerClip = async () => ev("(() => { const d = document.querySelector('#drawer'); const r = d.getBoundingClientRect(); return {x: r.x, y: r.y, width: r.width, height: Math.min(r.height, 1000 - r.y)}; })()");
// 1. Gen 3:15: red + yellow in the drawer, red dot on the badge
await send('Page.navigate', { url: 'about:blank' }); await sleep(300); await send('Page.navigate', { url: base + '/#ref=Genesis+3&sel=Gen.3.15' }); await sleep(5000);
for (let i = 0; i < 30 && !(await ev(`!!document.querySelector('#reader-body tr[data-o="Gen.3.15"] a.ibadge')`)); i++) await sleep(500);   // wait for the reader + badges
const badge = await ev("(() => { const a = document.querySelector('#reader-body tr[data-o=\"Gen.3.15\"] a.ibadge'); return a ? {dot: !!a.querySelector('.iflag-dot'), title: a.title} : null; })()");
chk('Gen 3:15 badge has a red dot', badge && badge.dot, JSON.stringify(badge));
if (!badge) console.log('DEBUG', await ev(`JSON.stringify({url: location.href, rows: document.querySelectorAll('#reader-body tr[data-o]').length, first: (document.querySelector('#reader-body tr[data-o]')||{}).dataset?.o, badges: document.querySelectorAll('#reader-body a.ibadge').length, body: document.body.innerText.slice(0, 200)})`));
const bc = await ev("(() => { const a = document.querySelector('#reader-body tr[data-o=\"Gen.3.15\"]'); a.scrollIntoView({block:'center'}); const r = a.getBoundingClientRect(); return {x: Math.max(0, r.x - 10), y: Math.max(0, r.y - 60), width: 900, height: 200}; })()"); await sleep(400);
await shot('be30-reader-badge-gen3-15.png', bc);
await ev("document.querySelector('#reader-body tr[data-o=\"Gen.3.15\"] a.ibadge').click(); true"); await sleep(1500);
let t = await ev("document.querySelector('#drawer-body').innerText");
chk('Gen 3:15 drawer: red marker with evidence', /Source could not be verified/.test(t) && /Neofiti/.test(t) && /Sefaria lacks Neofiti/.test(t), t);
chk('Gen 3:15 drawer: yellow partly supported', /Partly supported/.test(t), t);
chk('Gen 3:15 drawer: header flags', /red-flagged/.test(t), t);
await ev("(() => { const f = document.querySelector('#drawer-body .iflag.red'); if (f) f.scrollIntoView({block: 'center'}); return true; })()"); await sleep(400);
await shot('be30-drawer-gen3-15-red-yellow.png', await drawerClip());
// 2. 1 Cor 11:3 wrong attribution
await send('Page.navigate', { url: 'about:blank' }); await sleep(300); await send('Page.navigate', { url: base + '/#ref=1+Corinthians+11&sel=1Cor.11.3' }); await sleep(5000);
const b2 = await ev("!!document.querySelector('#reader-body tr[data-o=\"1Cor.11.3\"] a.ibadge .iflag-dot')");
const b3 = await ev("!!document.querySelector('#reader-body tr[data-o=\"1Cor.11.24\"] a.ibadge .iflag-dot')");
chk('1 Cor 11:3 badge red dot; 11:24 (no red flag) has none', b2 && !b3, [b2, b3]);
await ev("document.querySelector('#reader-body tr[data-o=\"1Cor.11.3\"] a.ibadge').click(); true"); await sleep(1500);
t = await ev("document.querySelector('#drawer-body').innerText");
chk('1 Cor 11:3 drawer: wrong attribution + unverifiable', /Wrong attribution/.test(t) && /Source could not be verified/.test(t) && /does not say 'source or origin'|does not say .source or origin./.test(t), t);
await ev("(() => { const f = document.querySelector('#drawer-body .iflag.red'); if (f) f.scrollIntoView({block: 'center'}); return true; })()"); await sleep(400);
await shot('be30-drawer-1cor11-3-wrong-attribution.png', await drawerClip());
// 3. corrected locator shown
await send('Page.navigate', { url: 'about:blank' }); await sleep(300); await send('Page.navigate', { url: base + '/#ref=Exodus+21&sel=Exod.21.22' }); await sleep(5000);
await ev("(() => { const a = document.querySelector('#reader-body tr[data-o=\"Exod.21.22\"] a.ibadge'); if (a) a.click(); return true; })()"); await sleep(1500);
t = await ev("document.querySelector('#drawer-body').innerText");
chk('Exod 21:22 drawer shows corrected locator', /Nezikin 8/.test(t) && /locator corrected; was: Mekhilta de-Rabbi Ishmael, Mishpatim 8/.test(t), t);
// 4. unflagged verse drawer unchanged in substance
await send('Page.navigate', { url: 'about:blank' }); await sleep(300); await send('Page.navigate', { url: base + '/#ref=John+3&sel=John.3.16' }); await sleep(4000);
const jb = await ev("(() => { const a = document.querySelector('#reader-body a.ibadge'); return a ? {id: a.dataset.interp, dot: !!a.querySelector('.iflag-dot')} : null; })()");
console.log('john3 badge:', JSON.stringify(jb));
if (doAI) {
  await send('Page.navigate', { url: 'about:blank' }); await sleep(300); await send('Page.navigate', { url: base + '/#ref=Genesis+3&sel=Gen.3.15' }); await sleep(4000);
  await ev("(() => { const i = document.querySelector('#ask-input'); i.value = 'What does Genesis 3:15 mean? Who is the seed of the woman?'; document.querySelector('#ask-btn').click(); return true; })()");
  let done = false; for (let i = 0; i < 240 && !done; i++) { await sleep(1000); done = await ev("!document.querySelector('#ask-wait') && !!document.querySelector('#ask-out .turn.ai')"); }
  await sleep(1500);
  const a = await ev("document.querySelector('#ask-out').innerText");
  chk('AI answer shows the source flag', /Source flags on the contested readings used here/.test(a) && /Red flag/.test(a), a.slice(-1500));
  console.log('AI conversation:', await ev("typeof S !== 'undefined' ? S.conv : null"));
  await ev("(() => { const o = document.querySelector('#ask-out'); const f = [...o.querySelectorAll('*')].find(e => /Source flags on the contested readings/.test(e.textContent) && e.children.length === 0); if (f) f.scrollIntoView({block: 'center'}); return true; })()"); await sleep(500);
  await shot('be30-ai-answer-gen3-15-flag.png');
}
console.log('errors:', errors); console.log(fails ? 'RESULT: ' + fails + ' failed' : 'RESULT: all passed');
try { ws.close(); } catch {} try { process.kill(-chrome.pid, 'SIGTERM'); } catch {} process.exit(0);
