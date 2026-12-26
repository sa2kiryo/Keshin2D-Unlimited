// URL の指定の一覧（js/urlopts.js の URL_OPTS）と、エンジンの中で読んでいる名前の、つき合わせ。ブラウザは使わない（リファクタリング B1）。
//   node partsgen/tools/urlopts_check.mjs
// 1. エンジン（js/ の下の全部）が q.get・q.has・q.num・q.list で読む名前が、全部、表にあるか
// 2. 表の名前が、どこかで読まれているか（もう使わない名前が、表に残っていないか）
// 3. 表の名前が、顔・体の値・調整のつまみ・目の調整の名前（presets.js。URL で同じ名前を読む）と重ならないか
// 4. q.num・q.list の読み方が、前の「q.has(x) ? +q.get(x) : 初期値」と同じか
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { URL_OPTS, makeUrlOpts } from '../../js/urlopts.js';
import { PARAMS, TUNE, EYE_TUNE } from '../../js/presets.js';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
let fail = 0, n = 0;
const ok = (cond, msg) => { n++; if (!cond) { fail++; console.log('NG ' + msg); } else console.log('ok ' + msg); };

const files = [];
const walk = (d) => { for (const e of fs.readdirSync(d, { withFileTypes: true })) { const p = path.join(d, e.name); if (e.isDirectory()) walk(p); else if (e.name.endsWith('.js')) files.push(p); } };
walk(path.join(ROOT, 'js'));
const used = new Map();
let hdPrefix = false, hrPrefix = false;
for (const f of files) {
  if (path.basename(f) === 'urlopts.js') continue;
  const s = fs.readFileSync(f, 'utf8');
  for (const m of s.matchAll(/\bq\.(?:get|has|num|list)\('([A-Za-z0-9_]+)'\)/g)) {
    if (!used.has(m[1])) used.set(m[1], new Set());
    used.get(m[1]).add(path.relative(ROOT, f).replace(/\\/g, '/'));
  }
  if (/q\.(?:has|get)\('hd_' \+ k\)/.test(s)) hdPrefix = true;   // 帽子の丸みの hd_<名前>（rig.js）
  if (/q\.num\('hr_' \+ k\)/.test(s)) hrPrefix = true;   // 頭の丸みの hr_<名前>（rig.js）
}
const table = new Set(Object.keys(URL_OPTS));
const miss = [...used.keys()].filter((k) => !table.has(k));
ok(miss.length === 0, '読んでいる名前が、全部、表にある' + (miss.length ? '（無い: ' + miss.map((k) => k + ' ← ' + [...used.get(k)].join('・')).join(' / ') + '）' : '（' + used.size + ' 個）'));
const stale = [...table].filter((k) => !used.has(k) && !(hdPrefix && k.startsWith('hd_')) && !(hrPrefix && k.startsWith('hr_')));
ok(stale.length === 0, '表の名前が、全部、読まれている' + (stale.length ? '（読まれていない: ' + stale.join('・') + '）' : ''));
const presetKeys = new Set([...PARAMS, ...TUNE, ...EYE_TUNE].map((p) => p.key));
// 分かっている重なり（前から。動きは変えていない）: sway= は、髪の揺れを決まった量で止める（sway.js）と同時に、
// 調整のつまみ「髪の揺れやすさ」（TUNE の sway）にも入る。撮影の道具（regress.py・verify_model.py）は、この 2 つが一緒に効いた絵を撮っている
const KNOWN_DUP = new Set(['sway']);
const dup = [...table].filter((k) => presetKeys.has(k) && !KNOWN_DUP.has(k));
ok(dup.length === 0, '表の名前が、presets.js の名前と重ならない（分かっている重なり: ' + [...KNOWN_DUP].join('・') + '）' + (dup.length ? '（重なる: ' + dup.join('・') + '）' : ''));
const types = new Set(['num', 'str', 'flag', 'list', 'json']);
const badT = Object.entries(URL_OPTS).filter(([, v]) => !Array.isArray(v) || v.length !== 3 || !types.has(v[0]) || typeof v[2] !== 'string' || !v[2]);
ok(badT.length === 0, '表の書き方（[型, 初期値, 意味]）' + (badT.length ? '（' + badT.map(([k]) => k).join('・') + '）' : ''));

// 読み方
const old = (search, k, def) => { const p = new URLSearchParams(search); return p.has(k) ? +p.get(k) : def; };
for (const [search, k, def] of [['', 'fdA', 0.5], ['fdA=0.3', 'fdA', 0.5], ['fdA=', 'fdA', 0.5], ['fdA=x', 'fdA', 0.5], ['fdA=0', 'fdA', 0.5], ['sway=-0.2', 'sway', null]]) {
  const a = makeUrlOpts(search).num(k) ?? def, b = old(search, k, def);
  ok(Object.is(a, b), `q.num('${k}') ?? ${def}（?${search}）= ${a}`);
}
const u = makeUrlOpts('hideLayer=a,,b&pinLook=1,-2');
ok(JSON.stringify(u.list('hideLayer')?.filter(Boolean) ?? null) === '["a","b"]' && (makeUrlOpts('').list('hideLayer')?.filter(Boolean) ?? null) === null, "q.list('hideLayer')");
ok(JSON.stringify(u.list('pinLook')?.map(Number) ?? null) === '[1,-2]', "q.list('pinLook')");
ok(u.has('pinLook') && !u.has('x') && u.get('x') === null && u.get('pinLook') === '1,-2', 'q.has・q.get は URLSearchParams と同じ');

console.log(fail ? `NG ${fail} 個（${n} 項目）` : `全部 ok（${n} 項目）`);
process.exit(fail ? 1 : 0);
