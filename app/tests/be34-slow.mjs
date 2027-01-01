// Slower read-aloud speeds (0.5x, 0.4x) and speed remembered per language. Usage: node app/tests/be34-slow.mjs <base> [shots]
import { spawn } from 'node:child_process'; import fs from 'node:fs'; import path from 'node:path';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const base = process.argv[2] || 'http://127.0.0.1:8798'; const shots = process.argv[3] === 'shots';
const prof = 'tmp/be34-profile-' + process.pid; fs.rmSync(prof, { recursive: true, force: true }); fs.mkdirSync(prof);
const chrome = spawn('google-chrome', ['--headless=new', '--no-sandbox', '--disable-gpu', '--autoplay-policy=no-user-gesture-required', '--remote-debugging-port=0', '--user-data-dir=' + prof, '--no-first-run', 'about:blank'], { detached: true });
let port; for (let i = 0; i < 100 && !port; i++) { await sleep(100); try { port = fs.readFileSync(path.join(prof, 'DevToolsActivePort'), 'utf8').split('\n')[0]; } catch {} }
const page = (await (await fetch('http://127.0.0.1:' + port + '/json/list')).json()).find(t => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
let id = 0; const pending = new Map(); const errors = []; const reqs = [];
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
  if (m.method === 'Runtime.exceptionThrown') errors.push(JSON.stringify(m.params.exceptionDetails).slice(0, 200));
  if (m.method === 'Network.requestWillBeSent' && m.params.request.url.includes('api/tts/speak')) reqs.push(m.params.request.url); };
const send = (method, params = {}) => new Promise(r => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async x => { const r = await send('Runtime.evaluate', { expression: x, awaitPromise: true, returnByValue: true }); if (r.result?.exceptionDetails) errors.push(JSON.stringify(r.result.exceptionDetails).slice(0, 200)); return r.result?.result?.value; };
let fails = 0; const chk = (n, ok, d) => { console.log((ok ? 'PASS ' : 'FAIL ') + n + (ok ? '' : ' | ' + String(JSON.stringify(d)).slice(0, 300))); if (!ok) fails++; };
await send('Runtime.enable'); await send('Network.enable');
await send('Emulation.setDeviceMetricsOverride', { width: 1600, height: 900, deviceScaleFactor: 1, mobile: false });
const load = async (ref, osis) => { await send('Page.navigate', { url: 'about:blank' }); await sleep(300); await send('Page.navigate', { url: base + '/#ref=' + ref + '&sel=' + osis }); await sleep(5000);
  for (let i = 0; i < 20 && !(await ev("!!document.querySelector('#tts-speed')")); i++) await sleep(500); };
const pickAlt = async (osis, alt) => { await ev("(()=>{const b=document.querySelector('#alt-sw button[data-alt=\"" + alt + "\"]'); if (b && !b.classList.contains('on')) b.click(); return true})()"); await sleep(1500);
  await ev("(()=>{const tr=document.querySelector('#reader-body tr[data-o=\"" + osis + "\"]'); tr && tr.click(); return true})()"); await sleep(2500); };
const setSpeed = async v => { await ev("(()=>{const s=document.querySelector('#tts-speed'); s.value='" + v + "'; s.dispatchEvent(new Event('change')); return true})()"); await sleep(300); };
const selVal = () => ev("document.querySelector('#tts-speed').value");
const opts = () => ev("[...document.querySelector('#tts-speed').options].map(o => o.value + ':' + o.textContent).join(' ')");
const lang = () => ev("JSON.stringify(BETTS.lang())");

await load('Gen+1', 'Gen.1.1'); await pickAlt('Gen.1.1', 'orig');
chk('Gen 1 original pane is Hebrew', /"lang":"he"/.test(await lang()), await lang());
const o = await opts(); console.log('options', o);
chk('speed list has 0.4x and 0.5x', /(^| )0\.4:/.test(o) && /(^| )0\.5:/.test(o), o);
chk('default speed is steady 0.85', (await selVal()) === '0.85', await selVal());
await setSpeed('0.4');
chk('Hebrew speed set to 0.4', (await selVal()) === '0.4', await selVal());
if (shots) { await ev("document.querySelector('#tts-speed').scrollIntoView({block:'center'}); true"); const s = await send('Page.captureScreenshot', { format: 'png' }); fs.writeFileSync('./shots/slow-hebrew-speed-control.png', Buffer.from(s.result.data, 'base64')); }
reqs.length = 0;
await send('Runtime.evaluate', { expression: "document.querySelector('#tts-play').click(); true", userGesture: true }); await sleep(4000);
const st = await ev("JSON.stringify(BETTS.state())"); console.log('hebrew play', st, reqs.map(u => u.replace(/text=[^&]*/, 'text=..')).join(' '));
chk('Hebrew read-aloud asks the bundled voice for speed 0.4', reqs.some(u => /speed=0\.4(&|$)/.test(u)) || /browser:/.test(st), { reqs, st });
await ev("BETTS.stop(); true");
await pickAlt('Gen.1.1', 'lat');
chk('Latin pane shows Latin', /"lang":"la"/.test(await lang()), await lang());
chk('Latin keeps its own speed (still 0.85, not Hebrew 0.4)', (await selVal()) === '0.85', await selVal());
await setSpeed('0.5');
await pickAlt('Gen.1.1', 'orig');
chk('back to Hebrew: shows Hebrew speed 0.4', /"lang":"he"/.test(await lang()) && (await selVal()) === '0.4', [await lang(), await selVal()]);
await pickAlt('Gen.1.1', 'lat');
chk('back to Latin: shows Latin speed 0.5', (await selVal()) === '0.5', await selVal());
await load('Gen+1', 'Gen.1.1'); await pickAlt('Gen.1.1', 'orig');
chk('after reload Hebrew speed still 0.4', (await selVal()) === '0.4', await selVal());
await pickAlt('Gen.1.1', 'lat');
chk('after reload Latin speed still 0.5', (await selVal()) === '0.5', await selVal());
await load('John+3', 'John.3.16'); await pickAlt('John.3.16', 'orig');
chk('John 3 original is Greek, Greek speed still default 0.85', /"lang":"grc"/.test(await lang()) && (await selVal()) === '0.85', [await lang(), await selVal()]);
await pickAlt('John.3.16', 'alt');
chk('John 3 alternate is Hebrew, uses Hebrew speed 0.4', /"lang":"he"/.test(await lang()) && (await selVal()) === '0.4', [await lang(), await selVal()]);
console.log('stored', await ev("localStorage.getItem('be.tts.speeds')"));
console.log('errors', JSON.stringify(errors));
console.log(fails ? 'RESULT: ' + fails + ' failed' : 'RESULT: all passed');
try { process.kill(chrome.pid); } catch {}
process.exit(0);
