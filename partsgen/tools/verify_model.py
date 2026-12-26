# -*- coding: utf-8 -*-
"""verify_model.py <キャラ名> <モデル名> <作業フォルダ> [--full] [--strict] [--only 1,2,3]   （pipeline.py verify <キャラ名> [モデル名] から呼ぶ）

新しいモデルが「動かしたときに破綻しないか」を、決まった順に、まとめて確かめる（止まる所 2 の前の、必ず通る確かめ）。
モデルも char.json も、何も変えない（読むだけ）。結果は <作業フォルダ>/_verify/（モデル名が違えば _verify_<モデル名>/）。

  1 止めた絵と数字（Chrome なし・数秒）
      基準画像との照らし合わせ（base_calib.py。作業フォルダに基準画像があるときだけ）・顔の輪郭と目鼻口の左右のずれ・
      輪郭ベースの肌の中の暗いしみ・髪のレイヤーの、まっすぐ切れた端・全身のモデルの体の動き（tune.bodyTurn・legSway）・
      前髪を揺らしたときの備え（前髪の影が房ごとに分かれているか・前の土台を削ったか。bang_shadow の split・hair_base_trim）・
      頭を丸く動かす設定（headRound）の入れ忘れと、頭のふちのへこみ（ref/headrim.py）
  2 15 の姿勢で、目と眉が輪郭からはみ出さないか（probe.mjs を 1 回・ref/eyeedge.py）
      左右 −30・−15・0・15・30 × 上下 25・0・−25。両目の、白目・上まつげ・下まつげ・目尻の線・眉
  3 破綻を見つけるための、拡大のシート 6 枚（regress.py shoot を 1 回。1 コマ 800 画素）
      01 顔 9 方向（髪あり）・02 顔 9 方向（髪なし。いちばん大事）・03 斜め下と横の表情・04 視線・まばたき・口・組み合わせ・片目のまばたきの拡大（目頭の折れ）・05 頭・首・全身・
      06 髪を左右に揺らす（おでこの拡大と頭の全体。揺らしたとき、前の土台が見えた所を赤、前髪の影を青で塗ったコマ。髪の色のすじ・はなれた影を見る）
  4 （--full）動きの段（seqshoot.py: まばたき・口の開き・左右の向き）・揺れ物の揺れ（livecap.mjs --probe → physstat.py）・画面の操作（uicheck.mjs）
  5 まとめ: report.txt・report.json（FIX・WARN・OK と、直し方の候補、見るシートのパス）

  判定: FIX（直す）・WARN（見て決める）・OK。--strict: FIX があれば終了コード 1。
  Chrome を使う段は、1 つずつ順に走らせる（2 つ同時に起動しない）。

シートは、AI が見落とす（縮小の一覧では、目尻のはみ出しが見えない）ので、1 コマ 800 画素以上で、6 枚とも見る。最後は、利用者に動かしてもらう。
"""
import sys, os, json, re, argparse, subprocess, shutil, time

import numpy as np, cv2
from PIL import Image

sys.stdout.reconfigure(encoding="utf-8"); sys.stderr.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
PY = [sys.executable, "-I"]
sys.path.insert(0, os.path.join(HERE, "ref"))
sys.path.insert(0, HERE)
from pathlib import Path
import creation_checks as checks
import eyeedge
import headrim

# しきい値（モデルの座標の画素）。usagi・akuma が FIX にならず、kuro（直す前）が FIX・WARN になるように決めた
CENTER_WARN, CENTER_FIX = 8.0, 12.0          # 顔の輪郭のまん中と、目鼻口のまん中のずれ
SPOT_DARK, SPOT_AREA = 30.0, 120             # 輪郭ベースの肌の中の暗いしみ: 肌の明るさの中央値より、この値だけ暗い・この画素数より大きい塊
SPOT_BAND = (10, 90)                         # 輪郭の線から内側の、この幅の帯だけを見る（輪郭の線そのものは暗い）
CUT_RUN = 30                                 # 髪のレイヤーの、輪郭線の無い端: 2 × この長さの区間ごとに、まっすぐ（ずれ 1.5 画素まで）かを見る
CUT_LEN, CUT_DEV = 120, 3.0                  # その続いた区間が、この長さ以上で、全体がまっすぐ（区間の両端を結ぶ線から、この画素まで）なら、切れた端
JERK = 2.0                                   # 動きの段（seqshoot.py の段の強さ）
PEAKS, SETTLE = 5, 1.2                       # 揺れ物: 一気に向きを変えたあとの山の数・止まるまでの秒

EXPRS3 = ["通常", "照れ", "困り", "怒り", "にやり", "ぐるぐる", "ハート", "ウインク"]   # 閉じた目は、シート 04（eyeR=0・eyeL=0）で見る
HALO_G, HALO_MIN = 0.03, 30                  # パーツのふち（半透明）の緑かぶり: ふちの画素のこの割合より多く・この画素数より多ければ WARN（3 体とも 0）
HOLE_MIN = 25                                # 肌・胴・髪の土台のパーツの、内側の透明な穴（この画素数より大きい塊）
HOLE_LAYERS = ("輪郭ベース", "首", "胴", "頭頂ベース", "後頭部")   # 穴があってはならないパーツ（髪の房・鎖・アイラインの輪は、穴があってよい）


def exprs3(M):
    """シート 03 で撮る表情: EXPRS3 のうち、モデルが出す表情（expr。ウインクは片目だけ閉じる形を見るので、いつも）と、
    モデルが出すのに EXPRS3 に無い表情（クール系の 微笑・笑い・ジト目・蔑む・闇 など。閉じ目は、シート 04 で見る）"""
    shown = list((M.get("expr") or {}).keys())
    if not shown:
        return list(EXPRS3)
    return [e for e in EXPRS3 if e in ("通常", "ウインク") or e in shown] + [e for e in shown if e not in EXPRS3 and e != "閉じ目"]


class Report:
    def __init__(self):
        self.items = []

    def add(self, phase, level, key, msg, hint=""):
        self.items.append({"phase": phase, "level": level, "key": key, "msg": msg, "hint": hint})
        print("  %-4s %s%s" % (level, msg, ("\n       → " + hint) if hint and level != "OK" else ""))

    def count(self, lv):
        return sum(1 for i in self.items if i["level"] == lv)


