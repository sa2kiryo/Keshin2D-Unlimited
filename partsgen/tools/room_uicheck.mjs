// 離れた相方と動かす部屋（ベータ。js/pair/room.js・tools/room.py・tools/room_web/）を、ヘッドレス Chrome の 2 つの窓（操作する人と、相方）で、始めから終わりまで動かして確かめる。
//
//   node partsgen/tools/room_uicheck.mjs <メインのモデル名> <サブのモデル名> <出力フォルダ> [--camera 映像のファイル（.y4m・.mjpeg。顔が写った物）]
//
// インターネットは使わない（この PC の中の番号で、相方の入口を開く。serve.py の --room-url http://127.0.0.1:番号）。本物の cloudflared を通した確かめは、含まない。
// 顔の動きは、ふだんは相方の画面に値を入れて代わりにする。--camera を付けると、その映像から顔を読む所も確かめる。人の顔が写った映像を使う（絵の顔は、カメラの読み取りが、ほとんど見つけられない。うさぎの絵で 100 コマに 7 コマほど、くろ・しろの絵は 0）。
// サーバーだけの確かめは room_check.py、動きをつなぐ計算は pair_check.mjs。画面は <出力フォルダ>/room_*.png に書く。
import { spawn, spawnSync } from 'node:child_process';
import http from 'node:http';
import { createServer } from 'node:net';
import { existsSync } from 'node:fs';
import { mkdir, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { closeChrome, CHROME, profDir, CHROME_FLAGS, RENDER_FLAGS, lowPriority } from './chromeclose.mjs';
lowPriority();
setTimeout(async () => { console.log('NG 時間切れ（4 分）'); await finish(1); }, 240000);

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const argv = process.argv.slice(2), ci = argv.indexOf('--camera'), CAM = ci >= 0 ? path.resolve(argv.splice(ci, 2)[1]) : '';
const [model = 'kuro', sub = 'usagi', outDir = path.join(tmpdir(), 'room_uicheck')] = argv;
if (!CHROME) { console.log('NG Chrome / Edge が見つかりません（環境変数 AVATAR_CHROME で、実行ファイルを指定できます）'); process.exit(1); }
await mkdir(outDir, { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const free = () => new Promise((r) => { const s = createServer(); s.listen(0, '127.0.0.1', () => { const p = s.address().port; s.close(() => r(p)); }); });
// 番号の入口が開いているか（fetch は、この小さなサーバーの返事の終わり方で落ちることがあるので、使わない）
const alive = (p) => new Promise((r) => { const q = http.get({ host: '127.0.0.1', port: p, path: '/', timeout: 2000 }, (a) => { a.resume(); r(true); }); q.on('error', () => r(false)); q.on('timeout', () => { q.destroy(); r(false); }); });
let bad = 0, n = 0;
const say = (ok, text) => { n++; if (!ok) bad++; console.log((ok ? 'ok ' : 'NG ') + text); };

// ---- 表示用のサーバー（本物の serve.py）
const PY = process.env.PYTHON || [path.join(ROOT, '.venv', 'Scripts', 'python.exe'), path.join(ROOT, '.venv', 'bin', 'python')].find(existsSync) || (process.platform === 'win32' ? 'python' : 'python3');
const port = await free(), gate = await free();
const srv = spawn(PY, ['-I', path.join(ROOT, 'tools', 'serve.py'), '--no-browser', '--model', model, '--port', String(port), '--room-url', `http://127.0.0.1:${gate}`, '--room-port', String(gate)], { stdio: 'ignore' });
const chrome = spawn(CHROME, ['--headless=new', ...CHROME_FLAGS, ...RENDER_FLAGS, '--hide-scrollbars', '--window-size=1300,1000', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream',
  ...(CAM ? ['--use-file-for-fake-video-capture=' + CAM] : []), '--remote-debugging-port=0', '--user-data-dir=' + profDir('room_uicheck'), 'about:blank'], { stdio: ['ignore', 'ignore', 'pipe'] });
let bws = '';
const finish = async (code) => {
  srv.kill(); if (process.platform === 'win32') spawnSync('taskkill', ['/PID', String(srv.pid), '/T', '/F'], { stdio: 'ignore' });   // .venv の python は、子の python を起動する
  await closeChrome(chrome, bws); process.exit(code);
};
const errors = [], reqs = [];

// ---- 窓 1 つぶんの操作
async function tab(url) {
  const base = bws.replace('ws://', 'http://').replace(/\/devtools\/.*/, '');
  const b = new WebSocket(bws); await new Promise((r) => { b.onopen = r; });
  const id = await new Promise((r) => { b.onmessage = (e) => { const m = JSON.parse(e.data); if (m.id === 1) r(m.result.targetId); }; b.send(JSON.stringify({ id: 1, method: 'Target.createTarget', params: { url: 'about:blank', newWindow: true, width: 1300, height: 1000 } })); });
  b.close();
  const ws = new WebSocket((await (await fetch(base + '/json')).json()).find((t) => t.id === id).webSocketDebuggerUrl); await new Promise((r) => { ws.onopen = r; });
  let seq = 0; const wait = new Map(), T = { reqs: [], socks: [] };
  ws.onmessage = (e) => {
    const m = JSON.parse(e.data); if (m.id && wait.has(m.id)) { wait.get(m.id)(m); wait.delete(m.id); }
    if (m.method === 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text);
    if (m.method === 'Network.requestWillBeSent') { reqs.push(m.params.request.url); T.reqs.push(m.params.request.url); }
    if (m.method === 'Network.webSocketCreated') { reqs.push(m.params.url); T.socks.push(m.params.url); }
  };
  T.cdp = (method, params = {}) => new Promise((res, rej) => { const k = ++seq, t = setTimeout(() => { wait.delete(k); rej(new Error('応答なし: ' + method)); }, 20000); wait.set(k, (m) => { clearTimeout(t); m.error ? rej(new Error(m.error.message)) : res(m.result); }); ws.send(JSON.stringify({ id: k, method, params })); });
  T.ev = async (x) => { const r = await T.cdp('Runtime.evaluate', { expression: x, returnByValue: true, awaitPromise: true }); if (r.exceptionDetails) throw new Error((r.exceptionDetails.exception?.description || r.exceptionDetails.text) + ' ← ' + x.slice(0, 140)); return r.result.value; };
  T.until = async (x, sec = 10) => { const t0 = Date.now(); while (Date.now() - t0 < sec * 1000) { if (await T.ev(x).catch(() => false)) return true; await sleep(100); } return false; };
  // 見えている部品だけを、マウスで押す
  T.press = async (sel) => {
    const p = await T.ev(`(() => { const e = ${sel.startsWith('(') ? sel : `document.querySelector(${JSON.stringify(sel)})`}; if (!e || !e.getClientRects().length) return null; e.scrollIntoView({ block: 'center' }); const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; })()`);
    if (!p) return false;
    for (const type of ['mousePressed', 'mouseReleased']) await T.cdp('Input.dispatchMouseEvent', { type, x: p[0], y: p[1], button: 'left', buttons: type === 'mousePressed' ? 1 : 0, clickCount: 1 });
    await sleep(200); return true;
  };
  T.go = (u) => T.cdp('Page.navigate', { url: u });
  T.shot = async (name) => writeFile(path.join(outDir, 'room_' + name + '.png'), Buffer.from((await T.cdp('Page.captureScreenshot', { format: 'png' })).data, 'base64'));
  T.text = (s) => T.ev(`document.querySelector(${JSON.stringify(s)})?.textContent ?? ''`);
  for (const d of ['Runtime', 'Page', 'Network']) await T.cdp(d + '.enable');
  await T.go(url); return T;
}

try {
  bws = await new Promise((res, rej) => { let b = ''; const t = setTimeout(() => rej(new Error('Chrome が起動しません')), 20000); chrome.stderr.on('data', (d) => { b += d; const m = b.match(/DevTools listening on (ws:\/\/\S+)/); if (m) { clearTimeout(t); res(m[1]); } }); });
  for (let i = 0; i < 100 && !await alive(port); i++) await sleep(100);
  const home = `http://127.0.0.1:${port}/index.html?model=${model}&hair=1&seed=2`, used = (T) => T.reqs.some((u) => /js\/pair\/room\.js/.test(u));
  const H = await tab(home);
  say(await H.until('window.__ready === true', 40) && !H.reqs.some((u) => /js\/pair\//.test(u)) && !H.socks.length, '1 体のときは、部屋の部品を読まず、サーバーにもつながない');
  await H.cdp('Page.addScriptToEvaluateOnNewDocument', { source: 'const WS0 = WebSocket; window.WebSocket = class extends WS0 { constructor(...a) { super(...a); window.__sock = this; } };' });   // 下で、サーバーの知らせの代わりを入れるため
  await H.go(home + '&pair=' + sub);
  say(await H.until('window.__ready === true && document.querySelector("iframe.pairsub")?.style.visibility === "" && !document.querySelector("#pairopts").hidden', 40), '2 体で始まる');
  await H.ev(`(() => { const s = document.querySelector('.sec[data-sec="pair"]'); if (!s.classList.contains('open')) s.querySelector('.sechead').click(); })()`); await sleep(300);
  say(await H.ev('!!document.querySelector("#pairroom") && !document.querySelector("#pairroom").open') && !used(H) && !H.socks.length, '「離れた相方と動かす（ベータ）」は、閉じている。開くまで、部屋の部品を読まず、サーバーにもつながない');
  await H.press('#pairroom summary');
  say(await H.until('document.querySelector("#rmopen")?.getClientRects().length > 0') && H.socks.length === 1 && H.socks[0] === `ws://127.0.0.1:${port}/ws`, '欄を開くと「部屋を開く」が出る（つなぐ先は、この PC の表示用サーバーだけ）');
  const seen = (T) => T.ev('[...document.querySelectorAll("#pairroom button")].filter((b) => b.getClientRects().length).map((b) => b.textContent).join("・")');
  say(await seen(H) === '部屋を開く', '閉じている間は、ほかのボタンが見えない');
  await H.shot('1_closed');
  // 押した結果が、パネルの中に見えているか（前は、案内がパネルの下に隠れて、押しても反応しないように見えた）
  const inPanel = (s) => H.ev(`(() => { const e = document.querySelector(${JSON.stringify(s)}), r = e.getBoundingClientRect(); let q = e.parentElement; while (q && !/auto|scroll/.test(getComputedStyle(q).overflowY)) q = q.parentElement; const k = (q || document.documentElement).getBoundingClientRect(); return r.height > 0 && r.top >= k.top - 1 && r.bottom <= k.bottom + 1; })()`);
  const say1 = (m) => H.ev(`window.__sock.dispatchEvent(new MessageEvent('message', { data: ${JSON.stringify(JSON.stringify({ t: 'room', state: 'closed', url: '', pw: '', guest: 'none', err: '', ...m }))} }))`);
  await H.ev(`(() => { const s = window.__sock, f = s.send; s.send = () => {}; document.querySelector('#rmopen').click(); s.send = f; document.querySelector('#rmopen').scrollIntoView({ block: 'end' }); })()`);   // 押したことにするだけ（サーバーへは送らない）
  await say1({ err: 'nofile' });
  say(await inPanel('#rmnofile') && await inPanel('#rmopen') && /tools/.test(await H.text('#rmnofile')), 'cloudflared が無いとき、案内とボタンが、パネルの中に見える');
  await H.shot('1_nofile');
  await H.ev(`document.querySelector('#rmopen').scrollIntoView({ block: 'end' })`); await say1({ err: 'ためしの知らせ' });
  say(await inPanel('#rmerr') && !(await H.ev('document.querySelector("#rmnofile").getClientRects().length')), 'うまくいかなかった理由が、パネルの中に見える');
  await say1({});
  const none = !await alive(gate);
  await H.press('#rmopen');
  say(none && await H.until('/相方を待っています/.test(document.querySelector("#rmstate").textContent)'), '「部屋を開く」を押すと、相方を待つ（押すまでは、入口が無い）');
  say(await seen(H) === '招待をコピー・部屋を閉じる', '待っている間は「招待をコピー」と「部屋を閉じる」だけが見える');
  say(await inPanel('#rmstate') && await inPanel('#rmcopy') && await inPanel('#pairroom [data-do=close]'), '開いたあとの状態とボタンが、パネルの中に見える');
  // 招待の文: コピーが断られたときだけ画面に出る。ここでは、コピーの中身を横取りして見る
  await H.ev('navigator.clipboard.writeText = async (t) => { window.__copied = t; }');
  await H.press('#rmcopy');
  const inv = await H.ev('window.__copied'), url = (inv.match(/URL: (\S+)/) || [])[1], pw = (inv.match(/パスワード: (\S+)/) || [])[1];
  say(url === `http://127.0.0.1:${gate}/` && /^[a-z0-9]{10}$/.test(pw || ''), '「招待をコピー」に、URL とパスワードが入る');
  say(!(await H.ev('document.body.innerText')).includes(pw) && !(await H.ev('document.body.innerText')).includes(String(gate)), 'URL とパスワードは、画面に出ない（配信に写らないように）');

  const G = await tab(url);
  await G.until('!document.querySelector("#go").disabled'); await G.shot('2_join');
  await G.ev(`document.querySelector('#pw').value = 'zzzzzzzzzz'`); await G.press('#go');
  say(await G.until('/パスワードがちがいます/.test(document.querySelector("#msg").textContent)'), '相方: パスワードがちがうと、入れない');
  await G.ev(`document.querySelector('#pw').value = ${JSON.stringify(pw)}`); await G.press('#go');
  say(await H.until('document.querySelector("#rmask").getClientRects().length > 0 && /入室を待って/.test(document.title)') && await G.until('/待っています/.test(document.querySelector("#msg").textContent)'), '操作する人に「許可する」「ことわる」が出て、相方は待つ');
  await H.shot('3_ask');
  await H.press('#rmask [data-do=allow]');
  say(await G.until('document.querySelector("#link")?.className === "live" && document.querySelectorAll("#exprs button").length > 3', 15), '「許可する」で、相方がつながり、サブの表情のボタンが並ぶ');
  say(await H.until('!document.querySelector("#rmask").getClientRects().length') && /退出してもらう/.test(await seen(H)), '入ったあとは「許可する」「ことわる」が消え、「退出してもらう」が出る');
  say(/右側/.test(await G.text('#side')), '相方の画面に、相手のいる側が出る（メインが右のとき、右）');
  await H.press('(document.querySelector("#pairside button[data-v=left]"))');
  say(await G.until('/左側/.test(document.querySelector("#side").textContent)'), '左右を入れ替えると、相方の画面にも伝わる');
  await H.press('(document.querySelector("#pairside button[data-v=right]"))');

  await G.press('#start');
  say(await G.until('document.body.classList.contains("cam-live")', 40), '相方: カメラが始まる');
  const S = (x) => `(() => { const w = document.querySelector('iframe.pairsub').contentWindow; return ${x}; })()`;
  if (CAM) {
    say(await G.until('document.querySelector("#status").textContent === "動きを送っています"', 20) && await H.until(S('w.__pair.remoteState().live'), 10), '相方: 映像から顔を読んで、動きが届く');
    // 自動の動きと取りちがえないように、相方の動きが届き続けている間だけを測る（途中でとだえたら、数えない）
    const v = await H.ev(`(async () => { const w = document.querySelector('iframe.pairsub').contentWindow, y = []; let best = 0; await new Promise((r) => setTimeout(r, 1000));
      for (let i = 0; i < 160; i++) { if (w.__pair.remoteState().live) y.push(w.__state().yaw); else y.length = 0; if (y.length > 30) best = Math.max(best, Math.max(...y) - Math.min(...y)); await new Promise((r) => setTimeout(r, 50)); } return best; })()`);
    say(v > 1, `映像の顔の動きで、サブの顔が動く（届いている間に、左右に ${v.toFixed(1)} 度）`);
    await G.shot('4_guest_face'); await H.shot('5_host_face');
  } else say(await G.until('/顔が写っていません/.test(document.querySelector("#status").textContent)', 10), '相方: 顔が写っていないと、そう出る（テスト用の映像には、顔が無い）');

  // 顔の代わりに、値を入れる
  const feed = (o) => G.ev(`clearInterval(window.__feed); window.__feed = setInterval(() => Object.assign(__guest.target, ${JSON.stringify(o)}), 30)`);
  await feed({ yaw: -25, pitch: 10, roll: 0, bodyX: 0, eyeR: 1, eyeL: 1, eyeSmile: 0, gazeX: 0, gazeY: 0, browY: 0, browAngle: 0, mouthOpen: 0.9, mouthForm: 0, mouthWidth: 1 });
  if (!CAM) {
    say(await H.until(S('w.__pair.remoteState().live && w.__state().yaw < -24 && w.__state().mouthOpen > 0.8')), '相方の動きが、サブに届く（顔が左を向き、口が開く）');
    say(await H.until('/相方が動かしています/.test(document.querySelector("#rmstate").textContent)', 5), '操作パネルに「相方が動かしています」と出る');
    await H.shot('6_driven');
    await feed({ yaw: 25, mouthOpen: 0, eyeR: 0, eyeL: 0 });
    say(await H.until(S('w.__state().yaw > 24 && w.__state().eyeR < 0.05 && w.__state().mouthOpen < 0.05')), '反対を向き、目を閉じるのも届く');
  }
  await G.press('([...document.querySelectorAll("#exprs button")].find((b) => b.textContent === "怒り"))');
  say(await H.until(S('w.__state().expr === "怒り"')), '相方が選んだ表情になる');
  await H.ev(`(() => { const i = document.querySelector('#rmdelay input'); i.value = 200; i.dispatchEvent(new Event('input')); })()`);
  say(await H.until(S('w.__pair.remoteState().wait >= 230')), '「相方の動きを遅らせる」が効く');
  await H.ev(`(() => { const i = document.querySelector('#rmdelay input'); i.value = 0; i.dispatchEvent(new Event('input')); })()`);

  // サブを替える・ページを開き直しても、部屋は続く
  await H.ev(`(() => { const s = document.querySelector('#pairsel'); s.value = ${JSON.stringify(model)}; s.dispatchEvent(new Event('change')); })()`);
  say(await H.until(S('w.__pair && w.__pair.remoteState().live && w.__state().expr === "怒り"'), 40), 'サブのキャラを替えても、相方の動きと表情が続く');
  await H.go(home + '&pair=' + sub);
  say(await H.until('window.__ready === true && document.querySelector("iframe.pairsub")?.style.visibility === ""', 40) && await H.until(S('w.__pair.remoteState().live'), 10) && /相方/.test(await H.text('#rmstate')), 'ページを開き直しても、部屋につなぎ直す');
  if (CAM) await G.cdp('Page.setWebLifecycleState', { state: 'active' });
  // 動きが止まったら、自動へ戻る
  if (!CAM) {
    await G.ev('clearInterval(window.__feed)');
    say(await H.until(S('!w.__pair.remoteState().live && w.__state().expr === "通常"'), 6) && await H.until('/まだ動きが届いていません/.test(document.querySelector("#rmstate").textContent)', 4), '相方の動きが止まると、サブは自動の動きに戻る');
  }
  // 退出（カメラは、ここまでに開いた 1 回で見る。偽のカメラは、開き直すと見えなくなることがあるため。AGENTS.md の「落とし穴」）
  await H.press('#rmkick');
  say(await G.until('/退出になりました/.test(document.querySelector("#link").textContent) && document.querySelector("#cam").srcObject.getTracks().every((t) => t.readyState === "ended")'), '「退出してもらう」で、相方の画面が終わり、カメラも止まる');
  await G.shot('7_out');
  await G.go(url);
  say(await G.until('!!document.querySelector("#go") && !document.querySelector("#go").disabled'), '退出したあとは、パスワードと許可が、もう一度要る');
  await G.ev(`document.querySelector('#pw').value = ${JSON.stringify(pw)}`); await G.press('#go');
  await H.until('document.querySelector("#rmask").getClientRects().length > 0'); await H.press('#rmask [data-do=allow]');
  await G.until('document.querySelector("#link")?.className === "live"', 15);
  // 相方がいなくなる → 戻る
  await G.go('about:blank');
  say(await H.until('/離れました/.test(document.querySelector("#rmstate").textContent)', 15), '相方がページを閉じると、そう出る');
  await G.go(url);
  say(await G.until('document.querySelector("#link")?.className === "live"', 15), '相方は、すぐなら、許可なしで戻れる');
  // サブを「なし」にすると、部屋も閉じる。もう一度開くと、URL の中のパスワードが変わる
  const pick = (v) => H.ev(`(() => { const s = document.querySelector('#pairsel'); s.value = ${JSON.stringify(v)}; s.dispatchEvent(new Event('change')); })()`);
  await pick('');
  let shut = false; for (let i = 0; i < 40 && !shut; i++) { shut = !await alive(gate); await sleep(100); }
  say(shut, 'サブを「なし」にすると、部屋も閉じる（欄が隠れて、開けたままにならない）');
  await pick(sub);
  await H.until('document.querySelector("iframe.pairsub")?.style.visibility === "" && document.querySelector("#rmopen")?.getClientRects().length > 0', 40);
  await H.press('#rmopen'); await H.until('/相方を待っています/.test(document.querySelector("#rmstate").textContent)');
  await H.ev('navigator.clipboard.writeText = async (t) => { window.__copied = t; }'); await H.press('#rmcopy');
  const pw2 = ((await H.ev('window.__copied')).match(/パスワード: (\S+)/) || [])[1];
  say(/^[a-z0-9]{10}$/.test(pw2 || '') && pw2 !== pw, '開き直すたびに、パスワードが変わる');
  await H.press('#pairroom [data-do=close]');
  say(await H.until('document.querySelector("#rmopen").getClientRects().length > 0 && !sessionStorage.getItem("keshin2d.room")') && await (async () => { for (let i = 0; i < 30; i++) { if (!await alive(gate)) return true; await sleep(100); } return false; })(), '「部屋を閉じる」で、入口が無くなる');
  say(await G.until('/閉じられました/.test(document.querySelector("#link").textContent)'), '相方の画面に、部屋が閉じたと出る');
  const ask = G.reqs.filter((u) => /models\/|\.png|char\.json|avatar\.js/.test(u));
  say(!ask.length, '相方の画面は、キャラの絵とモデルを読もうとしない');
  const ext = [...new Set(reqs.filter((u) => /^(https?|wss?):/.test(u) && !/^(https?|wss?):\/\/127\.0\.0\.1:/.test(u)))];
  say(!ext.length, '外への通信が無い' + (ext.length ? ': ' + ext.slice(0, 3).join(' ') : ''));
  say(!errors.length, 'エラーが無い' + (errors.length ? ': ' + errors.slice(0, 3).join(' / ') : ''));
} catch (e) { say(false, '途中で止まりました: ' + e.message + (errors.length ? ' / ' + errors.slice(0, 2).join(' / ') : '')); }
console.log(bad ? `NG ${bad} 件（${n} 項目）` : `全部 ok（${n} 項目）。画面: ${outDir}`);
await finish(bad ? 1 : 0);
