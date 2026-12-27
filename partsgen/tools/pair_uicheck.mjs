// ペア配信（2 体表示。js/pair/）の画面の操作を、ヘッドレス Chrome を実際に動かして確かめる（実時間で動かす）。
//
//   node partsgen/tools/pair_uicheck.mjs <メインのモデル名> <サブのモデル名> <出力フォルダ>
//
// 1 体のときの操作は uicheck.mjs、配置の計算は pair_check.mjs（ブラウザなし）が確かめる。
// やること: 1 体のときは、ペアの js を読まない → サブを選ぶ → 距離・身長・サイズ・左右・手前 → ドラッグ・ホイール・もとに戻す →
//           サブが自分で動く・メインが話すと頷く → サブが操作を受けない・軽い → 画面より下を省いても、見える物が消えない（激しく動かして、毎コマ、省いた点を計算し直す）→
//           選び直す・10 回替える・外す → 開き直す・モデルを替える・URL の指定 → 配信用の URL（開き直して同じになる・背景が透ける）→ 読み込めないサブ → 偽のカメラと一緒に使う →
//           サブが保存へ書き込まない・外への通信が無い。
// 途中の画面を <出力フォルダ>/pair_*.png に書く。結果は標準出力に 1 行ずつ出す（ok / NG）。
import { spawn } from 'node:child_process';
import { createServer } from 'node:http';
import { readFile, mkdir, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { closeChrome, CHROME, profDir, CHROME_FLAGS, RENDER_FLAGS, lowPriority } from './chromeclose.mjs';
lowPriority();   // PC を重くしない: 優先度を下げてから Chrome を起動する（chromeclose.mjs に経緯）

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const [model = 'kuro', sub = 'usagi', outDir = path.join(tmpdir(), 'pair_uicheck')] = process.argv.slice(2);
if (!CHROME) { console.log('NG Chrome / Edge が見つかりません（環境変数 AVATAR_CHROME で、実行ファイルを指定できます）'); process.exit(1); }
await mkdir(outDir, { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// ---- Keshin2D を配る
const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.png': 'image/png', '.wasm': 'application/wasm' };
const server = createServer(async (req, res) => {
  try {
    const p = path.join(ROOT, decodeURIComponent(new URL(req.url, 'http://x').pathname));
    if (!p.startsWith(ROOT)) throw new Error('outside');
    const buf = await readFile(p);
    res.writeHead(200, { 'Content-Type': TYPES[path.extname(p)] || 'application/octet-stream', 'Cache-Control': 'no-store' }); res.end(buf);
  } catch (e) { res.writeHead(404); res.end(); }
});
await new Promise((r) => server.listen(0, '127.0.0.1', r));
const port = server.address().port;

// ---- Chrome を起動して、操作用の接続（CDP）をつなぐ
const prof = profDir('pair_uicheck');   // 使い回すプロファイル（chromeclose.mjs に経緯）
// Web カメラの確認は、Chrome のテスト用の偽のカメラで行う（許可の画面を出さない。実際のカメラの映像は使わない）
let chrome = null, ws = null, bad = 0, browserWs = '';
const finish = async (code) => {
  try { if (ws) ws.close(); } catch (e) { /* 閉じられなくてもよい */ }
  server.close();
  // Chrome に自分で終了させ、残っていれば子プロセスごと落とす（プロファイルは使い回すので、消さない。chromeclose.mjs に経緯）
  if (chrome) await closeChrome(chrome, browserWs);
  process.exit(code);
};
// Chrome を起動して、表のタブへつなぐ。2 回目は、前の Chrome を閉じてから起動し直す（Web カメラの 2 つ目の確かめで使う。下に経緯）
const launch = async () => {
  if (chrome) { try { ws.close(); } catch (e) { /* 閉じられなくてもよい */ } await closeChrome(chrome, browserWs); }
  chrome = spawn(CHROME, ['--headless=new', ...CHROME_FLAGS, ...RENDER_FLAGS, '--hide-scrollbars', '--window-size=1300,1000',
    '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream',
    '--remote-debugging-port=0', '--user-data-dir=' + prof, 'about:blank'], { stdio: ['ignore', 'ignore', 'pipe'] });
  const c = chrome;
  browserWs = await new Promise((resolve, reject) => {
    let buf = ''; const t = setTimeout(() => reject(new Error('Chrome が起動しません')), 20000);
    c.stderr.on('data', (d) => { buf += d; const m = buf.match(/DevTools listening on (ws:\/\/\S+)/); if (m) { clearTimeout(t); resolve(m[1]); } });
  });
  const base = browserWs.replace('ws://', 'http://').replace(/\/devtools\/.*/, '');
  const tabs = await (await fetch(base + '/json')).json();
  ws = new WebSocket(tabs.find((t) => t.type === 'page').webSocketDebuggerUrl);
  await new Promise((r) => { ws.onopen = r; });
  ws.onmessage = onMessage;
};
let seq = 0; const wait = new Map(); const errors = [], logs = [], reqs = [];
const onMessage = (ev) => {
  const m = JSON.parse(ev.data);
  if (m.id && wait.has(m.id)) { wait.get(m.id)(m); wait.delete(m.id); }
  if (m.method === 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text);
  // console.error・console.warn と、読み込みに失敗したファイル（404 など）も集める
  if (m.method === 'Runtime.consoleAPICalled' && (m.params.type === 'error' || m.params.type === 'warning')) logs.push(m.params.type + ': ' + m.params.args.map((a) => a.value ?? a.description ?? '').join(' '));
  if (m.method === 'Network.responseReceived' && m.params.response.status >= 400) logs.push('HTTP ' + m.params.response.status + ': ' + m.params.response.url);
  if (m.method === 'Network.loadingFailed' && !m.params.canceled) logs.push('読み込みの失敗: ' + m.params.errorText);
  if (m.method === 'Network.requestWillBeSent') reqs.push(m.params.request.url);
};
await launch().catch(async (e) => { console.log('NG ' + e.message); await finish(1); });
const cdp =(method, params = {}) => new Promise((resolve, reject) => {
  const id = ++seq; const t = setTimeout(() => { wait.delete(id); reject(new Error('応答なし: ' + method)); }, 15000);
  wait.set(id, (m) => { clearTimeout(t); m.error ? reject(new Error(m.error.message)) : resolve(m.result); });
  ws.send(JSON.stringify({ id, method, params }));
});
// 式が失敗したら、値なしで進まずに、止める（確かめたつもりになるのを防ぐ）
const ev = async (expr) => { const r = await cdp('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true }); if (r.exceptionDetails) throw new Error((r.exceptionDetails.exception?.description || r.exceptionDetails.text) + ' ← ' + expr.slice(0, 120)); return r.result.value; };
const shot = async (name) => { const r = await cdp('Page.captureScreenshot', { format: 'png' }); await writeFile(path.join(outDir, 'pair_' + name + '.png'), Buffer.from(r.data, 'base64')); };
const say = (ok, text) => { if (!ok) bad++; console.log((ok ? 'ok ' : 'NG ') + text); };
const mouse = (type, x, y, o = {}) => cdp('Input.dispatchMouseEvent', Object.assign({ type, x, y, button: 'left', buttons: type === 'mouseReleased' ? 0 : 1, clickCount: 1 }, o));
const click = async (x, y) => { await mouse('mousePressed', x, y); await mouse('mouseReleased', x, y); };
// 画面に見えている部品のまん中（見えていなければ null。隠れた部品を「押したつもり」にしない）
const center = (sel) => ev(`(() => { const e = ${sel}; if (!e || !e.getClientRects().length) return null; e.scrollIntoView({ block: 'center' }); const r = e.getBoundingClientRect(); return r.width && r.height ? [r.x + r.width / 2, r.y + r.height / 2] : null; })()`);
const q1 = (sel) => `document.querySelector(${JSON.stringify(sel)})`;
const byText = (sel, t) => `[...document.querySelectorAll(${JSON.stringify(sel)})].find((b) => b.textContent === ${JSON.stringify(t)})`;
const press = async (sel, pause = 250) => { const p = await center(sel); if (p) { await click(p[0], p[1]); await sleep(pause); } return !!p; };
const isOpen = (id) => ev(`${q1(`.sec[data-sec="${id}"]`)}?.classList.contains('open') === true`);
const openSec = async (id) => { if (!await isOpen(id)) await press(q1(`.sec[data-sec="${id}"] > .sechead`)); return isOpen(id); };
const key = async (k) => { const o = { key: k, text: k, code: /\d/.test(k) ? 'Digit' + k : 'Key' + k.toUpperCase(), windowsVirtualKeyCode: k.toUpperCase().charCodeAt(0) }; await cdp('Input.dispatchKeyEvent', Object.assign({ type: 'keyDown' }, o)); await cdp('Input.dispatchKeyEvent', Object.assign({ type: 'keyUp' }, o)); await sleep(150); };
const frames = (ms) => ev(`new Promise((r) => { let n = 0; const f = () => { n++; requestAnimationFrame(f); }; requestAnimationFrame(f); setTimeout(() => r(n), ${ms}); })`);
// つまみを、マウスで右の端（to = 1）か左の端（to = 0）までドラッグする。動かしたあとの「値（表示）」を返す
const dragSlider = async (labelExpr, to) => {
  const t = await ev(`(() => { const g = ${labelExpr}; if (!g || !g.getClientRects().length) return null; const i = g.querySelector('input'); i.scrollIntoView({ block: 'center' }); const r = i.getBoundingClientRect(); const k = (i.value - i.min) / (i.max - i.min);
    return [r.x + 6 + k * (r.width - 12), r.y + r.height / 2, ${to} ? r.x + r.width + 20 : r.x - 20]; })()`);
  if (!t) return null;
  await mouse('mousePressed', t[0], t[1]);
  for (let k = 1; k <= 8; k++) { await mouse('mouseMoved', t[0] + (t[2] - t[0]) * k / 8, t[1]); await sleep(40); }
  await mouse('mouseReleased', t[2], t[1]);
  return ev(`(() => { const g = ${labelExpr}; return g.querySelector('input').value + '（' + g.lastElementChild.textContent + '）'; })()`);
};
const labelOf = (rootSel, re) => `[...document.querySelectorAll(${JSON.stringify(rootSel + ' label.sl')})].find((l) => l.getClientRects().length && ${re}.test(l.textContent))`;
const pageUrl = (more) => `http://127.0.0.1:${port}/index.html?model=${model}&hair=1${more ? '&' + more : ''}`;
const waitReady = async () => { let ready = false; for (let i = 0; i < 80 && !ready; i++) { await sleep(500); ready = await ev('window.__ready === true').catch(() => false); } return ready; };

// ---- ペアの部品
const SUBW = `document.querySelector('iframe.pairsub').contentWindow`;
const choose = (name) => ev(`(() => { const s = document.querySelector('#pairsel'); if (![...s.options].some((o) => o.value === ${JSON.stringify(name)})) return false; s.value = ${JSON.stringify(name)}; s.dispatchEvent(new Event('change')); return true; })()`);
const PAIR_ON = `document.body.classList.contains('pair') && document.querySelectorAll('iframe.pairsub').length === 1 && document.querySelector('iframe.pairsub').style.visibility === '' && ${SUBW}.__ready === true`;
const waitPair = async (name) => { for (let i = 0; i < 120; i++) { if (await ev(`${PAIR_ON} && new URL(${SUBW}.location.href).searchParams.get('model') === ${JSON.stringify(name)}`).catch(() => false)) return true; await sleep(250); } return false; };
const views = () => ev(`({ m: __view(), s: ${SUBW}.__view() })`);
const near = (a, b, e = 0.5) => Math.abs(a - b) <= e;
// 画面の上での、顔の中心の間（モデルの座標の長さ。サイズが違っても、枠の half で直す）
const gap = (v, side) => { const G = 1; const sx = (V) => (1500 - V.cx) / V.half; return (sx(v.m) - sx(v.s)) * (side || G); };
const setSlider = (i, val) => ev(`(() => { const e = document.querySelectorAll('#pairopts label.sl input')[${i}]; e.value = ${val}; e.dispatchEvent(new Event('input', { bubbles: true })); return +e.value; })()`);
const errClean = () => { errors.length = 0; logs.length = 0; };
const clean = (what) => say(errors.length === 0 && logs.length === 0, what + 'で、エラーと警告が出ていない' + ([...errors, ...logs].length ? ': ' + [...errors, ...logs].slice(0, 3).join(' / ') : ''));
// 省いた点の中に、画面へ入っている物が無いか。体と顔を激しく動かしながら、毎コマ調べる
const cropRun = (sec) => ev(`new Promise((res) => {
  const W = [window, ${SUBW}], bad = {}, cut = [0, 0]; let n = 0; const t0 = performance.now();
  const f = () => { const t = (performance.now() - t0) / 1000, x = Math.sign(Math.sin(t * 7)) * (0.6 + 0.4 * Math.sin(t * 1.7)), y = Math.sign(Math.sin(t * 4.3));
    dispatchEvent(new PointerEvent('pointermove', { clientX: (x + 1) / 2 * innerWidth, clientY: (y + 1) / 2 * innerHeight }));
    W.forEach((w, i) => { w.__setBodyTrack({ yaw: x, roll: 0.25 * Math.sign(Math.sin(t * 5)), shiftX: x, shiftY: -Math.abs(y), shL: Math.max(0, y), shR: Math.max(0, -y) });
      const r = w.__crop(); cut[i] += r.cut; for (const k in r.bad) bad[i + ':' + k] = Math.max(bad[i + ':' + k] || 0, r.bad[k]); });
    n++; if (t < ${sec}) requestAnimationFrame(f); else { W.forEach((w) => w.__setBodyTrack(null)); res({ bad, cut: cut.map((c) => Math.round(100 * c / n)), n }); } };
  requestAnimationFrame(f); })`);

try {
  await cdp('Runtime.enable'); await cdp('Page.enable'); await cdp('Network.enable');
  // サブの窓が、ブラウザの保存へ書き込んだら、いちばん外の窓に印を残す
  // 開いた直後から毎コマ、映っている物を書き留める（配信用の URL で、パネル・背景・1 体だけの絵が、一瞬でも映らないかを見る）
  await cdp('Page.addScriptToEvaluateOnNewDocument', { source: `if (window === top) { const S = window.__seen = { ui: 0, bg: 0, solo: 0, n: 0 }; const f = () => { const b = document.body, u = document.querySelector('#ui'), v = document.querySelector('#view');
    if (b) { S.n++; if (u && u.getClientRects().length) S.ui++; if (!/transparent|rgba\\(0, 0, 0, 0\\)/.test(getComputedStyle(b).backgroundColor) || getComputedStyle(b).backgroundImage !== 'none') S.bg++; if (v && getComputedStyle(v).visibility === 'visible' && window.__ready && !b.classList.contains('pair')) S.solo++; } requestAnimationFrame(f); }; requestAnimationFrame(f); }` });
  await cdp('Page.addScriptToEvaluateOnNewDocument', { source: `(() => { const f = Storage.prototype.setItem; Storage.prototype.setItem = function (k, v) { if (window !== top) (top.__subWrites = top.__subWrites || []).push(k); return f.call(this, k, v); }; })();` });

  // ================= 1 体のとき: ペアの js を読み込まない
  await cdp('Page.navigate', { url: pageUrl('') });
  if (!await waitReady()) throw new Error('読み込みが終わりません: ' + errors.join(' / '));
  await sleep(800);
  const pairJs = () => reqs.filter((u) => /\/js\/pair\/|\/js\/input\/partner\.js/.test(u)).length;
  say(pairJs() === 0 && await ev(`!document.body.classList.contains('pair') && !document.querySelector('iframe') && !window.__pair`), '1 体のときは、ペアの js を読み込まず、サブの窓も無い');
  const view0 = await ev('__view()');
  const other = sub, third = ['usagi', 'kuro', 'shiro', 'akuma', 'usagi_agy'].find((m) => m !== other && m !== model);

  // ================= サブを選ぶ
  say(await openSec('pair'), '「ペア」を押すと開く');
  const opts = await ev(`[...document.querySelectorAll('#pairsel option')].map((o) => o.value)`);
  say(opts[0] === '' && opts.includes(other) && opts.includes(model), `サブのキャラを選ぶ欄に、「なし」とモデルの一覧が出る（${opts.slice(1).join('・')}）`);
  await choose(other);
  say(await waitPair(other), `サブを選ぶと、2 体になる（${model} + ${other}）`);
  await sleep(600); await shot('1_pair');
  say(await ev(`${SUBW}.__state().mode === 'partner' && __state().mode === 'mouse'`), 'メインはマウス、サブは自動で動く');
  let v = await views();
  say(near(gap(v) * 1240, 1400) && near(v.m.half, 1240) && near(v.s.half, 1240), `初期の配置: メインが右、顔の中心の間が 1400（${Math.round(gap(v) * 1240)}）`);
  say(await ev(`['ui', 'view'].every((id) => +getComputedStyle(document.getElementById(id)).zIndex === { ui: 10, view: 2 }[id]) && +document.querySelector('iframe.pairsub').style.zIndex === 1`), '重なりの順: サブ → メイン → パネル');

  // ================= サブの動きと、2 体の体のゆれ
  const BR = `${SUBW}.__pair.brain`, until = async (expr, sec) => { for (let i = 0; i < sec * 5; i++) { if (await ev(expr)) return true; await sleep(200); } return false; };
  // sec 秒の間の、顔の左右の動いた幅 [メイン, サブ]
  const yawSpan = (sec) => ev(`new Promise((res) => { const W = [window, ${SUBW}], lo = [99, 99], hi = [-99, -99], t0 = performance.now(); const f = () => { W.forEach((w, i) => { const y = w.__state().yaw; lo[i] = Math.min(lo[i], y); hi[i] = Math.max(hi[i], y); }); if (performance.now() - t0 < ${sec * 1000}) requestAnimationFrame(f); else res([hi[0] - lo[0], hi[1] - lo[1]]); }; requestAnimationFrame(f); })`);
  // 「ぼーっと」のときなど、12 秒ほとんど動かないこともあるので、動くまで、4 回まで測る
  const span = await yawSpan(12); let wide = span[1], tries = 1;
  for (; wide <= 5 && tries < 4; tries++) wide = Math.max(wide, (await yawSpan(12))[1]);
  say(wide > 5, `何もしなくても、サブが顔の向きを変える（${12 * tries} 秒のうちに ${wide.toFixed(0)} の幅）`);
  say(await ev(`+[...document.querySelectorAll('#pairopts label.sl')].find((l) => /体のゆれ/.test(l.textContent)).querySelector('input').value === 0`) && span[0] < 1.5, `2 体の体のゆれは、初めは 0%（マウスを動かさないとき、メインの顔の左右の幅 ${span[0].toFixed(1)}）`);
  await ev(`${BR}.setMood('daze')`);
  await press(byText('button', '口パクデモ'));
  say(await until(`${BR}.state.talking`, 6), 'メインが口を動かすと、サブが「話している」と分かる');
  await ev(`(() => { const b = ${BR}; b.setMood('normal'); b.state.moodEnd = 1e9; })()`);
  say(await until(`${BR}.out.nod.n > 0`, 60) && await until(`${BR}.out.look.kind === 'main' && ${SUBW}.__state().yaw > 5`, 40), 'メインが話している間に、サブが頷き、メイン（右）の方を向く');
  await press(byText('button', '口パクデモ'));
  say(await until(`!${BR}.state.talking`, 6), '話し終わったことも分かる');

  // ================= 調整（つまみの順: 距離・メインの身長・メインのサイズ・サブの身長・サブのサイズ・体のゆれ・反応・見つめる）
  await ev(`${SUBW}.__mark = 1`);   // 読み込み直されたら消える印
  await setSlider(0, 1.5); v = await views();
  say(near(gap(v) * 1240, 2100), `距離 150% で、間が 2100 になる（${Math.round(gap(v) * 1240)}）`);
  const drag0 = await dragSlider(labelOf('#pairopts', '/距離/'), 0); v = await views();
  say(near(gap(v) * 1240, 700), `つまみをマウスで左の端まで動かすと、間が 700 になる（値 ${drag0}・${Math.round(gap(v) * 1240)}）`);
  await setSlider(0, 1);
  const a = await views(); await setSlider(1, 10); const b = await views(); await setSlider(4, 0.8); const c = await views();
  say(near(b.m.cy - a.m.cy, 420) && b.m.half === a.m.half && near(b.s.cy, a.s.cy), 'メインの身長 +10 cm で、メインだけが上がり、大きさは変わらない');
  say(near(c.s.half * 0.8, a.s.half) && near(c.m.half, b.m.half), 'サブのサイズ 80% で、サブだけが小さくなる');
  await shot('2_adjusted');
  await press(byText('#pairside button', '左')); v = await views();
  say(gap(v) < 0, 'メインの位置を「左」にすると、左右が入れ替わる');
  await press(byText('#pairfront button', 'サブ'));
  say(await ev(`+document.querySelector('iframe.pairsub').style.zIndex === 3 && ${SUBW}.__mark === 1`), '「手前に出す: サブ」で、サブが前になる（読み込み直されない）');
  await shot('3_sub_front');
  say(await ev(`(() => { const r = document.querySelector('#ui').getBoundingClientRect(); return document.elementFromPoint(innerWidth - 60, innerHeight / 2).id === 'view' && document.querySelector('#ui').contains(document.elementFromPoint(r.x + 40, r.y + 20)); })()`), 'サブが手前でも、画面のドラッグはメインの canvas が受け、パネルも押せる');

  // ================= ドラッグ・ホイール・もとに戻す
  const d0 = await views(), rel = (w) => [gap(w) * w.m.half, (w.s.cy - w.m.cy)];
  await mouse('mousePressed', 900, 500); for (let k = 1; k <= 6; k++) { await mouse('mouseMoved', 900 - 20 * k, 500 - 12 * k); await sleep(20); } await mouse('mouseReleased', 780, 428);
  const d1 = await views();
  say(near(d1.m.half, d0.m.half) && d1.m.cx - d0.m.cx > 100 && d1.s.cx - d0.s.cx > 100 && near(gap(d1), gap(d0), 1e-3), 'ドラッグで、2 体が一緒に動く');
  for (let k = 0; k < 12; k++) await cdp('Input.dispatchMouseEvent', { type: 'mouseWheel', x: 900, y: 500, deltaX: 0, deltaY: 240 });
  await sleep(300); const d2 = await views();
  say(near(d2.m.half, 1400), `ホイールでいっぱいに引いても、上半身の限界で止まる（half ${Math.round(d2.m.half)}）`);
  for (let k = 0; k < 6; k++) { await mouse('mousePressed', 900, 900); await mouse('mouseMoved', 900, 100); await mouse('mouseReleased', 900, 100); }
  const d3 = await views(), yM = await ev(`({ s: ${SUBW}.__pair.metrics.yMax })`);
  say(d3.s.cy + d3.s.half <= yM.s, `上へいっぱいにドラッグしても、絵の下の端は出ない（サブの画面の下 ${Math.round(d3.s.cy + d3.s.half)} ≤ 絵の下 ${Math.round(yM.s)}）`);
  await press(q1('#viewreset')); const d4 = await views();
  say(near(d4.m.half, 1240) && near(gap(d4), gap(d0), 1e-3), '「配置を戻す」で、枠だけが初期に戻る（身長・サイズ・左右は、そのまま）');

  // ================= サブは、操作を受けない
  await key('3'); await sleep(300);
  const ex = await ev(`[__state().expr, ${SUBW}.__state().expr]`);
  say(ex[0] !== '通常' && ex[1] === '通常', `数字キーは、メインの表情だけを変える（メイン ${ex[0]}・サブ ${ex[1]}）`);
  await key('1');
  // 軽い: サブの描く回数。60 Hz でも 120 Hz でも、1 秒に 30 回ほど
  const subFps = () => ev(`new Promise((r) => { let n = 0; const p = ${SUBW}.__pair, f = () => { n++; p.whenDrawn(f); }; p.whenDrawn(f); setTimeout(() => { p.whenDrawn(null); r(n / 2); }, 2000); })`);
  const f0 = await subFps(); await press(byText('#pairlight button', '軽い')); const f1 = await subFps();
  say(f1 <= 34 && f1 >= Math.min(20, f0 * 0.6), `「軽い」で、サブを描く回数が 1 秒に 30 回ほどになる（${f0} → ${f1}）`);
  await press(byText('#pairlight button', 'なめらか'));
  await press(q1('#pairreset')); v = await views();
  say(near(gap(v) * 1240, 1400) && await ev(`+document.querySelector('iframe.pairsub').style.zIndex === 1 && [...document.querySelectorAll('#pairopts label.sl input')].map((i) => +i.value).join() === '1,0,1,0,1,0,1,1'`), '「ペアの設定をもとに戻す」で、全部が初期値に戻る');

  // ================= 画面より下を省いた計算で、見えるはずの物が消えていない
  await ev(`(() => { for (const w of [window, ${SUBW}]) for (const i of [...w.document.querySelectorAll('#p_feel > label.sl input')]) { i.value = i.max; i.dispatchEvent(new w.Event('input')); } top.__subWrites = []; })()`);   // 動きの好みを最大に
  for (const [nm, set] of [['初期の配置', [1, 0, 1, 0, 1]], ['サイズ 60%・身長 +20 cm', [1, 20, 0.6, 20, 0.6]], ['サイズ 140%・身長 −20 cm', [1, -20, 1.4, -20, 1.4]]]) for (const far of [false, true]) {
    for (let i = 0; i < 5; i++) await setSlider(i, set[i]);
    await press(q1('#viewreset'), 100);
    if (far) for (let k = 0; k < 6; k++) await cdp('Input.dispatchMouseEvent', { type: 'mouseWheel', x: 900, y: 500, deltaX: 0, deltaY: 240 });
    const r = await cropRun(3);
    say(Object.keys(r.bad).length === 0 && r.n > 20, `画面より下を省いても、見える物が消えない: ${nm}${far ? '・いちばん引く' : ''}（${r.n} コマ。省いた点 メイン ${r.cut[0]}%・サブ ${r.cut[1]}%）` + (Object.keys(r.bad).length ? ': ' + JSON.stringify(r.bad) : ''));
  }
  await press(q1('#pairreset'));
  clean('ここまで');

  // ================= 選び直す・外す
  await choose(third); await sleep(150); await choose(other); await sleep(100); await choose(third);
  say(await waitPair(third), `読み込みの途中で選び直しても、最後に選んだサブだけになる（${third}）`);
  for (let i = 0; i < 10; i++) { await choose(i % 2 ? third : other); await waitPair(i % 2 ? third : other); }
  clean('サブを 10 回替えたあと');
  await choose(''); await sleep(300);
  const back = await ev('__view()');
  say(await ev(`!document.querySelector('iframe') && !document.body.classList.contains('pair') && document.querySelector('#pairopts').hidden`) && ['cx', 'cy', 'half'].every((k) => near(back[k], view0[k], 1e-6)) && await ev(`localStorage.getItem(${JSON.stringify(model + '.view.v1')}) === null`), '「なし」で 1 体に戻り、1 体用の配置も、その保存も、変わっていない');
  await choose(other); await sleep(100); await choose(''); await sleep(2500);
  say(await ev(`!document.querySelector('iframe') && document.querySelector('#pairmsg').textContent === ''`), '読み込みの途中で「なし」にしても、あとから出てこない');

  // ================= 開き直す・モデルを替える・URL
  await choose(other); await waitPair(other); await setSlider(0, 1.3); await sleep(100);
  await cdp('Page.navigate', { url: pageUrl('') }); await waitReady(); await sleep(500);
  say(await ev(`!document.querySelector('iframe')`), '開き直すと、1 体で始まる');
  await cdp('Page.navigate', { url: pageUrl('pair=' + other) }); await waitReady();
  say(await waitPair(other) && near(gap(await views()) * 1240, 1820), 'URL の pair= で、2 体で始まり、前に決めた距離（130%）が残っている');
  const pick = (m) => ev(`(() => { const s = document.querySelector('#modelsel'); s.value = ${JSON.stringify(m)}; s.dispatchEvent(new Event('change')); })()`);
  const waitModel = async (m) => { for (let i = 0; i < 80; i++) { await sleep(500); if (await ev(`window.__ready === true && new URL(location.href).searchParams.get('model') === ${JSON.stringify(m)}`).catch(() => false)) return true; } return false; };
  await choose(third); await waitPair(third); await pick(other); await waitModel(other);
  say(await waitPair(third), `メインのモデルを替えても、今のサブが残る（URL の ${other} ではなく、選び直した ${third}）`);
  await choose(''); await pick(model); await waitModel(model); await sleep(500);
  say(await ev(`!document.querySelector('iframe') && !new URL(location.href).searchParams.has('pair')`), '「なし」にしてから替えると、サブは出てこない');
  await cdp('Page.navigate', { url: pageUrl(`pair=${other}&cx=1700&cy=700&zoom=1`) }); await waitReady(); await waitPair(other); v = await views();
  say(near(v.m.half, 1060) && near((v.m.cx + v.s.cx) / 2, 1700), 'ペアのときの URL の cx・cy・zoom は、2 体に共通の枠になる');
  await choose(''); await sleep(200);
  const v1 = await ev('__view()');
  say(['cx', 'cy', 'half'].every((k) => near(v1[k], view0[k], 1e-6)), 'そのあと 1 体に戻すと、1 体用の配置になる');
  await cdp('Page.navigate', { url: `http://127.0.0.1:${port}/index.html?model=${model}&role=sub&ui=0&bg=transparent&pair=${other}` }); await waitReady(); await sleep(800);
  say(await ev(`!document.querySelector('iframe') && !!window.__pair`), 'サブの窓は、pair= を無視する');
  clean('開き直し・切り替え');

  // ================= 配信用の URL（「OBS 用の URL をコピー」）: 開き直すと、同じ配置・同じ調整になる
  await ev(`localStorage.clear(); localStorage.setItem(${JSON.stringify(other + '.user.v1')}, '{"sway":0.5}')`);   // サブのキャラの、前に決めた好み
  await cdp('Page.navigate', { url: pageUrl('') }); await waitReady(); await openSec('pair');
  await ev(`(() => { const i = document.querySelector('#p_feel > label.sl input'); i.value = 1.5; i.dispatchEvent(new Event('input')); })()`);   // メインの好み（髪と飾りの揺れ）
  await choose(other); await press(q1('#obsurl'), 50);
  const early = await ev(`[document.querySelector('#obsbox')?.value || '', document.querySelector('#obsmsg').textContent, ${PAIR_ON}]`).catch(() => null);
  if (early && !early[2]) say(!early[0] && /読み込んで/.test(early[1]), 'サブの読み込みの途中では、URL を作らず、理由を出す');
  await waitPair(other);
  await setSlider(1, 6); await setSlider(4, 0.85); await setSlider(5, 0.3); await setSlider(6, 0.5);   // メインの身長・サブのサイズ・体のゆれ・反応（距離は初期値のまま）
  await press(byText('#pairside button', '左')); await press(byText('#pairfront button', 'サブ')); await press(byText('#pairlight button', '軽い'));
  await mouse('mousePressed', 900, 500); await mouse('mouseMoved', 860, 470); await mouse('mouseMoved', 820, 440); await mouse('mouseReleased', 820, 440);
  const state = () => ev(`({ v: [__view(), ${SUBW}.__view()].map((v) => [v.cx, v.cy, v.half]), sway: [__state().user.sway, ${SUBW}.__state().user.sway], z: +document.querySelector('iframe.pairsub').style.zIndex, p: [...document.querySelectorAll('#pairopts label.sl input')].map((i) => +i.value).join(), on: [...document.querySelectorAll('#pairopts .seg button.on')].map((b) => b.textContent).join('・') })`);
  const s0 = await state();
  await press(q1('#obsurl'), 400);
  const url = await ev(`document.querySelector('#obsbox')?.value || ''`), U = url ? new URL(url).searchParams : new URLSearchParams();
  say(U.get('pair') === other && U.get('ui') === '0' && U.get('bg') === 'transparent' && /"pair"/.test(U.get('set') || ''), `ペアのときも、「OBS 用の URL をコピー」で URL ができる（${decodeURIComponent(url.replace(/^http:\/\/127\.0\.0\.1:\d+/, ''))}）`);
  // OBS は別の保存場所なので、保存した値の無い所で開く。保存した距離が残っているブラウザで開いても、URL のほうが優先
  await ev(`localStorage.clear(); localStorage.setItem('keshin2d.pair.v1', '{"dist":1.8}')`);
  await cdp('Page.navigate', { url }); await waitReady();
  const opened = await waitPair(other); await sleep(600);
  const s1 = opened ? await state() : null;
  say(opened && s1.v.every((a, i) => a.every((x, k) => near(x, s0.v[i][k], 2))) && s1.p === s0.p && s1.on === s0.on && s1.z === s0.z, `その URL を開くと、同じ配置・同じ設定の 2 体になる（${s1 && s1.on}・つまみ ${s1 && s1.p}）`);
  say(opened && s1.sway.join() === '1.5,0.5', `2 体それぞれの好みの値も渡っている（髪と飾りの揺れ: メイン ${s1 && s1.sway[0]}・サブ ${s1 && s1.sway[1]}）`);
  say(await ev(`!document.querySelector('#ui').getClientRects().length && !document.querySelector('#showui')?.getClientRects().length`), '配信用の URL では、パネルも「出す」ボタンも出ない');
  const seen = await ev('window.__seen');
  say(seen.n > 20 && !seen.ui && !seen.bg && !seen.solo && await ev(`getComputedStyle(document.querySelector('#view')).visibility === 'visible'`), `読み込みの間も、パネル・背景・1 体だけの絵が、一瞬も映らない（${seen.n} コマのうち、パネル ${seen.ui}・背景 ${seen.bg}・1 体だけ ${seen.solo}）`);
  // 透過: 背景を透明にして撮り、キャラのいない所が透け（隅は、耳が掛かることがあるので、面積で見る）、2 体の顔が透けていないことを見る
  await cdp('Emulation.setDefaultBackgroundColorOverride', { color: { r: 0, g: 0, b: 0, a: 0 } });
  const png = (await cdp('Page.captureScreenshot', { format: 'png' })).data; await writeFile(path.join(outDir, 'pair_5_obs_url.png'), Buffer.from(png, 'base64'));
  await cdp('Emulation.setDefaultBackgroundColorOverride');
  const al = await ev(`(async () => { const i = new Image(); i.src = 'data:image/png;base64,${png}'; await i.decode(); const c = new OffscreenCanvas(i.width, i.height), g = c.getContext('2d', { willReadFrequently: true }); g.drawImage(i, 0, 0);
    const k = i.width / innerWidth, a = (x, y) => g.getImageData(Math.round(x * k), Math.round(y * k), 1, 1).data[3];
    const face = (w, y) => { const v = w.__view(), s = innerHeight / 2 / v.half; return a(innerWidth / 2 + (1500 - v.cx) * s, innerHeight / 2 + (y - v.cy) * s); };
    const eyeY = ${SUBW}.__pair.metrics.eyeY; const D = g.getImageData(0, 0, i.width, i.height).data; let clear = 0; for (let k = 3; k < D.length; k += 4) if (!D[k]) clear++; return [Math.round(400 * clear / D.length), face(window, eyeY + 60), face(${SUBW}, eyeY + 60)]; })()`);
  say(al[0] >= 10 && al[1] === 255 && al[2] === 255, `背景が透けて、2 体の顔は透けていない（まったく透明な所 ${al[0]}%、顔の不透明度 メイン ${al[1]}・サブ ${al[2]}。255 = 不透明）`);
  say(await ev(`localStorage.getItem('keshin2d.pair.v1')`) === '{"dist":1.8}', 'URL で開いただけでは、前に保存した設定を書き換えない');
  clean('配信用の URL');
  await cdp('Page.navigate', { url: `http://127.0.0.1:${port}/index.html?model=${model}&ui=0&bg=transparent` }); await waitReady(); await sleep(500);
  const seen1 = await ev('window.__seen');
  say(seen1.n > 5 && !seen1.ui && !seen1.bg && seen1.solo > 0, `1 体の配信用の URL でも、読み込みの間に、パネルと背景が映らない（${seen1.n} コマのうち、パネル ${seen1.ui}・背景 ${seen1.bg}）`);
  await cdp('Page.navigate', { url: `http://127.0.0.1:${port}/index.html?model=${model}&ui=0&bg=transparent&pair=no_such_model` }); await waitReady();
  say(await until(`getComputedStyle(document.querySelector('#view')).visibility === 'visible'`, 8), '配信用の URL のサブを読み込めないときは、メインだけを出す');
  errClean();
  await ev('localStorage.clear()');

  // ================= 読み込めないサブ
  await cdp('Page.navigate', { url: pageUrl('pair=no_such_model') }); await waitReady();
  let why = ''; const t0 = Date.now(); for (let i = 0; i < 60 && !/読み込めませんでした/.test(why); i++) { await sleep(100); why = await ev(`document.querySelector('#pairmsg').textContent`); }
  const fr = await frames(1000);
  say(/読み込めませんでした/.test(why) && Date.now() - t0 < 6000 && fr > 10 && await ev(`!document.querySelector('iframe') && document.querySelector('#pairsel').value === ''`), `無いモデルを書いても、すぐ理由が出て、メインは動き続ける（${((Date.now() - t0) / 1000).toFixed(1)} 秒・「${why}」）`);
  errClean();

  // ================= カメラ（テスト用の偽のカメラ）と一緒に使う
  await openSec('pair'); await choose(other); await waitPair(other);
  await ev('document.querySelector("#ui").scrollTop = 0'); await press(q1('#modes button[data-mode="camera"]'));
  let st = ''; for (let i = 0; i < 80 && !/追従中|できませんでした/.test(st); i++) { await sleep(500); st = await ev('document.querySelector("#status").textContent'); }
  await sleep(1000); await shot('4_camera');
  say(/追従中/.test(st) && await ev(`__state().mode === 'camera' && ${SUBW}.__state().mode === 'partner' && !!document.querySelector('#campv').getClientRects().length`), `ペアでも、カメラで追従が始まる（「${st}」）`);
  say(errors.length === 0, 'カメラと一緒に使っても、スクリプトのエラーが出ていない' + (errors.length ? ': ' + errors.slice(0, 3).join(' / ') : ''));

  const w = await ev('window.__subWrites || []');
  say(w.length === 0, 'サブの窓は、ブラウザの保存へ書き込まない' + (w.length ? ': ' + w.join('・') : ''));
  const ext = reqs.filter((u) => !/^http:\/\/127\.0\.0\.1:/.test(u) && !/^(data|blob|about):/.test(u));
  say(ext.length === 0, '外への通信が無い' + (ext.length ? ': ' + ext.slice(0, 3).join(' ') : ''));
  await ev('localStorage.clear()');   // 確かめるために変えた保存値を残さない
} catch (e) { say(false, e.stack || e.message); }
console.log(bad ? `NG ${bad} 件。画面: ${outDir}` : `全部 ok。画面: ${outDir}`);
await finish(bad ? 1 : 0);
