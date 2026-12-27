// ペア配信（2 体表示）の、配置の計算（js/pair/layout.js）と、サブの動き（js/pair/brain.js・js/input/partner.js）の確かめ。ブラウザは使わない。
//   node partsgen/tools/pair_check.mjs
// 1. 何も変えていないキャラの VIEW は、共通の枠 G と同じ（1 体のときと同じ見え方）
// 2. 距離で、2 体の顔の中心の間が決まる。左右を替えると、入れ替わるだけ
// 3. 身長を変えても、絵の大きさは変わらない。サイズを変えても、目の高さは変わらない
// 4. ドラッグ（G をずらす）・ホイール（G の大きさを変える）で、2 体の並び方は変わらない
// 5. 上半身に限る: 引きすぎない・絵の下の端が画面に出ない
// 6. 保存した値が壊れていても、使える設定になる
// 8. 離れた相方の動き（ベータ。js/pair/remote.js・js/input/partner.js）: 抜け・ばらつき・順番の入れ替わりがあってもつながる・とだえたら自動へ戻る・こわれた値を使わない
// 7. サブの動き: 30 分ぶんを早送りで動かして、気分の長さ・見つめる時間の上限・頷きの間・値の跳びが無いこと・メインへの反応を確かめる
import { HEAD_X, DIST_UNIT, CM_UNIT, FEET_MARGIN, G_DEF, G_HALF, RANGES, cleanSet, cleanG, diffSet, charPlace, viewOf, limitG, geoOf } from '../../js/pair/layout.js';
import { MOODS, NOD_GAP, SLEEPY_FIRST, SLEEPY_GAP, STARE_MAX, STARE_REST } from '../../js/pair/brain.js';
import { setupAuto } from '../../js/input/auto.js';
import { glide, setupPartner } from '../../js/input/partner.js';
import { KEYS, LOST, createRemote } from '../../js/pair/remote.js';
import { EXPR, PARAMS } from '../../js/presets.js';
import { setupRng } from '../../js/rng.js';

let fail = 0, n = 0;
const ok = (cond, msg) => { n++; if (!cond) fail++; console.log((cond ? 'ok ' : 'NG ') + msg); };
const near = (a, b, e = 1e-6) => Math.abs(a - b) <= e;
const H = 1000;   // 画面の高さ（画素）
// モデルの点が、画面のどこ（画素。まん中が 0）に出るか。gl.js の頂点シェーダと同じ式
const scr = (V, x, y) => [(x - V.cx) / V.half * H / 2, (y - V.cy) / V.half * H / 2];
const E = { usagi: 836.6, usagi_agy: 829.3, akuma: 833.3, kuro: 796.3, shiro: 744.8 };   // 同梱のモデルの目の高さ
const def = cleanSet(null);

ok(def.dist === 1 && def.mainH === 0 && def.subS === 1 && def.side === 'right' && def.front === 'main' && def.light === false, '初期値: 距離 100%・身長 0・サイズ 100%・メインが右で手前・なめらか');

for (const e of Object.values(E)) {
  const v = viewOf(G_DEF, { ox: 0, h: 0, s: 1 }, e);
  if (!(near(v.cx, G_DEF.cx) && near(v.cy, G_DEF.cy) && near(v.half, G_DEF.half))) { ok(false, '何も変えていないキャラの VIEW が G と違う（目の高さ ' + e + '）'); }
}
ok(true, '何も変えていないキャラの VIEW は、共通の枠 G と同じ（同梱の 5 体の目の高さで）');

