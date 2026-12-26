# -*- coding: utf-8 -*-
"""headrim.py <モデルのフォルダ> [--log <作業フォルダの model_out.log>]   （verify_model.py の 1 段目からも呼ぶ）

頭を丸く立体に動かす設定（headRound）の入れ忘れと、頭のふち（頭の土台と横の髪で作る外形）が、丸く動くかを、書き出したモデルだけで確かめる。
Chrome は使わない。モデルは変えない。直し方は、char.json にそのまま写せる形で出す。

  設定    dome・line・cap に書いた名前のレイヤーがあるか。頭の上の耳の板の面（frame.surf）が crown か。ツノ・帽子が、頭の丸みと一緒に動くか
  へこみ  頭の土台から横の髪へ替わる高さで、外形が、すぐ上と下を結んだ線より、何画素 内側へ入っているか。
          正面では目立たなくても、横を向くと、髪のふちが角ばって見えた（akuma。8 画素。直したあとは 1 画素）
  奥行き  頭の土台のふちの奥行き（js/rig.js の HR.z と同じ式）が、下へ行く途中で、何画素 増えるか。
          片側だけせまく描いてある頭は、耳の高さのふちだけが余分に動いて、横を向くと、外形がへこんだ（akuma の左 63 画素。直したあとは 9 画素）

へこみが大きい所（房が外へ開く髪型・髪飾りで隠れる切れ目）は、絵のデザインなので、数えない（usagi 30・usagi_agy 52・kuro 65・shiro 22 画素以上）。
"""
import sys, os, re, json, argparse

import numpy as np
from PIL import Image

DENT_WARN, DENT_DESIGN = 5.0, 18.0      # へこみ: この間なら、つなぎ目のずれ（直す）。大きければ、髪型のデザイン
RISE_WARN = 45.0                        # ふちの奥行きの、途中での増え
SPAN = 170                              # へこみを見る幅（上下の画素）
PAD = 600                               # モデルの座標の y は、頭のてっぺんより上で負になる


def sstep(a, b, x):
    t = min(1.0, max(0.0, (x - a) / float(b - a)))
    return t * t * (3 - 2 * t)


def knots(p):
    """js/rig.js の knots と同じ（点と点の間を、なだらかにつなぐ）"""
    def f(y):
        if y <= p[0][0]:
            return p[0][1]
        for a, b in zip(p, p[1:]):
            if y <= b[0]:
                return a[1] + (b[1] - a[1]) * sstep(a[0], b[0], y)
        return p[-1][1]
    return f


def head(M):
    """headRound の、頭の丸みの大きさ（js/rig.js の HR と同じ決め方）"""
    h = M.get("headRound")
    h = h if isinstance(h, dict) else {}
    f = M["curves"]["face"]
    R0 = float(max(f["R"]))
    fr = [l for l in M["layers"] if l["path"] == "頭/前髪" and l["w"] > 8]
    top = h.get("top", min(l["y"] for l in fr))
    w = h.get("w", 1.22) * R0
    return dict(h=h, HX=float(f["cx"]), R0=R0, top=float(top), w=w, cy=float(h.get("cy", top + 0.82 * w)), front=h.get("front", 1.05), layers=fr)


def edge_z(H, x, y, k):
    """頭のふちの点 (x, y) の奥行き（画素）。k は、その高さの rimL・rimR の倍率"""
    u = (x - H["HX"]) / H["w"]
    u *= 1 + (k - 1) * sstep(0.35, 0.8, abs(u))
    v = max(0.0, (H["cy"] - y) / (H["cy"] - H["top"]))
    q = u * u + v * v
    t = min(1.0, max(0.0, (q - 0.75) / 0.3))
    return H["front"] * H["R0"] * (1 - (q if q < 0.75 else 0.75 + 0.3 * (t - t * t / 2)))