def run(cmd, timeout=None, cwd=ROOT):
    p = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    return p.returncode, p.stdout


def hair_cuts(M, mdir, out=None):
    """髪のレイヤー（前髪・横髪）の外形のうち、まっすぐで、輪郭線（暗い線）の無い区間を探す。
    描かせた髪の層の box で切れた所・ほかの層に合わせて切った所は、輪郭線が無く、まっすぐになる（kuro の 前髪右 の、つむじ側の端。
    下を向くと、頭頂ベースの上に、切ったような直線が見えた）。ふつうの毛先・房のふちには、輪郭線がある。
    返す物: [(レイヤー名, x0, y0, x1, y1, 長さ)]（モデルの座標）"""
    W = 2 * CUT_RUN
    found, vis = [], []
    cache = {}

    def alpha_of(L):
        if L["src"] not in cache:
            p = os.path.join(mdir, "parts", L["src"])
            cache[L["src"]] = np.asarray(Image.open(p).convert("RGBA"))[..., 3] if os.path.isfile(p) else None
        return cache[L["src"]]

    def covered(li, x, y):
        """止めた絵で、点 (x, y)（モデルの座標）が、このレイヤーより上の髪のレイヤーに隠れているか"""
        for L in M["layers"][li + 1:]:
            if L.get("hidden") or str(L.get("path", "")).startswith(("表情", "頭/顔")) or not (L["x"] <= x < L["x"] + L["w"] and L["y"] <= y < L["y"] + L["h"]):
                continue
            A = alpha_of(L)
            if A is not None and A[int(y - L["y"]), int(x - L["x"])] > 128:
                return True
        return False
    for li, l in enumerate(M["layers"]):
        if not re.match(r"^(前髪|横髪)", l["name"]) or "影" in l["name"] or not os.path.isfile(os.path.join(mdir, "parts", l["src"])):
            continue
        im = np.asarray(Image.open(os.path.join(mdir, "parts", l["src"])).convert("RGBA")).astype(np.float32)
        a = (im[..., 3] > 128).astype(np.uint8)
        if a.shape[0] < W or a.shape[1] < 8:
            continue
        lum = im[..., :3] @ np.array([0.299, 0.587, 0.114], np.float32)
        H_, W_ = a.shape
        cs, _ = cv2.findContours(a, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        hit = np.zeros(a.shape, np.uint8)
        for c in cs:
            c = c[:, 0, :].astype(np.float32)
            n = len(c)
            if n < W * 2:
                continue
            flag = np.zeros(n, bool)
            for s in range(0, n, 8):
                idx = [(s + k) % n for k in range(W)]
                P = c[idx]
                d = P[-1] - P[0]
                ln = float(np.hypot(*d))
                if ln < 0.9 * W:
                    continue
                t = d / ln
                nrm = np.array([-t[1], t[0]], np.float32)
                dev = np.abs((P - P[0]) @ nrm)
                if dev.max() > 1.5:
                    continue
                mid = P[len(P) // 2]
                inside = nrm if a[int(np.clip(mid[1] + nrm[1] * 6, 0, H_ - 1)), int(np.clip(mid[0] + nrm[0] * 6, 0, W_ - 1))] else -nrm

                def samp(k0, k1, f):
                    v = []
                    for p in P[::3]:
                        w = [lum[y, x] for k in range(k0, k1 + 1) for x, y in [(int(round(p[0] + inside[0] * k)), int(round(p[1] + inside[1] * k)))]
                             if 0 <= x < W_ and 0 <= y < H_ and im[y, x, 3] > 200]
                        if w:
                            v.append(f(w))
                    return float(np.median(v)) if v else None
                e, i = samp(0, 5, min), samp(12, 18, np.mean)       # ふちのいちばん暗い所 と、内側の色
                # 輪郭線がある（ふちが暗い）。暗い髪は、輪郭線と塗りの差が小さい（kuro の黒い前髪: ふち 27・内側 41）ので、
                # 内側の明るさの 1/4（6〜15）だけ暗ければ、輪郭線とみなす。切れた端は、塗りの色がふちまで続く（差がほぼ 0）
                if e is None or i is None or e < i - min(15.0, max(6.0, 0.25 * i)):
                    continue
                flag[idx] = True
            # 続いた区間ごとに
            k = 0
            while k < n:
                if not flag[k]:
                    k += 1; continue
                j = k
                while j + 1 < n and flag[j + 1]:
                    j += 1
                # 止めた絵で、上の髪に半分以上隠れている区間は、外す（房の重なりの下の、もとから線の無い ふち）
                seg = c[k:j + 1]
                vis_n = sum(1 for q in seg[::4] if not covered(li, l["x"] + q[0], l["y"] + q[1]))
                dd = seg[-1] - seg[0]
                ll = float(np.hypot(*dd)) or 1.0
                straight = float(np.abs((seg - seg[0]) @ np.array([-dd[1] / ll, dd[0] / ll], np.float32)).max()) <= CUT_DEV   # 区間の全体が、まっすぐ（ゆるい弧は外す）
                if j - k + 1 >= CUT_LEN and straight and vis_n >= 0.5 * len(seg[::4]):
                    p0, p1 = c[k], c[j]
                    found.append((l["name"], l["x"] + int(p0[0]), l["y"] + int(p0[1]), l["x"] + int(p1[0]), l["y"] + int(p1[1]), j - k + 1))
                    for q in c[k:j + 1]:
                        cv2.circle(hit, (int(q[0]), int(q[1])), 3, 1, -1)
                k = j + 1
        if hit.any() and out:
            v = np.clip(im[..., :3] * (im[..., 3:4] / 255) + 120 * (1 - im[..., 3:4] / 255), 0, 255).astype(np.uint8)
            v[hit > 0] = (255, 0, 0)
            vis.append(v)
    if vis and out:
        h = max(v.shape[0] for v in vis)
        Image.fromarray(np.hstack([np.pad(v, ((0, h - v.shape[0]), (0, 8), (0, 0)), constant_values=255) for v in vis])).save(os.path.join(out, "hair_cut.png"))
    found.sort(key=lambda f: -f[5])
    return found


# ---------------------------------------------------------------- 1 止めた絵と数字
def phase1(o, M, mdir, R, out):
    print("\n== 1 止めた絵と数字")
    raw = checks.load(Path(ROOT) / "partsgen/chars" / o.char / "char.json")
    import part_checks
    part_checks.inspect(M, mdir, out, R)
    for reason in checks.structure(raw, M, mdir):
        R.add(1, "FIX", "creation", reason, "制作条件と実際のレイヤーを照合")
    jobs = (raw.get("extras") or {}).get("jobs") or {}
    full_ref = "00f" in (raw.get("job_inputs") or {}) or any((j.get("ref") or {}).get("from") == "00f_full" for j in jobs.values())
    if "creation" not in raw and not M.get("bodyPivot") and (full_ref or any(
            (Path(o.work) / f).is_file() for f in ("00f_full.png", "_full_fit.json"))):
        R.add(1, "WARN", "scope", "全身資料がありますが体の支点がありません。段階6aを確認")
    erase = (raw.get("key_eye_clean") or {}).get("erase") or []
    keys = {v["key"] for v in erase if isinstance(v, dict) and v.get("key")}
    if len(keys) >= 5:
        R.add(1, "WARN", "erase", f"目の消去 {len(keys)} キー・{len(erase)} 件", "_eyec_ref.png の鼻側と eyec_ref_shift を確認")
    # 1a 基準画像との照らし合わせ
    if o.work and os.path.isfile(os.path.join(o.work, "00_base.png")) and os.path.isdir(os.path.join(ROOT, "partsgen", "chars", o.char)):
        rc, txt = run(PY + [os.path.join(HERE, "base_calib.py"), o.char, o.model, o.work], timeout=600)
        open(os.path.join(out, "calib.txt"), "w", encoding="utf-8", newline="\n").write(txt)
        m = re.search(r"FIX (\d+)・WARN (\d+)", txt)
        nf, nw = (int(m.group(1)), int(m.group(2))) if m else (None, None)
        lines = [l.strip() for l in txt.splitlines() if l.startswith(("[FIX", "[WARN"))]
        if nf is None:
            R.add(1, "FIX", "calib", "基準画像との照らし合わせ（base_calib.py）が、最後まで走らなかった（%s）" % os.path.join(out, "calib.txt"), "PY calib を単独で走らせて、出力を見る")
        elif nf:
            R.add(1, "FIX", "calib", "基準画像との照らし合わせ: FIX %d・WARN %d（%s）" % (nf, nw, "／".join(lines[:4])), "PY calib の直し方の候補を見る（_verify/calib.txt）")
        elif nw:
            R.add(1, "WARN", "calib", "基準画像との照らし合わせ: WARN %d（%s）" % (nw, "／".join(lines[:4])), "_verify/calib.txt を見て決める")
        else:
            R.add(1, "OK", "calib", "基準画像との照らし合わせ: 全部 OK")
    else:
        R.add(1, "OK", "calib", "基準画像との照らし合わせ: 作業フォルダに基準画像が無いので、しない")
    C = M["curves"]
    by = {l["name"]: l for l in M["layers"]}
    # 1b 顔の輪郭のまん中と、目鼻口のまん中
    fcx = C["face"].get("cx")
    if fcx is not None:
        mids = {"両目": (C["eyeR"]["iris"][0] + C["eyeL"]["iris"][0]) / 2.0}
        if "mouth" in C:
            mids["口"] = (C["mouth"]["xa"] + C["mouth"]["xb"]) / 2.0
        if "鼻" in by:
            mids["鼻"] = by["鼻"]["x"] + by["鼻"]["w"] / 2.0
        d = float(np.median(list(mids.values()))) - fcx
        txt = "顔の輪郭のまん中 %.1f・目鼻口のまん中 %.1f（%+.1f。%s）" % (fcx, fcx + d, d, "・".join("%s %.1f" % kv for kv in mids.items()))
        if abs(d) > CENTER_FIX:
            R.add(1, "FIX", "center", txt, '"head_fit_jaw": true（char.json）で、描かせた頭を、あごのまん中に合わせる')
        elif abs(d) > CENTER_WARN:
            R.add(1, "WARN", "center", txt, '横を向いたとき、奥の目と輪郭の余裕が左右で違う。"head_fit_jaw": true を試し、PY calib の 9 で、差が ±5 以内か見る')
        else:
            R.add(1, "OK", "center", txt)
    # 1c 輪郭ベースの肌の中の暗いしみ
    L = by.get("輪郭ベース")
    if L and os.path.isfile(os.path.join(mdir, "parts", L["src"])):
        im = np.asarray(Image.open(os.path.join(mdir, "parts", L["src"])).convert("RGBA")).astype(np.float32)
        a = im[..., 3] > 240
        lum = im[..., :3] @ np.array([0.299, 0.587, 0.114], np.float32)
        dist = cv2.distanceTransform(a.astype(np.uint8), cv2.DIST_L2, 5)
        skin = a & (dist > SPOT_BAND[0] + 5)
        med = float(np.median(lum[skin])) if skin.any() else 255.0
        band = a & (dist >= SPOT_BAND[0]) & (dist <= SPOT_BAND[1])
        dark = (band & (lum < med - SPOT_DARK)).astype(np.uint8)
        n, lab, st, cen = cv2.connectedComponentsWithStats(dark, 8)
        blobs = [(int(st[i, cv2.CC_STAT_AREA]), L["x"] + int(cen[i][0]), L["y"] + int(cen[i][1]), float(np.min(lum[lab == i]))) for i in range(1, n) if st[i, cv2.CC_STAT_AREA] >= SPOT_AREA]
        blobs.sort(reverse=True)
        if blobs:
            vis = np.clip(im[..., :3] * (im[..., 3:4] / 255) + 90 * (1 - im[..., 3:4] / 255), 0, 255).astype(np.uint8)
            vis[np.isin(lab, [i for i in range(1, n) if st[i, cv2.CC_STAT_AREA] >= SPOT_AREA])] = (255, 0, 0)
            Image.fromarray(vis).save(os.path.join(out, "spots.png"))
            R.add(1, "WARN", "spots", "輪郭ベース（%s）の肌の中に、暗いしみ %d 個（大きい順: %s。肌の明るさの中央値 %.0f）" % (
                L["src"], len(blobs), "・".join("%d 画素 (%d, %d)" % b[:3] for b in blobs[:4]), med),
                  "髪がずれると、ほおに、あざのように見える。_verify/spots.png（赤）と、シート 02（髪なし）で見る。36_head を直すか、layer_ops の layer_inpaint で消す")
        else:
            R.add(1, "OK", "spots", "輪郭ベースの肌の中に、暗いしみは無い")
    # 1d 髪のレイヤーの、まっすぐ切れた端（輪郭線の無い、まっすぐな端）
    cuts = hair_cuts(M, mdir, out)
    if cuts:
        R.add(1, "WARN", "hair_cut", "髪のレイヤーに、輪郭線の無い、まっすぐな端: %s" % "・".join("%s の (%d, %d)〜(%d, %d) %d 画素" % c for c in cuts[:5]),
              "下の髪（頭頂ベースなど）の上で、切ったような直線に見える。_verify/hair_cut.png（赤）と、シート 01（下・斜め下）で見る。"
              "髪の層の box・guide_poly を広げて描き直すか、上の髪の重なりで隠れるかを確かめる")
    else:
        R.add(1, "OK", "hair_cut", "髪のレイヤー（前髪・横髪）に、輪郭線の無い、まっすぐな端は無い")
    # 1e 全身のモデルの体の動き
    T = M.get("tune") or {}
    full = isinstance(M.get("bodyPivot"), (int, float)) and (M.get("legIK") or (M.get("yMax") or 0) > M["bodyPivot"] + 600)
    if full:
        miss = [k for k in ("bodyTurn", "legSway") if not T.get(k)]
        if miss:
            R.add(1, "WARN", "body_tune", "全身のモデルなのに、tune の %s が 0（書いていない）" % "・".join(miss),
                  "意図していなければ、char.json の tune に \"bodyTurn\": 1, \"legSway\": 1（usagi・akuma と同じ）。全身の 9 方向と livecap で見る")
        else:
            R.add(1, "OK", "body_tune", "全身のモデルの体の動き（bodyTurn %s・legSway %s）" % (T.get("bodyTurn"), T.get("legSway")))
    # 1f 前髪を揺らしたときの備え（房の髪のモデルだけ）。前髪の影が 1 枚だと、房とずれて、房のすき間・毛先の先の肌に、影だけが出る。
    #    前の土台を削っていないと、房がずれたとき、房の下の土台が、おでこの上の、髪の色のすじに見える（kuro。揺れを 1.5 倍にして目立った）
    if M.get("hairClumps"):
        one = [l["name"] for l in M["layers"] if l["path"] == "頭/顔/輪郭/前髪影" and not l["name"].startswith("前髪影_")]
        ch = None
        cp = os.path.join(ROOT, "partsgen", "chars", o.char, "char.json")
        if os.path.isfile(cp):
            sys.path.insert(0, HERE)
            import charfmt
            ch = charfmt.with_defaults(json.load(open(cp, encoding="utf-8")))
        bad = []
        if one:
            bad.append("前髪の影が 1 枚（%s）。房とずれて、肌に影だけが出る" % "・".join(one))
        if ch is not None and not isinstance(ch.get("hair_base_trim"), dict):
            bad.append("hair_base_trim が無い。房の下の土台が、揺れたとき、髪の色のすじに見える")
        if bad:
            R.add(1, "WARN", "hair_sway", "前髪を揺らしたときの備え: " + "／".join(bad),
                  'char.json の "bang_shadow": {"split": true}・"hair_base_trim": {"keep": 0.25, "fade": 0.45, "reach": 0.12, "soft": 0.03}（format 2 の初期値。null・false と書いていないか）。シート 06 で見る')
        else:
            R.add(1, "OK", "hair_sway", "前髪を揺らしたときの備え（前髪の影は房ごと%s）" % ("・前の土台を削った" if ch is not None else ""))

    # 1h 頭を丸く立体に動かす設定（headRound）の入れ忘れと、頭のふち（土台と横の髪のつなぎ目）が丸く動くか（ref/headrim.py。Chrome なし）
    for it in headrim.check(M, mdir, os.path.join(o.work, "model_out.log") if o.work else None):
        R.add(1, *it)

    # 1g パーツ単体: ふちの緑かぶり（クロマキーの抜き残し）・肌と胴と髪の土台の、内側の穴・目のキーの、下まつげと二重の線
    halo, holes = [], []
    for l in M["layers"]:
        p = os.path.join(mdir, "parts", l["src"])
        if not os.path.isfile(p):
            continue
        im = np.asarray(Image.open(p).convert("RGBA")).astype(np.int16)
        a = im[..., 3]
        edge = (a > 10) & (a < 245)
        g = int((edge & (im[..., 1] > im[..., 0] + 50) & (im[..., 1] > im[..., 2] + 50)).sum())
        if g >= HALO_MIN and g > HALO_G * max(1, int(edge.sum())):
            halo.append("%s %d 画素" % (l["name"], g))
        if l["name"] in HOLE_LAYERS:
            tr = (a <= 128).astype(np.uint8)
            n, lab, st, _ = cv2.connectedComponentsWithStats(tr, 4)
            border = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])).tolist())
            hs = sorted((int(st[i, cv2.CC_STAT_AREA]) for i in range(1, n) if i not in border and st[i, cv2.CC_STAT_AREA] >= HOLE_MIN), reverse=True)
            if hs:
                holes.append("%s %d 個（%s 画素）" % (l["name"], len(hs), "・".join(map(str, hs[:3]))))
    if halo:
        R.add(1, "WARN", "halo", "パーツのふちに、緑かぶり（クロマキーの抜き残し）: " + "・".join(halo[:6]),
              "そのパーツのもとの絵を、緑の背景に重ねて見る（PY audit）。取り込みで抜いた絵なら --bg を指定して取り込み直す。layer_ops の色の処理で消してもよい")
    else:
        R.add(1, "OK", "halo", "パーツのふちに、緑かぶりは無い")
    if holes:
        R.add(1, "WARN", "holes", "肌・胴・髪の土台のパーツに、内側の穴: " + "・".join(holes),
              "PY audit の絵で、穴の場所を見る。描かせた絵の抜けなら描き直すか、layer_ops の layer_inpaint で埋める")
    else:
        R.add(1, "OK", "holes", "肌・胴・髪の土台のパーツに、内側の穴は無い（%s）" % "・".join(n for n in HOLE_LAYERS if n in by))
    if any(n.startswith("目キー_") for n in by):
        miss = [n for n in ("目キー_underR", "目キー_creaseR") if n not in by]
        if miss:
            R.add(1, "WARN", "eye_key_parts", "目のキーに %s が無い（下まつげ・二重の線が、まばたきで動かない）" % "・".join(miss),
                  "作業フォルダの key/ に eye_under.png・eye_crease.png があるか見る。無ければ PY key をやり直す（二重の線は、o50・o70・smileNarrow・o20 のどれかのコマから取る）")
        else:
            R.add(1, "OK", "eye_key_parts", "目のキーの、下まつげと二重の線（%s から）" % (M.get("keyEyeCrease") or "?"))