const faceX = (set, who, G = G_DEF, e = 800) => scr(viewOf(G, charPlace(set, who), e), HEAD_X, 0)[0] * G.half * 2 / H;   // 顔の中心の画面の位置を、モデルの座標の長さに直す
for (const dist of [RANGES.dist[0], 1, RANGES.dist[1]]) {
  const s = cleanSet({ dist, mainS: 1.3, subS: 0.7 });
  ok(near(faceX(s, 'main') - faceX(s, 'sub'), dist * DIST_UNIT, 1e-4), `距離 ${Math.round(dist * 100)}% で、顔の中心の間が ${dist * DIST_UNIT}（サイズが違っても同じ）`);
}
{
  const r = cleanSet({ side: 'right' }), l = cleanSet({ side: 'left' });
  ok(faceX(r, 'main') > 0 && faceX(r, 'sub') < 0 && faceX(l, 'main') < 0 && faceX(l, 'sub') > 0 && near(faceX(r, 'main'), faceX(l, 'sub')), '左右を替えると、2 体の位置が入れ替わる');
}

let badH = 0, badS = 0, cnt = 0;
for (const e of Object.values(E)) for (const h of [-20, -7, 0, 13, 20]) for (const s of [0.6, 0.85, 1, 1.4]) for (const G of [G_DEF, { cx: 1300, cy: 1100, half: 700 }]) {
  cnt++;
  const base = viewOf(G, charPlace(cleanSet({ mainS: s }), 'main'), e), v = viewOf(G, charPlace(cleanSet({ mainH: h, mainS: s }), 'main'), e);
  const up = (scr(base, HEAD_X, e)[1] - scr(v, HEAD_X, e)[1]) * G.half * 2 / H;   // 上へ動いた量（モデルの座標の長さ）
  if (!near(v.half, base.half) || !near(up, h * CM_UNIT, 1e-4) || !near(v.cx, base.cx)) badH++;
  const one = viewOf(G, charPlace(cleanSet({ mainH: h }), 'main'), e), len = (V) => scr(V, 0, 1167)[1] - scr(V, 0, 111)[1];
  if (!near(scr(one, HEAD_X, e)[1], scr(v, HEAD_X, e)[1], 1e-6) || !near(len(v) / len(one), s, 1e-9)) badS++;
}
ok(badH === 0, `身長を変えると、その分だけ上下に動き、大きさは変わらない（${cnt} 通り）`);
ok(badS === 0, `サイズを変えると、その倍率になり、目の高さは変わらない（${cnt} 通り）`);

{
  const s = cleanSet({ dist: 1.2, mainH: 8, subS: 0.8 });
  const rel = (G) => { const a = scr(viewOf(G, charPlace(s, 'main'), E.kuro), HEAD_X, E.kuro), b = scr(viewOf(G, charPlace(s, 'sub'), E.usagi), HEAD_X, E.usagi); return [(a[0] - b[0]) * G.half, (a[1] - b[1]) * G.half]; };
  const a = rel(G_DEF), b = rel({ cx: 900, cy: 400, half: 1240 }), c = rel({ cx: 1500, cy: 780, half: 500 });
  ok(near(a[0], b[0], 1e-6) && near(a[1], b[1], 1e-6) && near(a[0], c[0], 1e-6) && near(a[1], c[1], 1e-6), 'ドラッグとホイールで、2 体の並び方（距離・高さの差）は変わらない');
}

{
  const far = limitG({ cx: 1500, cy: 780, half: 5000 }, def, {});
  ok(far.half === G_HALF[1], '引きの限界で止まる（half ' + G_HALF[1] + '）');
  let bad = 0, k = 0;
  for (const yMax of [2300, 3000, 6000]) for (const h of [-20, 0, 20]) for (const s of [0.6, 1, 1.4]) for (const half of [600, 1240, 1400]) {
    k++;
    const set = cleanSet({ mainH: h, mainS: s }), M = { main: { eyeY: 800, yMax }, sub: { eyeY: 830, yMax: 6300 } };
    const G = limitG({ cx: 1500, cy: 9000, half }, set, M);
    for (const who of ['main', 'sub']) { const v = viewOf(G, charPlace(set, who), M[who].eyeY); if (v.cy + v.half > M[who].yMax - FEET_MARGIN + 1e-6) bad++; }
  }
  ok(bad === 0, `下へいっぱいに動かしても、絵の下の端が画面に出ない（${k} 通り）`);
  const G = limitG(Object.assign({}, G_DEF), def, { main: { eyeY: 836.6, yMax: 6290 }, sub: { eyeY: 744.8, yMax: 7980 } });
  ok(G.cx === G_DEF.cx && G.cy === G_DEF.cy && G.half === G_DEF.half, '同梱のモデルの初期の配置は、止められない');
  ok(G_DEF.cy - G_DEF.half <= -426, 'いちばん高い耳（うさぎv2 の −426）が、初期の画面に入る');
}

