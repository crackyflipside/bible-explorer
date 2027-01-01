// BE-13 phase 2: Alternate language pane. Usage: node app/tests/be13p2-alt.mjs <base>
import { spawn } from 'node:child_process'; import fs from 'node:fs'; import path from 'node:path';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const base = process.argv[2] || 'http://127.0.0.1:8797';
const prof = 'tmp/be13p2-profile'; fs.rmSync(prof, { recursive: true, force: true }); fs.mkdirSync(prof);
const chrome = spawn('google-chrome', ['--headless=new', '--no-sandbox', '--disable-gpu', '--remote-debugging-port=0', '--user-data-dir=' + prof, '--no-first-run', 'about:blank'], { detached: true });
let port; for (let i = 0; i < 100 && !port; i++) { await sleep(100); try { const c = fs.readFileSync(path.join(prof, 'DevToolsActivePort'), 'utf8').split('\n')[0]; const lst = await (await fetch('http://127.0.0.1:' + c + '/json/list')).json(); if (lst.some(t => t.type === 'page')) port = c; } catch {} }
const page = (await (await fetch('http://127.0.0.1:' + port + '/json/list')).json()).find(t => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
let id = 0; const pending = new Map(); const errors = [];
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } if (m.method === 'Runtime.exceptionThrown') errors.push(JSON.stringify(m.params.exceptionDetails).slice(0, 300)); };
const send = (method, params = {}) => new Promise(r => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async x => { const r = await send('Runtime.evaluate', { expression: x, awaitPromise: true, returnByValue: true }); if (r.result?.exceptionDetails) errors.push(JSON.stringify(r.result.exceptionDetails).slice(0, 300)); return r.result?.result?.value; };
await send('Emulation.setDeviceMetricsOverride', { width: 1600, height: 1000, deviceScaleFactor: 1, mobile: false });
await fetch(base + '/api/view-state', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
await send('Page.navigate', { url: base + '/' }); await sleep(3500);
await ev("localStorage.clear(); localStorage.setItem('bible_words_h', '560'); localStorage.setItem('bible_side_w', '560'); true");
await send('Page.navigate', { url: base + '/' }); await sleep(4000);
const shot = async name => { const s = await send('Page.captureScreenshot', { format: 'png' }); fs.writeFileSync('./shots/' + (name.startsWith('be13p3-') ? '' : 'be13p2-') + name + '.png', Buffer.from(s.result.data, 'base64')); };
let fails = 0; const chk = (n, ok, d) => { console.log((ok ? 'PASS ' : 'FAIL ') + n + (ok ? '' : ' | ' + d)); if (!ok) fails++; };
async function go(ref, sel) { await ev("S.ref = " + JSON.stringify(ref) + "; S.sel = " + JSON.stringify(sel) + "; load()"); await sleep(2500); }
async function pick(k) { await ev("document.querySelector('#alt-sw button[data-alt=\"" + k + "\"]').click(); true"); await sleep(1500); }
const pane = () => ev("document.querySelector('#words-panel').innerText");
chk('pane renamed', /Alternate language/.test(await pane()), (await pane()).slice(0, 80));
await go('Genesis 1', 'Gen.1.1');
chk('OT switch order Hebrew, Greek (LXX), Latin', (await ev("[...document.querySelectorAll('#alt-sw button')].map(b => b.textContent).join('|')")) === 'Hebrew (Masoretic)|Greek (LXX)|Latin (Vulgate)', await ev("document.querySelector('#alt-sw').innerText"));
await shot('gen1-hebrew');
{ const lab = await ev("document.querySelector('#alt-sw').innerText"); const src = await ev("document.querySelector('#words-src').textContent"); chk('OT Hebrew source line', /Hebrew \(Masoretic\)/.test(src) && !/TAGNT/.test(src), src); await shot('be13p3-labels-ot'); console.log('OT buttons:', lab, '| src:', src); }
await pick('alt'); let t = await pane(); chk('Gen 1:1 LXX words with transliteration', /archē/.test(t) && /ἐποίησεν/.test(t) && /theos/.test(t), t.slice(0, 300)); { const src = await ev("document.querySelector('#words-src').textContent"); chk('LXX source line only', /^Greek \(LXX\)/.test(src) && !/STEPBible TAHOT/.test(src), src); }
await shot('gen1-lxx');
await pick('lat'); t = await pane(); chk('Gen 1:1 Latin + Douay-Rheims', /In principio creavit Deus/.test(t) && /Douay-Rheims/.test(t), t.slice(0, 300)); { const src = await ev("document.querySelector('#words-src').textContent"); chk('Latin source line only', /^Latin \(Vulgate\)/.test(src) && /Douay/.test(src) && !/STEPBible/.test(src), src); }
await shot('gen1-latin');
await go('Psalm 23', 'Ps.23.1'); await pick('alt'); t = await pane(); chk('Ps 23:1 LXX = Swete 22:1 with numbering note', /Swete numbers this 22:1/.test(t) && /ποιμαίνει/.test(t), t.slice(0, 300)); await shot('ps23-lxx');
await pick('lat'); t = await pane(); chk('Ps 23:1 Vulgate 22:1 with note', /Vulgate numbers this Psalm 22:1/.test(t) && /Dominus regit me/.test(t), t.slice(0, 300)); await shot('ps23-latin');
await go('John 1', 'John.1.1');
chk('NT switch order Greek, Hebrew (Delitzsch), Latin', (await ev("[...document.querySelectorAll('#alt-sw button')].map(b => b.textContent).join('|')")) === 'Greek (TAGNT)|Hebrew (Delitzsch)|Latin (Vulgate)', await ev("document.querySelector('#alt-sw').innerText"));
t = await pane(); chk('NT position kept: Latin at John 1:1', /In principio erat Verbum/.test(t), t.slice(0, 200));
await pick('alt'); t = await pane(); chk('John 1:1 Delitzsch words + consonant transliteration', /בראשית/.test(t) && /brʾšyt/.test(t), t.slice(0, 300)); { const src = await ev("document.querySelector('#words-src').textContent"); chk('Delitzsch source line only', /^Hebrew \(Delitzsch\)/.test(src) && !/TAHOT\/TAGNT/.test(src), src); }
await shot('john1-delitzsch');
await pick('orig'); t = await pane(); chk('John 1:1 Greek original, bold transliteration first', /En/.test(t) && /Ἐν/.test(t), t.slice(0, 200)); { const lab = await ev("document.querySelector('#alt-sw').innerText"); const src = await ev("document.querySelector('#words-src').textContent"); chk('NT Greek source line', /^Greek \(TAGNT\)/.test(src), src); await shot('be13p3-labels-nt'); console.log('NT buttons:', lab, '| src:', src); }
await shot('john1-greek');
await go('1 John 5', '1John.5.7'); await pick('lat'); t = await pane();
chk('1 John 5:7 textual note (Comma Johanneum)', /Textual note:/.test(t) && /Comma Johanneum/.test(t), t.slice(0, 400));
chk('TN mark in reader at 1 John 5:7', !!(await ev("!!document.querySelector('#reader-body tr[data-o=\"1John.5.7\"] .tnb')")), '');
await shot('1john5-latin-textual-note');
await go('Romans 8', 'Rom.8.28'); await pick('alt'); t = await pane(); chk('Rom 8:28 Delitzsch', /לאהבי|ידענו/.test(t), t.slice(0, 200)); await shot('rom8-delitzsch');
await pick('lat'); t = await pane(); chk('Rom 8:28 Latin', /diligentibus Deum/.test(t), t.slice(0, 200)); await shot('rom8-latin');
await ev("document.querySelector('#words-body tr.altw')?.click(); true");
await sleep(2500);
await send('Page.navigate', { url: base + '/' }); await sleep(4500);
chk('choice remembered after reload (Latin)', (await ev("S.alt")) === 'lat' && /Latin/.test(await ev("document.querySelector('#alt-sw .on')?.textContent || ''")), await ev("S.alt"));
chk('view state has alt', /"alt":"lat"/.test(await ev("localStorage.getItem('bible_view_state') || ''")), '');
console.log('errors:', errors); console.log(fails ? 'RESULT: ' + fails + ' failed' : 'RESULT: all passed');
ws.close(); try { process.kill(-chrome.pid, 'SIGTERM'); } catch {}
process.exit(0);