# ---------------------------------------------------------------- 2 15 の姿勢で目と眉
def phase2(o, M, mdir, R, out):
    print("\n== 2 15 の姿勢で、目と眉が輪郭からはみ出さないか")
    qs = ["yaw=%d&pitch=%d&pgrid=1" % (y, p) for p in (25, 0, -25) for y in (-30, -15, 0, 15, 30)]
    t0 = time.time()
    rc, txt = run(["node", os.path.join(HERE, "ref", "probe.mjs"), o.model] + qs, timeout=900)
    pj = os.path.join(out, "probe.jsonl")
    rows = []
    for l in txt.splitlines():
        if l.startswith("{"):
            rows.append(json.loads(l))
    with open(pj, "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    if not rows:
        R.add(2, "FIX", "probe", "probe.mjs が動かなかった: " + txt.strip()[-300:], "Chrome・Node.js を確かめる（PY check）")
        return None
    res = eyeedge.analyze(rows, mdir)
    json.dump(res, open(os.path.join(out, "eyeedge.json"), "w", encoding="utf-8", newline="\n"), ensure_ascii=False, indent=1)
    import io, contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        eyeedge.show(res)
    open(os.path.join(out, "eyeedge.txt"), "w", encoding="utf-8", newline="\n").write(buf.getvalue())
    print("  （15 姿勢 %.0f 秒。表: %s）" % (time.time() - t0, os.path.join(out, "eyeedge.txt")))
    for f in res["findings"]:
        R.add(2, f["level"], f["key"], f["msg"], f["hint"])
    worst = {}
    for p in res["poses"]:
        if p.get("error"):
            continue
        for k in ("R", "L"):
            for part, v in p[k].items():
                if part not in worst or v < worst[part][0]:
                    worst[part] = (v, p["q"].replace("&pgrid=1", ""), k)
    if not res["findings"]:
        R.add(2, "OK", "eyeedge", "目と眉は、15 の姿勢のどれでも、直す所なし（輪郭で切られる物は、外へ出ない）")
    res["worst"] = worst
    return res


# ---------------------------------------------------------------- 3 拡大のシート 6 枚
def phase3(o, M, R, out):
    print("\n== 3 破綻を見つけるための、拡大のシート 6 枚")
    C = M["curves"]
    fcx = C["face"].get("cx", 1500)
    ey = (C["eyeR"]["iris"][1] + C["eyeL"]["iris"][1]) / 2.0
    chin = C["face"]["y0"] + len(C["face"]["R"])
    my = float(np.mean(C["mouth"]["Y"])) if "mouth" in C else ey + 230
    F = "zoom=2.0&cx=%d&cy=%d" % (fcx, ey + 40)
    F0 = "zoom=2.2&cx=%d&cy=%d" % (fcx, ey + 60)
    P = []
    if getattr(o, "style_review", False):
        import style_checks
        P.append(("style_front", style_checks.pose(M)))
    # 名前の数字は、並べる順（上から 上・正面・下、左から 左・正面・右）
    for i, (pn, p) in enumerate((("up", 25), ("mid", 0), ("down", -25))):
        for j, (yn, y) in enumerate((("L", -30), ("C", 0), ("R", 30))):
            P.append(("s1_%d%d_%s%s" % (i + 1, j + 1, pn, yn), "hair=1&%s&yaw=%d&pitch=%d" % (F, y, p)))
            P.append(("s2_%d%d_%s%s" % (i + 1, j + 1, pn, yn), "hair=0&%s&yaw=%d&pitch=%d" % (F0, y, p)))
    for i, e in enumerate(exprs3(M)):     # 表情ごとに 2 コマ（右下・左）。名前は英数字（シートの文字が □ にならない）
        P.append(("s3_%02da_e%d_downR" % (i, i), "hair=1&%s&yaw=30&pitch=-25&exp=%s" % (F, e)))
        P.append(("s3_%02db_e%d_L" % (i, i), "hair=1&%s&yaw=-30&exp=%s" % (F, e)))
    E4 = "zoom=2.6&cx=%d&cy=%d" % (fcx, ey + 60)
    for k4, (n, q) in enumerate((("gl", "gazeX=-1"), ("gr", "gazeX=1"), ("gu", "gazeY=1"), ("gd", "gazeY=-1"), ("b5", "eyeR=0.5&eyeL=0.5"), ("b2", "eyeR=0.2&eyeL=0.2"),
                 ("b0", "eyeR=0&eyeL=0"), ("mo", "mouthOpen=1"), ("mxa", "yaw=-28&roll=7&gazeX=-0.8&gazeY=0.8"), ("mxb", "yaw=28&pitch=-20&roll=-7&gazeX=0.8&gazeY=-0.8"),
                 ("mxc", "yaw=28&roll=-7&gazeX=0.8&gazeY=0.8"), ("mxd", "yaw=-28&pitch=20&roll=7&gazeX=0.8&gazeY=0.3"))):
        P.append(("s4_%02d_%s" % (k4, n), "hair=1&%s&%s" % (E4, q)))
    # 片目（R = 画面左）のまばたきの途中を、髪なしで大きく。目頭のまつげの折れ（開いた目の帯が目頭だけ細いと、半目で「カクッ」と折れる。kuro）は、
    # 2.6 倍の両目のコマでは小さくて見落とす。開き 1・0.7・0.5・0.3。まん中は、瞳から、目頭の側（顔のまん中の側）へ 1/4 寄せる
    ixR = C["eyeR"]["iris"][0]; E5 = "zoom=5.5&cx=%d&cy=%d" % (ixR + 0.25 * (fcx - ixR), C["eyeR"]["iris"][1])
    for k5, v in enumerate((1.0, 0.7, 0.5, 0.3)):
        P.append(("s4_%02d_k%02d" % (12 + k5, round(v * 10)), "hair=0&%s&eyeR=%.1f&eyeL=%.1f" % (E5, v, v)))
    H = "zoom=1.0&cx=%d&cy=%d" % (fcx, ey + 120)
    for n, q in (("a", "yaw=0"), ("b", "yaw=-30"), ("c", "yaw=30"), ("d", "pitch=25"), ("e", "pitch=-25"), ("f", "roll=25")):
        P.append(("s5_h%s" % n, "hair=1&%s&%s" % (H, q)))
    NK = "zoom=3.4&cx=%d&cy=%d" % (fcx, chin + 120)
    for n, q in (("a", "hair=0&yaw=0"), ("b", "hair=0&yaw=30"), ("c", "hair=1&yaw=-30"), ("d", "hair=1&pitch=25"), ("e", "hair=1&roll=25"), ("f", "hair=1&roll=-25")):
        P.append(("s5_n%s" % n, "%s&%s" % (NK, q)))       # e・f: 首をかしげたとき、首の付け根・えりから、首がはみ出さないか
    full = isinstance(M.get("bodyPivot"), (int, float)) and (M.get("yMax") or 0) > M["bodyPivot"] + 600
    if full:
        yM = M.get("yMax") or 6000
        B = "zoom=%.2f&cx=%d&cy=%d" % (0.3 * 7000.0 / max(yM, 3000), fcx, yM / 2 - 150)
        for n, q in (("a", "yaw=0"), ("b", "yaw=-30"), ("c", "yaw=30"), ("d", "pitch=25"), ("e", "pitch=-25"), ("f", "yaw=-30&pitch=-25")):
            P.append(("s5_f%s" % n, "hair=1&%s&%s" % (B, q)))
    # 06 髪を左右に揺らす（sway= で、髪の振れ角を止めて撮る）。x6_ は、色付けのための、下地・影を描かない絵（シートには入れない）
    cl = M.get("hairClumps") or {}
    base = [l["name"] for l in M["layers"] if l["path"] == "頭/前髪" and l["name"] not in cl]
    shad = [l["name"] for l in M["layers"] if l["path"] == "頭/顔/輪郭/前髪影"]
    FH = "zoom=2.0&cx=%d&cy=%d&eyeR=1&eyeL=1&gazeX=0&gazeY=0" % (fcx, ey - 40)   # 目は開けて正面（色付けの 2 枚の差に、まばたき・視線が入らないように）
    SW = (("m", -0.12), ("z", 0.0), ("p", 0.12))
    for k6, (sn, sv) in enumerate(SW):
        P.append(("s6_0%d_fore_%s" % (k6, sn), "hair=1&%s&sway=%g" % (FH, sv)))
        P.append(("s6_1%d_head_%s" % (k6, sn), "hair=1&%s&sway=%g" % (H, sv)))
    P.append(("s6_20_foreYL_p", "hair=1&%s&yaw=-30&sway=0.12" % FH))
    P.append(("s6_21_foreYR_m", "hair=1&%s&yaw=30&sway=-0.12" % FH))
    for sn, sv in (("m", -0.12), ("z", 0.0), ("p", 0.12)):
        if base:
            P.append(("x6_nb_%s" % sn, "hair=1&%s&sway=%g&hideLayer=%s" % (FH, sv, ",".join(base))))
        if shad:
            P.append(("x6_ns_%s" % sn, "hair=1&%s&sway=%g&hideLayer=%s" % (FH, sv, ",".join(shad))))
    P = [(n, q + "&sim=4") for n, q in P]
    sd = os.path.join(out, "shots")
    if os.path.isdir(sd):
        shutil.rmtree(sd)
    t0 = time.time()
    rc, txt = run(PY + [os.path.join(HERE, "regress.py"), "shoot", o.model, sd, "--poses", ";".join("%s=%s" % nq for nq in P)], timeout=1800)
    last = [l for l in txt.splitlines() if l.startswith("done")]
    print("  " + (last[-1] if last else txt.strip()[-300:]))
    # 06 の色付け: 揺らした絵で、前の土台が「揺らして新しく見えてきた所」を赤、前髪の影が見えている所を青で塗る（描いた絵と、描かない絵の差）。
    # 止まっているときから見えている土台（頭のてっぺんの外まわり・房のすき間）は、赤にしない（細切れの赤が、ちぎれて見えた）
    rest_b = None
    fz, fzb = os.path.join(sd, "s6_01_fore_z.png"), os.path.join(sd, "x6_nb_z.png")
    if os.path.isfile(fz) and os.path.isfile(fzb):
        Z = np.asarray(Image.open(fz).convert("RGB"), np.float32); ZB = np.asarray(Image.open(fzb).convert("RGB"), np.float32)
        if Z.shape == ZB.shape:
            rest_b = cv2.dilate((np.abs(Z - ZB).max(-1) > 16).astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    for k6, sn in ((2, "m"), (3, "p")):
        fa = os.path.join(sd, "s6_0%d_fore_%s.png" % (0 if sn == "m" else 2, sn))
        if not os.path.isfile(fa):
            continue
        A = np.asarray(Image.open(fa).convert("RGB"), np.float32)
        O = A * 0.55 + 255 * 0.45
        for pre, thr, col in (("nb", 16, (230, 30, 30)), ("ns", 6, (40, 80, 240))):
            fb = os.path.join(sd, "x6_%s_%s.png" % (pre, sn))
            if os.path.isfile(fb):
                B = np.asarray(Image.open(fb).convert("RGB"), np.float32)
                if B.shape == A.shape:
                    mk = np.abs(A - B).max(-1) > thr
                    if pre == "nb" and rest_b is not None and rest_b.shape == mk.shape:
                        mk &= ~rest_b
                    O[mk] = col
        Image.fromarray(np.clip(O, 0, 255).astype(np.uint8)).save(os.path.join(sd, "s6_2%d_mark_%s.png" % (k6, sn)))
    shd = os.path.join(out, "sheets")
    os.makedirs(shd, exist_ok=True)
    sheets = []
    for pre, name, cols in (("s1_", "01_face9_hair1.png", 3), ("s2_", "02_face9_hair0.png", 3), ("s3_", "03_expr_diag.png", 4),
                            ("s4_", "04_eye_mouth_extreme.png", 4), ("s5_", "05_head_body_motion.png", 4), ("s6_", "06_hair_sway.png", 3)):
        p = os.path.join(shd, name)
        rc2, t2 = run(PY + [os.path.join(HERE, "regress.py"), "sheet", sd, p, "--only", pre, "--cols", str(cols), "--cell", "800"], timeout=300)
        if not rc2 and os.path.isfile(p):
            sheets.append(p)
    fails = re.search(r"failed=(\d+)", txt)
    if rc or len(sheets) < 6 or (fails and int(fails.group(1))):
        R.add(3, "FIX", "sheets", "シートが %d 枚しかできなかった（撮影の失敗 %s）" % (len(sheets), fails.group(1) if fails else "?"), "regress.py shoot の出力を見る")
    else:
        R.add(3, "OK", "sheets", "シート 6 枚（%.0f 秒）: %s" % (time.time() - t0, shd))
    return sheets


# ---------------------------------------------------------------- 4 動きの段・揺れ物・画面の操作（--full）
def phase4(o, M, R, out):
    print("\n== 4 動きの段・揺れ物・画面の操作（--full）")
    C = M["curves"]
    fcx = C["face"].get("cx", 1500)
    ey = (C["eyeR"]["iris"][1] + C["eyeL"]["iris"][1]) / 2.0
    my = float(np.mean(C["mouth"]["Y"])) if "mouth" in C else ey + 230
    for name, q, sw in (("blink", "hair=0&zoom=4&cx=%d&cy=%d&sim=3" % (C["eyeR"]["iris"][0], ey), "eyeR,eyeL:1:0"),
                        ("mouth", "hair=0&zoom=4&cx=%d&cy=%d&sim=3" % (fcx, my), "mouthOpen:0:1"),
                        ("yaw", "hair=1&zoom=1.5&cx=%d&cy=%d&sim=3" % (fcx, ey + 100), "yaw:-30:30")):
        d = os.path.join(out, "seq_" + name)
        rc, txt = run(PY + [os.path.join(HERE, "ref", "seqshoot.py"), o.model, d, "--q", q, "--sweep", sw, "--n", "41"], timeout=900)
        m = re.search(r"段の強さが 2 を超えるコマ: (.*)", txt)
        if rc or not m:
            R.add(4, "FIX", "seq_" + name, "動きの段（%s）が測れなかった: %s" % (name, txt.strip()[-200:]), "seqshoot.py を単独で走らせる")
            continue
        bad = [] if m.group(1).strip() == "なし" else [s for s in m.group(1).split(", ") if s.strip()]
        if bad:
            R.add(4, "WARN", "seq_" + name, "動きの段（%s の %s）: 段の強さが %.0f を超えるコマ %d 個（%s）" % (name, sw, JERK, len(bad), ", ".join(bad[:4])),
                  "%s/strip_*.png の赤い印のコマを見る（となりのコマとの差が、急に大きい）" % d)
        else:
            R.add(4, "OK", "seq_" + name, "動きの段（%s）: 段なし" % name)
    if M.get("physics"):
        d = os.path.join(out, "live_mouse")
        live_rc, txt = run(["node", os.path.join(HERE, "ref", "livecap.mjs"), o.model, d, "mouse", "--probe"], timeout=900)
        rc, txt = run(PY + [os.path.join(HERE, "ref", "physstat.py"), d], timeout=300)
        open(os.path.join(out, "physstat.txt"), "w", encoding="utf-8", newline="\n").write(txt)
        bad, cur = [], None
        for l in txt.splitlines():
            mm = re.match(r"== (\S+)", l)
            if mm:
                cur = mm.group(1); continue
            mm = re.match(r"\s*([\d.]+) 秒 move\s*\|.*?\| 先 山 (\d+) 個 \[.*?\] 止まるまで ([\d.]+) 秒", l)
            if mm and cur and (int(mm.group(2)) > PEAKS or float(mm.group(3)) > SETTLE):
                bad.append("%s（%s 秒: 先の山 %s 個・%s 秒）" % (cur, mm.group(1), mm.group(2), mm.group(3)))
        if live_rc or rc or not txt.strip() or "NG" in txt[:200]:
            R.add(4, "FIX", "physics", "揺れ物の揺れが数えられなかった: " + txt.strip()[:200], "livecap.mjs --probe を単独で走らせる")
        elif bad:
            R.add(4, "WARN", "physics", "揺れ物が、一気に向きを変えたあと、揺れ続ける・止まらない: %s" % "・".join(bad[:5]),
                  "山が %d 個まで・%.1f 秒以内が目安。extras.physics の k・c（止まりやすさ）を見る。_verify/physstat.txt" % (PEAKS, SETTLE))
        else:
            R.add(4, "OK", "physics", "揺れ物: 一気に向きを変えたあと、山 %d 個まで・%.1f 秒以内に止まる" % (PEAKS, SETTLE))
    d = os.path.join(out, "uicheck")
    rc, txt = run(["node", os.path.join(HERE, "uicheck.mjs"), o.model, d], timeout=1200)
    open(os.path.join(out, "uicheck.txt"), "w", encoding="utf-8", newline="\n").write(txt)
    ng = [l for l in txt.splitlines() if l.startswith("NG")]
    oks = sum(1 for l in txt.splitlines() if l.startswith("ok "))
    if rc or not oks or ng:
        R.add(4, "FIX", "uicheck", "画面の操作: NG %d 件（%s）" % (len(ng), " ／ ".join(ng[:3])), "_verify/uicheck.txt と uicheck/ の画面を見る")
    else:
        R.add(4, "OK", "uicheck", "画面の操作: %d 項目 ok" % oks)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("char"); ap.add_argument("model"); ap.add_argument("work")
    ap.add_argument("--full", action="store_true"); ap.add_argument("--strict", action="store_true")
    ap.add_argument("--only", help="走らせる段（例 1,2）。書かなければ 1〜3（--full で 4 も）")
    o = ap.parse_args()
    mdir = os.path.join(ROOT, "models", o.model)
    if not os.path.isfile(os.path.join(mdir, "model.json")):
        print("models/%s/model.json がありません（PY model で書き出す）" % o.model); sys.exit(2)
    M = json.load(open(os.path.join(mdir, "model.json"), encoding="utf-8"))
    out = os.path.join(o.work, "_verify" if o.model == o.char else "_verify_" + o.model)
    os.makedirs(out, exist_ok=True)
    only = set(o.only.split(",")) if o.only else ({"1", "2", "3", "4"} if o.full else {"1", "2", "3"})
    R = Report()
    t0 = time.time()
    print("verify: モデル %s（キャラ %s）→ %s" % (o.model, o.char, out))
    cfg = Path(ROOT) / "partsgen/chars" / o.char / "char.json"
    config = checks.load(cfg)
    o.style_review = bool((config.get("creation") or {}).get("style_review"))
    style_hash = None
    eye = sheets = None
    if "1" in only:
        phase1(o, M, mdir, R, out)
    if "2" in only:
        eye = phase2(o, M, mdir, R, out)
    if "3" in only:
        sheets = phase3(o, M, R, out)
    if o.style_review and ("1" in only or "3" in only):
        import style_checks
        work = Path(o.work)
        try:
            metrics = style_checks.measure(work, config, M, mdir)
            if "1" in only:
                checks.save(Path(out)/"style_metrics.json", metrics)
                for msg in style_checks.warnings(metrics):
                    R.add(1, "WARN", "style", msg, "承認画と比較し、最初に変化した工程を確認")
                for kind, values in (("髪", metrics["hair"]), ("頬", metrics["cheek"])):
                    if values.get("base") is None:
                        R.add(1, "WARN", "style", kind+"の基準を測定できない。比較シートを目視")
            if "3" in only:
                style_hash = style_checks.compare(work, config, Path(out)/"shots/style_front.png", metrics)
                R.add(3, "OK", "style", "絵柄比較を作成。_check/00_style_compare.png で線幅と塗りを確認")
        except (ValueError, OSError, KeyError, TypeError, IndexError, ZeroDivisionError) as exc:
            R.add(3 if "3" in only else 1, "FIX", "style", f"絵柄比較を作成できません {exc}")
    if "4" in only:
        phase4(o, M, R, out)
    # 5 まとめ
    nf, nw = R.count("FIX"), R.count("WARN")
    lines = ["verify: モデル %s（キャラ %s）  %s  %.0f 秒" % (o.model, o.char, time.strftime("%Y-%m-%d %H:%M"), time.time() - t0),
             "段: %s" % ",".join(sorted(only)), "", "FIX %d・WARN %d" % (nf, nw), ""]
    for lv in ("FIX", "WARN", "OK"):
        for i in R.items:
            if i["level"] == lv:
                lines.append("[%-4s] %d %s" % (lv, i["phase"], i["msg"]))
                if i["hint"] and lv != "OK":
                    lines.append("         → " + i["hint"])
    if eye and eye.get("worst"):
        lines += ["", "目と眉の、いちばん外へ出た所（余裕 = 輪郭 − 外の端。− は輪郭の外）:"]
        lab = {"white": "白目", "lash": "上まつげ", "under": "下まつげ", "corner": "目尻の線", "brow": "眉"}
        lt, lc = float(eye.get("lash") or 0), bool(eye.get("eyeLineClip"))
        for k, (v, q, e) in eye["worst"].items():
            # 白目は、いつも輪郭で切られる。上まつげは tune.lash 0 のとき、下まつげ・目尻の線は tune.lash 0 か eyeLineClip のとき、輪郭で切られる（画面には、外へ出ない）
            cut = k == "white" or (k == "lash" and lt <= 0) or (k in ("under", "corner") and (lt <= 0 or lc))
            lines.append("  %-6s %+7.1f  （%s の %s）%s" % (lab.get(k, k), v, q, e, "  … 輪郭で切られる（画面では、外へ出ない）" if cut and v < 0 else ""))
        lines.append("  tune: %s" % json.dumps(eye.get("tune"), ensure_ascii=False))
    if sheets:
        lines += ["", "見るシート（1 コマ 800 画素。6 枚とも、自分の目で見る。02 の髪なしは、目・眉・肌のしみを必ず見る。"
                  "06 は、髪を左右に揺らした絵。おでこに、髪の色のすじ・前髪からはなれた影が無いか。赤・青の色付けのコマで、赤（揺らして新しく見えてきた前の土台）が、おでこ・目のまわりの肌の上に出ていないか。頭の上の、房のすき間の小さな赤は、すき間の奥の髪なので、元の絵で確かめる。青（前髪の影）が、前髪のふちに沿っているか）:"] + ["  " + s for s in sheets]
    lines += ["", "AI に見えるのは止めた絵だけ。最後は、利用者に、実際に動かして見てもらう（調整した値はブラウザに保存され、モデルの初期値より優先される。"
              "「好みを全部もとに戻す」か、シークレットウィンドウで見てもらう）。"]
    txt = "\n".join(lines) + "\n"
    open(os.path.join(out, "report.txt"), "w", encoding="utf-8", newline="\n").write(txt)
    json.dump({"style_hash": style_hash, "output": checks.output(Path(mdir)), "sources": checks.sources(Path(o.work), cfg),
               "sheet_hash": checks.fingerprint([Path(p) for p in sheets or []]),
               "model": o.model, "char": o.char, "phases": sorted(only), "FIX": nf, "WARN": nw, "items": R.items, "sheets": sheets or [],
               "eye_worst": (eye or {}).get("worst")}, open(os.path.join(out, "report.json"), "w", encoding="utf-8", newline="\n"), ensure_ascii=False, indent=1)
    print("\n" + txt)
    print("まとめ: " + os.path.join(out, "report.txt"))
    sys.exit(1 if (o.strict and nf) else 0)


if __name__ == "__main__":
    main()