def rims(M, mdir):
    """画面の左・右のふち: {"left"・"right": {dent, dent_y, y0, y1（へこみの範囲）, seam（土台から替わる高さ）, side（替わった先のレイヤー）, rise, rise_y, k, x（替わる所のふち）}}"""
    H = head(M)
    cap = H["h"].get("cap") or "頭頂ベース"
    ys = np.arange(int(H["top"] + 0.1 * H["R0"]), int(H["top"] + 2.05 * H["R0"]))
    x_of = {}                                             # レイヤー → 高さごとの (左の端, 右の端)。無い高さは nan
    for l in H["layers"]:
        p = os.path.join(mdir, "parts", l["src"])
        if not os.path.isfile(p):
            continue
        a = np.asarray(Image.open(p).convert("RGBA"))[..., 3] > 128
        e = np.full((len(ys), 2), np.nan)
        for i, y in enumerate(ys):
            r = y - l["y"]
            if 0 <= r < a.shape[0] and a[r].any():
                e[i] = l["x"] + int(np.argmax(a[r])), l["x"] + a.shape[1] - 1 - int(np.argmax(a[r, ::-1]))
        x_of[l["name"]] = e
    if cap not in x_of:
        return H, {}
    capn = [cap] + [n for n in (H["h"].get("line"),) if n in x_of]
    names = list(x_of)
    out = {}
    for si, side in enumerate(("left", "right")):
        s = 1.0 if side == "left" else -1.0               # 外側ほど小さい値にそろえる
        E = np.stack([s * x_of[n][:, si] for n in names])
        ok = ~np.isnan(E).all(0)
        if ok.sum() < 2 * SPAN:
            continue
        ys_, E = ys[ok], np.where(np.isnan(E[:, ok]), np.inf, E[:, ok])
        e, own = E.min(0), np.array(names)[E.argmin(0)]
        isc = np.isin(own, capn)
        seams = [i for i in range(1, len(own)) if isc[i - 1] and not isc[i] and not isc[i:i + 30].any()]
        r = dict(dent=0.0, dent_y=None, seam=None, side=None, rise=0.0, rise_y=None)
        n_cap = seams[0] if seams else len(own)
        if seams:
            i = seams[0]
            d = np.zeros(len(e))
            for j in range(max(SPAN // 2, i - 60), min(len(e) - SPAN // 2, i + 60)):
                a, b = np.arange(max(0, j - SPAN), j, 4), np.arange(j + 1, min(len(e), j + SPAN + 1), 4)
                chord = e[a][:, None] + (e[b][None, :] - e[a][:, None]) * ((j - a)[:, None] / (b[None, :] - a[:, None]).astype(float))
                d[j] = max(0.0, e[j] - chord.min())
            j = int(np.argmax(d))
            r.update(seam=int(ys_[i]), side=str(own[i]), dent=float(d[j]), dent_y=int(ys_[j]), x=float(s * e[i]),
                     y0=int(ys_[max(0, j - SPAN)]), y1=int(ys_[min(len(e) - 1, j + SPAN)]))
        # 奥行きの増え: 頭の土台が外形になっている所だけ（替わり目で外形が飛ぶ髪型は、飛びを数えない）
        rim = H["h"].get("rimL" if side == "left" else "rimR")
        kf = knots(rim) if rim else (lambda y: 1.0)
        z0, low = None, 1e9
        for i in range(0, n_cap, 4):
            if ys_[i] < H["top"] + 0.35 * H["R0"]:
                continue
            z = edge_z(H, s * e[i], ys_[i], kf(ys_[i]))
            z0 = z if z0 is None else z0
            if z - low > r["rise"]:
                r["rise"], r["rise_y"], r["rise_x"] = float(z - low), int(ys_[i]), float(s * e[i])
            low = min(low, z)
        if r["rise"] > RISE_WARN:
            # まん中の高さの倍率: そこの奥行きが、上と下の端を結んだ線まで下がる値
            ze = edge_z(H, s * e[-1], ys_[-1], kf(ys_[-1]))
            y0 = H["top"] + 0.35 * H["R0"]
            tgt = z0 + (min(ze, z0) - z0) * (r["rise_y"] - y0) / float(ys_[-1] - y0)
            r["k"] = next((round(k, 2) for k in np.arange(1.0, 1.41, 0.01) if edge_z(H, r["rise_x"], r["rise_y"], k) <= tgt), 1.4)
        out[side] = r
    return H, out


def check(M, mdir, log=None):
    """[(OK か WARN, 名前, 文, 直し方)]"""
    h = M.get("headRound")
    if not h:
        return [("OK", "head_round", "頭を丸く動かす設定（headRound）は、書いていない（前と同じ、浅い板の動き）")]
    res, bad = [], []
    names = {l["name"] for l in M["layers"]}
    d = h if isinstance(h, dict) else {}
    if not d.get("dome"):
        bad.append("後頭部の丸み（dome）が無い。下を向いたとき、頭が卵形に伸びて見える（\"headRound\": {\"auto\": true} で、絵から決まる）")
    bad += ["%s のレイヤー %s が、モデルに無い" % (k, d[k]) for k in ("dome", "line", "cap") if d.get(k) and d[k] not in names]
    side = [p.get("label") or p.get("id") for p in M.get("physics") or [] if (p.get("frame") or {}).get("surf") == "side" and p.get("type") == "sprout"]
    if side:
        bad.append("頭の上の耳（%s）の frame の surf が side。crown にすると、頭のてっぺんと一緒に上下する" % "・".join(map(str, side)))
    hats = [l["name"] for l in M["layers"] if l["path"] == "頭/帽子" and l["w"] > 8 and l["name"] not in (M.get("rigidPins") or {})]
    if hats and not M.get("hatDome"):
        bad.append("%s が、頭の丸みと別に動く（ツノは extras.pins の \"surf\": \"dome\"、帽子は \"hatDome\": true）" % "・".join(hats))
    if bad:
        res.append(("WARN", "head_round", "頭を丸く動かす設定（headRound）: " + "／".join(bad), "workflow/04_physics_props.md のケモ耳・ツノ、workflow/05_char_json.md の headRound の行"))
    else:
        res.append(("OK", "head_round", "頭を丸く動かす設定（headRound）: 後頭部の丸みは %s%s" % (d["dome"], "（描いてある後ろ髪を使う）" if d.get("domeMix") else "")))
    H, R = rims(M, mdir)
    S = oy = None
    if log and os.path.isfile(log):
        m = re.search(r"^scale ([\d.]+) offset -?\d+,(-?\d+)", open(log, encoding="utf-8", errors="replace").read(), re.M)
        if m:
            S, oy = float(m.group(1)), float(m.group(2))
    cap = d.get("cap") or "頭頂ベース"
    msg, fix, note, hold = [], [], [], []
    for side, r in R.items():
        ja = "左" if side == "left" else "右"
        if DENT_WARN <= r["dent"] <= DENT_DESIGN:
            msg.append("画面%sの、%s と %s のつなぎ目（y %d）が %.0f 画素 へこんでいる" % (ja, cap, r["side"], r["dent_y"], r["dent"]))
            y = [int(round((v - oy) / S)) for v in (r["y0"], r["y1"])] if S else ["<3 倍の絵の上の y>", "<下の y>"]
            fix.append("layer_ops の終わりに " + json.dumps({"op": "layer_round_edge", "layers": [cap, r["side"]], "side": side, "y": y}, ensure_ascii=False))
        elif r["dent"] > DENT_DESIGN:
            note.append("画面%sの y %d に、%.0f 画素の切れ込み（髪型の形なら、そのまま）" % (ja, r["dent_y"], r["dent"]))
        if r["rise"] > RISE_WARN:
            msg.append("画面%sのふちが、耳の高さ（y %d）で、余分に %.0f 画素 手前にある" % (ja, r["rise_y"], r["rise"]))
            fix.append("headRound に " + json.dumps({"rimL" if side == "left" else "rimR": [[int(round(H["top"] + 0.2 * H["R0"], -1)), 1], [int(round(r["rise_y"], -1)), r["k"]], [int(round(H["top"] + 1.65 * H["R0"], -1)), 1]]}, ensure_ascii=False)[1:-1])
        if r["seam"] and r["dent"] <= DENT_DESIGN and (r["dent"] >= DENT_WARN or r["rise"] > RISE_WARN):
            hold.append((r["dent"] + r["rise"], r["x"], 1 if side == "left" else -1))
    if hold and not d.get("capHold"):                     # capHold は、片側にしか書けない（ずれの大きい側）
        _, x, s = max(hold)
        fix.append("headRound に " + json.dumps({"capHold": [int(round(x + 36 * s, -1)), int(round(x + 196 * s, -1))]})[1:-1] + "（髪が大きく揺れたときの、つなぎ目の折れを止める）")
    if msg:
        res.append(("WARN", "head_rim", "頭のふち: " + "／".join(msg), "横向き（yaw=±30）を拡大して見て、角ばって見えたら、%s。入れたあと、もう一度測る" % "、".join(fix)))
    elif R:
        res.append(("OK", "head_rim", "頭のふちは、なだらか（つなぎ目のへこみ・奥行きの増え: %s）%s" % (
            "・".join("%s %.0f・%.0f" % ("左" if k == "left" else "右", r["dent"] if r["dent"] <= DENT_DESIGN else 0, r["rise"]) for k, r in R.items()),
            "。" + "／".join(note) if note else "")))
    return res


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("model"); ap.add_argument("--log")
    o = ap.parse_args()
    for it in check(json.load(open(os.path.join(o.model, "model.json"), encoding="utf-8")), o.model, o.log):
        print("%-4s %s%s" % (it[0], it[2], "\n       → " + it[3] if len(it) > 3 else ""))