{
  const s = cleanSet({ dist: 'x', mainH: 999, mainS: NaN, subH: null, subS: -3, side: 'up', front: 5, light: 'yes' });
  ok(s.dist === 1 && s.mainH === 20 && s.mainS === 1 && s.subH === 0 && s.subS === 0.6 && s.side === 'right' && s.front === 'main' && s.light === false, '壊れた設定は、初期値か、範囲の端になる');
  ok(JSON.stringify(cleanG({ cx: 1, cy: null, half: 3 })) === JSON.stringify(G_DEF) && cleanG({ cx: 1, cy: 2, half: 9999 }).half === G_HALF[1] && cleanG('x').cx === 1500, '壊れた配置は、初期の配置か、範囲の端になる');
  const some = cleanSet({ dist: 1.3, subH: -4, drift: 0.25, light: true, side: 'left' });
  ok(JSON.stringify(diffSet(cleanSet(null))) === '{}' && JSON.stringify(cleanSet(diffSet(some))) === JSON.stringify(some), `配信用の URL には、初期値と違う設定だけを入れ、開くと元の設定に戻る（${JSON.stringify(diffSet(some))}）`);
  ok(JSON.stringify(cleanSet(cleanSet({ dist: 1.3, subH: -4, light: true, side: 'left' }))) === JSON.stringify(cleanSet({ dist: 1.3, subH: -4, light: true, side: 'left' })), '保存して読み直しても、同じ設定になる');
}

