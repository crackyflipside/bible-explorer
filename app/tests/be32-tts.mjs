// BE-32 hear alternate language. Usage: node app/tests/be32-tts.mjs <base>
// BE-28 side-by-side panels. Usage: node app/tests/be28-panels.mjs <base> <prefix> [check] <base>
import { spawn } from 'node:child_process'; import fs from 'node:fs'; import path from 'node:path';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const base = process.argv[2] || 'http://127.0.0.1:8797';
const prof = 'tmp/be32-profile-' + process.pid; fs.rmSync(prof, { recursive: true, force: true }); fs.mkdirSync(prof);
const chrome = spawn('google-chrome', ['--headless=new', '--no-sandbox', '--disable-gpu', '--remote-debugging-port=0', '--user-data-dir=' + prof, '--no-first-run', 'about:blank'], { detached: true });
let port; for (let i = 0; i < 100 && !port; i++) { await sleep(100); try { const c = fs.readFileSync(path.join(prof, 'DevToolsActivePort'), 'utf8').split('\n')[0]; const lst = await (await fetch('http://127.0.0.1:' + c + '/json/list')).json(); if (lst.some(t => t.type === 'page')) port = c; } catch {} }
const page = (await (await fetch('http://127.0.0.1:' + port + '/json/list')).json()).find(t => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
let id = 0; const pending = new Map(); const errors = [];
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } if (m.method === 'Runtime.exceptionThrown') errors.push(JSON.stringify(m.params.exceptionDetails).slice(0, 300)); };
const send = (method, params = {}) => new Promise(r => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async x => { const r = await send('Runtime.evaluate', { expression: x, awaitPromise: true, returnByValue: true }); if (r.result?.exceptionDetails) errors.push(JSON.stringify(r.result.exceptionDetails).slice(0, 300)); return r.result?.result?.value; };
const prefix = process.argv[3] || 'be28'; const check = process.argv[4] === 'check';
const shot = async f => { const s = await send('Page.captureScreenshot', { format: 'png' }); fs.writeFileSync('./shots/' + f, Buffer.from(s.result.data, 'base64')); };
let fails = 0; const chk = (n, ok, d) => { console.log((ok ? 'PASS ' : 'FAIL ') + n + (ok ? '' : ' | ' + JSON.stringify(d === undefined ? '' : d).slice(0, 300))); if (!ok) fails++; };
const clickSel = async sel => { const r = await send('Runtime.evaluate', { expression: `(()=>{const e=document.querySelector(${JSON.stringify(sel)}); if(e) e.click(); return !!e})()`, userGesture: true, returnByValue: true }); return r.result && r.result.result && r.result.result.value; };
const st = () => ev("BETTS.state()");
const pick = async (ref, osis, alt) => { await send('Page.navigate', { url: base + '/#ref=' + ref + '&sel=' + osis }); await sleep(5000); await ev(`(()=>{const b=document.querySelector('#alt-sw button[data-alt="${alt}"]'); if (b && !b.classList.contains('on')) b.click(); return true})()`); await sleep(2000); await ev(`(()=>{const tr=document.querySelector('#reader-body tr[data-o="${osis}"]'); tr && tr.click(); return true})()`); await sleep(2500); };
await send('Runtime.enable');
await send('Emulation.setDeviceMetricsOverride', { width: 1600, height: 900, deviceScaleFactor: 1, mobile: false });
await pick('John+3', 'John.3.16', 'orig');
chk('button present in alternate pane', await ev("!!document.querySelector('#tts-play')"));
console.log('lang', JSON.stringify(await ev("BETTS.lang()")));
await clickSel('#tts-play'); await sleep(1500);
let s = await st(); console.log('playing', JSON.stringify(s));
chk('play starts (button shows Stop)', s.playing && await ev("document.querySelector('#tts-play').textContent.includes('Stop')"), s);
chk('verse highlighted while reading', await ev("!!document.querySelector('#reader-body tr.tts-reading')"), s);
chk('Greek original uses bundled Greek voice (no Windows Greek voice in this browser)', /bundled Piper/.test(s.msg), s);
await shot('be32-playing-greek.png');
await clickSel('#tts-play'); await sleep(500);
s = await st(); chk('stop button stops', !s.playing && await ev("document.querySelector('#tts-play').textContent.includes('Hear')") && !(await ev("!!document.querySelector('.tts-reading')")), s);
await ev("(()=>{const s=document.querySelector('#tts-speed'); s.value='0.6'; s.dispatchEvent(new Event('change')); return true})()");
await send('Page.reload'); await sleep(5000);
chk('speed remembered after reload', await ev("document.querySelector('#tts-speed').value") === '0.6', await ev("document.querySelector('#tts-speed').value"));
await ev("(()=>{const s=document.querySelector('#tts-speed'); s.value='0.85'; s.dispatchEvent(new Event('change')); return true})()");
// language switching
for (const [ref, osis, k, want] of [['John+3', 'John.3.16', 'alt', 'Hebrew (Delitzsch)'], ['John+3', 'John.3.16', 'lat', 'Latin (Vulgate)'], ['Gen+1', 'Gen.1.1', 'orig', 'Hebrew (Masoretic)'], ['Gen+1', 'Gen.1.1', 'alt', 'Greek (LXX)'], ['Gen+1', 'Gen.1.1', 'lat', 'Latin (Vulgate)']]) {
  console.log('pick', ref, k); await pick(ref, osis, k); console.log('picked');
  const L = await ev("BETTS.lang()");
  console.log('clicking'); await clickSel('#tts-play'); console.log('clicked'); await sleep(1800);
  s = await st(); console.log('switch', ref, k, JSON.stringify(L), JSON.stringify(s));
  chk(osis + ' ' + want + ': language chosen and spoken', L.label === want && s.playing && s.msg.startsWith(want), { L, s });
  if (want.startsWith('Latin') && osis === 'Gen.1.1') await shot('be32-latin.png');
  if (want.startsWith('Hebrew (Mas')) await shot('be32-hebrew-ot.png');
  await ev("BETTS.stop(); true"); await sleep(300);
}
// range: select text across John 3:16-18
await pick('John+3', 'John.3.16', 'orig');
await ev("(()=>{const a=document.querySelector('#reader-body tr[data-o=\"John.3.16\"] td:last-child'); const b=document.querySelector('#reader-body tr[data-o=\"John.3.18\"] td:last-child'); const r=document.createRange(); r.setStartBefore(a); r.setEndAfter(b); const s=getSelection(); s.removeAllRanges(); s.addRange(r); return s.toString().length})()");
await clickSel('#tts-play'); await sleep(800);
s = await st(); chk('selected verse range is read (3 verses)', JSON.stringify(s.verses) === JSON.stringify(['John.3.16', 'John.3.17', 'John.3.18']), s);
await ev("getSelection().removeAllRanges(); BETTS.stop(); true");
// stop on navigation
await clickSel('#tts-play'); await sleep(1200);
await ev("(()=>{const tr=document.querySelector('#reader-body tr[data-o=\"John.3.17\"]'); tr.click(); return true})()"); await sleep(1200);
s = await st(); chk('stops when another verse is selected', !s.playing && !(await ev("!!document.querySelector('.tts-reading')")), s);
await clickSel('#tts-play'); await sleep(1200);
const wasPlaying = (await st()).playing;
await ev("S.ref='John 4'; load(); true"); await sleep(1500);
s = await st(); chk('stops when navigating to another chapter', wasPlaying && !s.playing, s);
await clickSel('#tts-play'); await sleep(1200);
await ev("(()=>{const b=document.querySelector('#alt-sw button[data-alt=\"lat\"]'); b.click(); return true})()"); await sleep(1200);
s = await st(); chk('stops when the alternate language is switched', !s.playing, s);
// selection menu entry
await pick('John+3', 'John.3.16', 'orig');
await ev("(()=>{const a=document.querySelector('#reader-body tr[data-o=\"John.3.16\"] td:last-child'); const r=document.createRange(); r.selectNodeContents(a); const s=getSelection(); s.removeAllRanges(); s.addRange(r); a.dispatchEvent(new MouseEvent('mouseup', {bubbles:true})); return true})()"); await sleep(600);
chk('selection menu offers Hear in alternate language', await ev("!!document.querySelector('#selmenu #tts-sel')"));
await ev("getSelection().removeAllRanges(); document.querySelector('#selmenu') && document.querySelector('#selmenu').remove(); true");
// no-voice fallback
await send('Page.addScriptToEvaluateOnNewDocument', { source: "Object.defineProperty(window,'speechSynthesis',{value:{getVoices:()=>[],cancel:()=>{},speak:()=>{},onvoiceschanged:null}});" });
await send('Page.navigate', { url: base + '/#ref=Gen+1&sel=Gen.1.1' }); await sleep(5000);
await ev("(()=>{const of=window.fetch; window.fetch=(u,o)=>String(u).includes('api/tts/status')?Promise.resolve(new Response(JSON.stringify({engines:{}}),{headers:{'Content-Type':'application/json'}})):of(u,o); return true})()");
await ev("(()=>{const tr=document.querySelector('#reader-body tr[data-o=\"Gen.1.1\"]'); tr && tr.click(); return true})()"); await sleep(2000);
await clickSel('#tts-play'); await sleep(2000);
s = await st(); console.log('fallback', JSON.stringify(s));
chk('no voice: clear message, not silence', /No voice for/.test(s.msg) && !s.playing, s);
await shot('be32-no-voice-message.png');
console.log('errors', JSON.stringify(errors));
console.log(fails ? 'RESULT: ' + fails + ' failed' : 'RESULT: all passed');
chrome.kill(); process.exit(0);
