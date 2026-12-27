// 許可された相方の画面（ベータ）。カメラの読み取りは、いつもの画面と同じ js/input/camera.js を、そのまま使う（同じ動きになるように）。
// 送る物: { t: 'f', v: [数字（js/pair/remote.js の KEYS の順）], n: 時刻 }・{ t: 'e', x: 表情の名前 }・{ t: 'p' }（つながっている印）
// 届く物: { t: 's', side: 相手のいる側（左 −1・右 +1）, exprs: [表情の名前], cam: 口と笑った目の合わせ方（モデルの camMouth） }・{ t: 'bye', why }
const V = '?v=' + Date.now(), $ = (s) => document.querySelector(s);
const [{ setupCamera }, { PARAMS }, { KEYS }] = await Promise.all(['./js/input/camera.js', './js/presets.js', './js/pair/remote.js'].map((f) => import(f + V)));
const clamp = (v, a, b) => Math.min(Math.max(v, a), b), lerp = (a, b, k) => a + (b - a) * k;
const status = (t) => { $('#status').textContent = t; };

// ---- カメラ（camera.js が要る物だけを渡す）
const P_OF = {}, target = {}, model = {};
for (const p of PARAMS) { P_OF[p.key] = p; target[p.key] = p.def; }
let yaw = 0, seen = -1e9;   // seen: 顔を読めた時刻（camera.js は、顔を読めたコマでだけ yaw を書く）
Object.defineProperty(target, 'yaw', { get: () => yaw, set: (v) => { yaw = v; seen = performance.now(); }, enumerable: true });
const ST = { mode: 'camera', mirror: true, micOn: false, pair: true };   // pair: カメラの新しいコマが来たときだけ読む
const camera = await setupCamera({ $, DEG: Math.PI / 180, JS_V: V.slice(3), ST, TAU: Math.PI * 2, body: {}, clamp, lerp, model, status, target, setMode: () => {} }, { restMouth() {}, P_OF });
$('#start').addEventListener('click', async () => {
  $('#start').disabled = true;
  await camera.startCamera();   // 始められなかったときは、理由を status に出す
  $('#start').hidden = document.body.classList.contains('cam-live'); $('#start').disabled = false;
});
$('#mirror').addEventListener('change', (e) => { ST.mirror = e.target.checked; });

// ---- つなぐ
const SAY = { in: ['live', '● つながっています'], away: ['', '● 切れました。つなぎ直しています…'], other: ['bad', '● 別のタブで開いたか、ほかの人が入ったので、この画面は終わりました'],
  out: ['bad', '● 退出になりました'], closed: ['bad', '● 部屋が閉じられました。このタブは、閉じてかまいません'] };
let ws = null, over = false, expr = '', sent = 0, read = 0;
const say = (k) => { [$('#link').className, $('#link').textContent] = SAY[k] || SAY.closed; };
const send = (m) => { if (ws && ws.readyState === 1 && ws.bufferedAmount < 4096) { ws.send(JSON.stringify(m)); sent = performance.now(); } };   // 送りきれずに残っている間は、送らない（遅れて届く動きを増やさない）
function end(why) {
  over = true; say(why); if (ws) ws.close();
  const s = $('#cam').srcObject; if (s) for (const t of s.getTracks()) t.stop();   // 終わったら、カメラも止める
  document.body.classList.remove('cam-live'); $('#start').hidden = true; $('#exprs').textContent = ''; $('#side').textContent = ''; status('');
}
function pick(name) { expr = name; for (const b of $('#exprs').children) b.classList.toggle('on', b.textContent === name); send({ t: 'e', x: name }); }
function setting(m) {
  model.camMouth = m.cam && typeof m.cam === 'object' ? m.cam : undefined;
  $('#side').textContent = m.side > 0 ? '相手のキャラは、あなたの右側にいます。' : '相手のキャラは、あなたの左側にいます。';
  const names = Array.isArray(m.exprs) ? m.exprs.filter((x) => typeof x === 'string').slice(0, 60) : [];
  $('#exprs').replaceChildren(...names.map((x) => { const b = document.createElement('button'); b.textContent = x; b.addEventListener('click', () => pick(x)); return b; }));
  if (names.length) pick(names.includes(expr) ? expr : names[0]);
}
function connect() {
  ws = new WebSocket((location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/ws');
  ws.onopen = () => { say('in'); if (expr) send({ t: 'e', x: expr }); };
  ws.onmessage = (e) => { let m; try { m = JSON.parse(e.data); } catch (err) { return; } if (m.t === 's') setting(m); else if (m.t === 'bye') end(m.why); };
  ws.onclose = async () => {
    if (over) return;
    say('away');
    try { const r = await fetch('wait'); if (r.ok && await r.text() !== 'ok') { end('closed'); return; } } catch (e) { /* ネットが切れている: つなぎ直しを続ける */ }
    setTimeout(() => { if (!over) connect(); }, 1500);
  };
}
connect();

// ---- 毎コマ: カメラを読み、新しく顔を読めたら送る
let last = 0;
function tick() {
  if (over) return;
  const now = last = performance.now();
  camera.trackCamera(now);
  if (seen > read && now - sent > 28) { read = seen; send({ t: 'f', v: KEYS.map((k) => Math.round(target[k] * 1000) / 1000), n: Math.round(now) }); }
  else if (now - sent > 3000) send({ t: 'p' });   // 顔が写っていない間も、つながっている印を送る（サーバーは、12 秒とだえると切る）
  if (document.body.classList.contains('cam-live')) status(now - seen > 1000 ? '顔が写っていません' : '動きを送っています');
}
(function frame() { tick(); if (!over) requestAnimationFrame(frame); })();
// ほかの窓の後ろに隠れると、ブラウザは描画を止める。その間も続ける（ページのタイマーは 1 秒に 1 回に落とされるので、Worker のタイマーで起こす）
new Worker(URL.createObjectURL(new Blob(['setInterval(() => postMessage(0), 33)'], { type: 'text/javascript' }))).onmessage = () => { if (performance.now() - last > 150) tick(); };
window.__guest = { target };   // 確かめの道具が、顔の代わりに値を入れる（partsgen/tools/room_uicheck.mjs）