// ---- サブの動き。本物の brain.js・partner.js・auto.js を、ブラウザなしで動かす
{
  const s = cleanSet({ side: 'right', mainH: 20 }), M = { main: { eyeY: 800, yMax: 6000 }, sub: { eyeY: 800, yMax: 6000 } };
  const g = geoOf(s, M), g2 = geoOf(cleanSet({ side: 'left', subH: 20 }), M);
  ok(g.side === 1 && g.dy > 0.5 && g2.side === -1 && g2.dy < -0.5, `メインのいる方向: 右・背が高いと上（${g.dy.toFixed(2)}）、左・サブの背が高いと下（${g2.dy.toFixed(2)}）`);
  ok(geoOf(cleanSet(null), M).dy === 0, '身長の差が無ければ、目の高さの差は 0');
}
{
  const G = glide(); G.to(1, 1); let prev = 0, pd = 0, maxJ = 0;
  for (let i = 0; i < 240; i++) { if (i === 40) G.to(-1, 0.8); if (i === 70) G.to(0.5, 1.2); const v = G.step(1 / 120), d = v - prev; maxJ = Math.max(maxJ, Math.abs(d - pd)); prev = v; pd = d; }
  ok(Math.abs(prev - 0.5) < 1e-9 && maxJ < 0.004, `途中で目標が 2 回変わっても、速さが跳ばずに、最後の目標へ着く（1 コマの速さの変わり方 最大 ${maxJ.toFixed(4)}）`);
}
const TAU = Math.PI * 2, clamp = (v, a, b) => Math.min(b, Math.max(a, v)), lerp = (a, b, t) => a + (b - a) * t;
// sec 秒ぶん動かす。main(t) は、その時刻のメインの様子。each(コマごとの記録) を呼ぶ
async function run({ sec, fps = 60, seed = 7, cool = false, main = () => ({}), opt = { react: 1, gaze: 1 }, geo = { side: 1, dy: 0 }, each, before }) {
  const { random } = setupRng({ get: () => String(seed) });
  const target = {}, cur = {}, P_OF = {}, body = { act: 0 };
  for (const p of PARAMS) { target[p.key] = cur[p.key] = p.def; P_OF[p.key] = p; }
  const env = { ST: { drift: 0 }, TAU, USER: { puru: 1 }, JS_V: '', body, clamp, cur, eyeTune: { gazeBounce: 1 }, lerp, model: cool ? { style: 'cool' } : {}, random, smoother: (x) => x * x * x * (x * (x * 6 - 15) + 10), target };
  const I = Object.assign({ P_OF }, setupAuto(env));
  const { runPartner, partner } = await setupPartner(env, I);
  partner.setOpts(opt); partner.setGeo(geo);
  const cue = { mouth: 0, vol: 0, mic: false, yaw: 0, smile: 0 };
  if (before) before(partner);
  for (let i = 0; i < sec * fps; i++) {
    const t = i / fps;
    partner.setCue(Object.assign(cue, { mouth: 0, vol: 0, mic: false, yaw: 0, smile: 0 }, main(t)));
    runPartner(t * 1000); const bl = I.autoBlink(t * 1000);
    each({ t, S: partner.brain.state, o: partner.brain.out, T: target, bl, lid: partner.eyeR, by: body.act });
  }
}
// まとめて数える
async function stat(a) {
  const R = { moods: [], look: { front: 0, main: 0, away: 0 }, stare: 0, rest: Infinity, nods: [], jump: {}, jerk: {}, max: {}, looks: 0, smile: 0, sig: 0, tilt: 0 };
  let mood = null, stare = 0, off = 9, nn = 0, ln = 0, prev = null, pd = {};
  const fps = a.fps || 60;
  await run(Object.assign({}, a, { each: (f) => {
    if (f.S.mood !== mood) { if (R.moods.length) R.moods[R.moods.length - 1].len = f.t - R.moods[R.moods.length - 1].t; mood = f.S.mood; R.moods.push({ m: mood, t: f.t, len: null }); }
    const k = f.o.look.kind; R.look[k] += 1 / fps;
    if (k === 'main') { if (stare === 0 && R.look.main > 0.1) R.rest = Math.min(R.rest, R.capped ? off : Infinity); stare += 1 / fps; R.stare = Math.max(R.stare, stare); off = 0; } else { if (stare > 0) R.capped = stare >= STARE_MAX - 0.05; stare = 0; off += 1 / fps; }
    if (f.o.nod.n !== nn) { nn = f.o.nod.n; R.nods.push({ t: f.t, m: mood }); }
    if (f.o.look.n !== ln) { ln = f.o.look.n; R.looks++; }
    const v = { yaw: f.T.yaw, pitch: f.T.pitch, roll: f.T.roll, bodyX: f.T.bodyX, lid: f.lid, smile: f.o.smile };
    for (const q in v) { R.max[q] = Math.max(R.max[q] || 0, Math.abs(v[q])); if (prev) { const d = (v[q] - prev[q]) * fps; R.jump[q] = Math.max(R.jump[q] || 0, Math.abs(d)); if (pd[q] !== undefined) R.jerk[q] = Math.max(R.jerk[q] || 0, Math.abs(d - pd[q])); pd[q] = d; } if (!isFinite(v[q])) R.nan = q; }
    prev = v; R.smile += f.o.smile > 0.5 ? 1 / fps : 0; R.sig += v.yaw * 1.3 + v.pitch; if (a.also) a.also(f);
  } }));
  R.total = a.sec; R.share = (k) => Math.round(100 * R.look[k] / a.sec);
  return R;
}
const HALF_H = 1800;
for (const cool of [false, true]) {
  const nm = cool ? 'クール系' : 'ふつう', R = await stat({ sec: HALF_H, cool }), done = R.moods.filter((m) => m.len !== null);
  const len = (m) => done.filter((x) => x.m === m).map((x) => x.len), okLen = Object.keys(MOODS).every((m) => len(m).every((l, i) => l <= MOODS[m].len[1] + 0.1 && (l >= MOODS[m].len[0] - 0.1 || (m === 'normal' && i === 0))));
  ok(okLen && new Set(done.map((x) => x.m)).size === 4 && done.every((x, i) => !i || x.m !== done[i - 1].m), `${nm}: 30 分で 4 つの気分が全部出て、長さが決めた範囲に入り、同じ気分が続かない（${Object.keys(MOODS).map((m) => m + ' ' + len(m).length + ' 回').join('・')}）`);
  const sl = done.filter((x) => x.m === 'sleepy');
  ok(sl.length > 0 && sl[0].t >= SLEEPY_FIRST && sl.every((x, i) => !i || x.t - (sl[i - 1].t + sl[i - 1].len) >= SLEEPY_GAP - 0.1), `${nm}: 「眠い」は、${SLEEPY_FIRST} 秒までは出ず、次まで ${SLEEPY_GAP} 秒あく（${sl.map((x) => Math.round(x.t) + ' 秒').join('・')}）`);
  ok(R.stare <= STARE_MAX + 0.1 && R.rest >= STARE_REST - 0.1, `${nm}: 続けて見つめるのは ${STARE_MAX} 秒まで（最大 ${R.stare.toFixed(1)}）。上限で外したあとは、${STARE_REST} 秒以上あける（最短 ${R.rest === Infinity ? '—' : R.rest.toFixed(1)}）`);
  ok(!R.nan && R.max.yaw <= 30 && R.max.pitch <= 25 && R.jump.yaw < 130 && R.jump.pitch < 110 && R.jerk.yaw < 14 && R.jerk.pitch < 16 && R.jerk.roll < 6, `${nm}: 顔の向きが跳ばない（1 秒に最大 左右 ${R.jump.yaw.toFixed(0)}・上下 ${R.jump.pitch.toFixed(0)}。1 コマの速さの変わり方 ${R.jerk.yaw.toFixed(1)}・${R.jerk.pitch.toFixed(1)}・かしげ ${R.jerk.roll.toFixed(1)}）`);
  ok(R.nods.length === 0 && R.share('main') >= 8 && R.share('main') <= 40 && R.looks > HALF_H / 14, `${nm}: メインが黙っているときは、頷かない。見る先は 1 分に ${(R.looks / 30).toFixed(1)} 回変わる（正面 ${R.share('front')}%・メイン ${R.share('main')}%・よそ ${R.share('away')}%）`);
}
// メインが話す: 4〜7 秒話して、1.5〜2.5 秒黙る、のくり返し（口は 1 秒に 4 回ほど開閉）
const talk = (t) => { const c = 8, u = t % c, L = 4 + 3 * (0.5 + 0.5 * Math.sin(Math.floor(t / c) * 2.1)); return u < L ? { mouth: 0.35 * (0.5 - 0.5 * Math.cos(TAU * 4 * u)) } : { mouth: 0 }; };
{
  const R = await stat({ sec: HALF_H, main: talk }), awake = R.nods.every((x) => x.m === 'normal' || x.m === 'around'), gaps = R.nods.slice(1).map((x, i) => x.t - R.nods[i].t);
  ok(R.nods.length / 30 >= 1.5 && R.nods.length / 30 <= 6 && Math.min(...gaps) >= NOD_GAP && awake, `メインが話すと、頷く（1 分に ${(R.nods.length / 30).toFixed(1)} 回・間は最短 ${Math.min(...gaps).toFixed(1)} 秒）`);
  const Q = await stat({ sec: HALF_H });
  ok(R.look.main > Q.look.main * 1.3, `メインが話すと、メインを見る時間が増える（${Q.share('main')}% → ${R.share('main')}%）`);
  const mic = (t) => { const v = talk(t); return { mic: true, vol: v.mouth * 1.5, mouth: 0 }; }, K = await stat({ sec: HALF_H, main: mic });
  ok(K.nods.length / 30 >= 1.5, `マイクの声の大きさでも、同じように頷く（1 分に ${(K.nods.length / 30).toFixed(1)} 回）`);
  const Z = await stat({ sec: HALF_H, main: talk, opt: { react: 0, gaze: 1 } }), Y = await stat({ sec: HALF_H, main: talk, opt: { react: 1.5, gaze: 1 } });
  ok(Z.nods.length === 0 && Y.nods.length > R.nods.length, `「反応の多さ」0% で頷かず、150% で増える（${Z.nods.length} → ${R.nods.length} → ${Y.nods.length} 回）`);
  const N = await stat({ sec: 600, opt: { react: 1, gaze: 0 } });
  ok(N.look.main === 0, '「見つめる多さ」0% で、メインが黙っていれば、メインを見ない');
  const J = await stat({ sec: HALF_H, main: (t) => ({ mouth: 0.6 + 0.004 * Math.sin(t * 90) }) });
  ok(J.nods.length === 0, '口を開けたまま（少しゆれる）なら、話しているとは見なさない');
}
{
  // メインが、サブの方（メインが右なら、画面の左 = −）を向く / 反対を向く。20 秒ごとに 3 秒
  const R = await stat({ sec: HALF_H, main: (t) => ({ yaw: t % 20 < 3 ? -20 : 0 }), opt: { react: 1, gaze: 0 } }), R2 = await stat({ sec: HALF_H, main: (t) => ({ yaw: t % 20 < 3 ? 20 : 0 }), opt: { react: 1, gaze: 0 } });
  ok(R.look.main > 60 && R.smile > 40 && R2.look.main === 0, `メインがサブの方を向くと、見返して、ほほえむ（見返した ${Math.round(R.look.main)} 秒・ほほえんだ ${Math.round(R.smile)} 秒）。反対を向いても、見返さない`);
  const L = await stat({ sec: HALF_H, main: (t) => ({ smile: t % 15 < 2 ? 1 : 0 }) });
  ok(L.smile > 40, `メインが笑うと、つられてほほえむ（30 分で ${Math.round(L.smile)} 秒）`);
}
{
  // 見つめる向き: メインが左なら左へ。背が高ければ見上げる
  let y = 0, p = 0, g = 0, n = 0;
  await run({ sec: 600, main: talk, geo: { side: -1, dy: 0.6 }, each: (f) => { if (f.o.look.kind === 'main' && f.S.t > f.S.moveEnd) { y += f.T.yaw; p += f.T.pitch; g += f.T.gazeX; n++; } } });
  ok(n > 100 && y / n < -10 && p / n > 4 && g / n < -0.4, `メインが左にいて背が高いと、左上を見て、瞳も寄せたまま（左右 ${(y / n).toFixed(0)}・上下 +${(p / n).toFixed(0)}・瞳 ${(g / n).toFixed(2)}）`);
}
{
  let lo = 1, hi = 0, drop = 0, nod = 0, was = false;
  await run({ sec: 39, main: () => ({}), before: (p) => { p.brain.state.sleepyAt = 0; p.brain.setMood('sleepy'); p.brain.state.moodEnd = 39; }, each: (f) => { if (f.t > 7) { lo = Math.min(lo, f.lid); hi = Math.max(hi, f.lid); const d = f.lid < 0.3; if (d && !was) drop++; was = d; } nod = f.o.nod.n; } });
  ok(lo < 0.25 && hi > 0.65 && hi < 0.95 && drop >= 1 && drop <= 4 && nod === 0, `眠い: まぶたがゆっくり上下し（いちばん開いて ${hi.toFixed(2)}）、こくっと落ちる（${drop} 回。いちばん閉じて ${lo.toFixed(2)}）`);
}
{
  const a = await stat({ sec: 300, main: talk, seed: 3 }), b = await stat({ sec: 300, main: talk, seed: 3 }), c = await stat({ sec: 300, main: talk, seed: 4 });
  ok(a.sig === b.sig && a.sig !== c.sig, '同じ種なら同じ動き、違う種なら違う動きになる');
  const F = [];
  for (const fps of [30, 60, 120]) { let nods = 0, m = 0; for (const seed of [1, 2, 3]) { const r = await stat({ sec: HALF_H, fps, main: talk, seed }); nods += r.nods.length / 90; m += r.share('main') / 3; } F.push([nods, m]); }
  const spread = (k) => Math.max(...F.map((f) => f[k])) / Math.min(...F.map((f) => f[k]));
  ok(spread(0) < 1.35 && spread(1) < 1.35, `1 秒 30・60・120 コマでも、同じ傾向になる（頷き 1 分に ${F.map((f) => f[0].toFixed(1)).join('・')} 回、メインを見る ${F.map((f) => f[1].toFixed(0)).join('・')}%）`);
}

// ---- 8. 離れた相方の動き
{
  const P = {}; for (const p of PARAMS) P[p.key] = p;
  ok(KEYS.length === 14 && KEYS.every((k) => P[k]), '離れた相方: 送る 14 個の名前が、js/presets.js の PARAMS にある');
  const val = (t) => KEYS.map((k) => (k === 'yaw' ? 25 * Math.sin(t / 700) : k === 'mouthOpen' ? 0.5 + 0.5 * Math.sin(t / 90) : P[k].def));
  // 1 秒 30 回・5% が抜ける・40〜90 ミリ秒のばらつき・時計は 1 時間ちがう。30 秒ぶんを 60 コマ/秒で動かす
  const rnd = (() => { let s = 7; return () => (s = (s * 16807) % 2147483647) / 2147483647; })();
  const R = createRemote(P), Q = [], CLOCK = 3600000;
  for (let t = 0; t < 30000; t += 33.3) if (rnd() > 0.05) Q.push({ at: t + 40 + 50 * rnd(), n: t + CLOCK, v: val(t) });
  Q.sort((a, b) => a.at - b.at);
  const out = []; let i = 0, w = 0;
  for (let t = 0; t < 33500; t += 1000 / 60) {
    while (i < Q.length && Q[i].at <= t) { R.push(Q[i].v, Q[i].n, t); i++; }
    w = R.step(1 / 60, t); out.push([t, R.now.yaw, w, R.now.mouthOpen]);
  }
  let best = [1e9, 0];
  for (let lag = 30; lag < 350; lag += 5) { let s = 0, c = 0; for (const [t, y] of out) if (t > 4000 && t < 29000) { s += (y - 25 * Math.sin((t - lag) / 700)) ** 2; c++; } s = Math.sqrt(s / c); if (s < best[0]) best = [s, lag]; }
  let jump = 0; for (let k = 1; k < out.length; k++) if (out[k][0] > 1000 && out[k][0] < 29500) jump = Math.max(jump, Math.abs(out[k][1] - out[k - 1][1]));
  ok(best[0] < 1 && best[1] < 200, `離れた相方: 5% が抜け、40〜90 ミリ秒ばらついても、もとの動きになる（顔の左右 ±25 度で、ずれ ${best[0].toFixed(2)} 度・遅れ ${best[1]} ミリ秒）`);
  ok(jump < 1.6, `離れた相方: 1 コマの跳びが小さい（いちばん大きくて ${jump.toFixed(2)} 度。もとの動きは 0.6 度）`);
  const near1 = out.find((o) => o[2] > 0.999), gone = out.filter((o) => o[0] > 30000 + LOST + 1000);
  ok(near1 && near1[0] < 1100 && gone.every((o) => o[2] === 0), '離れた相方: 届き始めて 1 秒ほどで入れ替わり、とだえると、自動の動きへ戻る');
  const X = createRemote(P); X.push(val(0), 0, 0);
  const bad = [null, [], [1, 2], KEYS.map(() => NaN), KEYS.map(() => '1'), KEYS.map(() => Infinity), { length: 14 }];
  ok(bad.every((b) => X.push(b, 50, 50) === false) && X.push(val(0), NaN, 50) === false && X.push(val(0), 0, 60) === false, '離れた相方: 数の違う物・数字でない物・古い時刻の物は、使わない');
  X.push(KEYS.map(() => 1e8), 100, 100); for (let t = 100; t < 900; t += 16) X.step(0.016, t);
  ok(KEYS.every((k) => X.now[k] <= P[k].max), '離れた相方: 範囲の外の数字は、上下限に収める');
}
{
  // サブの窓: 相方の動きで動き、とだえると自動へ戻る。眉・口・表情が残らない。知らない表情は使わない
  const P = {}; for (const p of PARAMS) P[p.key] = p;
  const target = {}, cur = {}; for (const p of PARAMS) target[p.key] = cur[p.key] = p.def;
  const { random } = setupRng({ num: () => 5, has: () => true, get: () => '5' }), ST = { mode: 'partner', exprName: '通常' }, body = { act: 0 };
  const lerp = (a, b, k) => a + (b - a) * k, clamp = (v, a, b) => Math.min(Math.max(v, a), b), TAU = Math.PI * 2, smoother = (a, b, x) => { const u = clamp((x - a) / (b - a), 0, 1); return u * u * u * (u * (6 * u - 15) + 10); };
  const eyeTune = new Proxy({}, { get: () => 1 }), USER = new Proxy({}, { get: () => 1 });
  const env = { EXPR, JS_V: '1', ST, TAU, USER, body, clamp, cur, eyeTune, lerp, model: {}, random, smoother, target, setExpr: (n) => { ST.exprName = n; } };
  const A = setupAuto(env), real = performance.now; let now = 0; performance.now = () => now;
  const { runPartner, partner } = await setupPartner(env, Object.assign(A, { P_OF: P }));
  const v = KEYS.map((k) => ({ yaw: -28, eyeR: 0.1, eyeL: 0.1, browY: 1, mouthOpen: 0.8, mouthWidth: 0.6 })[k] ?? P[k].def);
  let jump = 0, was = 0, mid = null;
  for (let f = 0; f < 60 * 14; f++) {
    now = f * 1000 / 60;
    if (now > 3000 && now < 8000 && f % 2 === 0) partner.setRemote({ t: 'gf', v, n: now + 500 });
    if (f === 200) { partner.setRemote({ t: 'ge', x: '__proto__' }); partner.setRemote({ t: 'ge', x: 'ない表情' }); }
    if (f === 260) partner.setRemote({ t: 'ge', x: '笑顔' });
    runPartner(now); target.eyeR = target.eyeL = 1; partner.mixEyes();
    if (f > 5) jump = Math.max(jump, Math.abs(cur.yaw - was)); was = cur.yaw;
    if (f === 250) mid = { early: ST.exprName }; if (f === 470) Object.assign(mid, { yaw: cur.yaw, eye: target.eyeR, brow: target.browY, mouth: target.mouthOpen, expr: ST.exprName });
  }
  performance.now = real;
  ok(mid.yaw < -27.9 && Math.abs(mid.eye - 0.1) < 0.01 && mid.brow > 0.99 && Math.abs(mid.mouth - 0.8) < 0.01 && mid.expr === '笑顔' && mid.early === '通常', 'サブの窓: 届いた顔の向き・まぶた・眉・口・表情になる。知らない表情は使わない');
  ok(ST.exprName === '通常' && target.browY === 0 && target.mouthOpen === 0 && target.mouthWidth === 1 && target.eyeR === 1 && Math.abs(cur.yaw) < 27, 'サブの窓: とだえると自動の動きと、もとの表情に戻る（眉と口が残らない）');
  ok(jump < 3, `サブの窓: 入れ替わりの跳びが、1 コマ 3 度以下（いちばん大きくて ${jump.toFixed(2)} 度）`);
}

console.log(fail ? `NG ${fail} 個（${n} 項目）` : `全部 ok（${n} 項目）`);
process.exit(fail ? 1 : 0);
