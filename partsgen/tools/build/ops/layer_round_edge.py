# -*- coding: utf-8 -*-
# layer_ops の処理「layer_round_edge」: 何枚かのレイヤーを重ねた外形の、へこんだふちを、なめらかな丸い線に直す
# 実行役は build/s70_layer_ops.py（char.json の layer_ops の順に呼ぶ）。ほかの段階と同じ名前の場所（globals）で動く（spec・np・cv2 など）。

# ---------- 書き方（char.json の layer_ops。書かなければ、しない）
#   {"op": "layer_round_edge", "layers": ["頭頂ベース", "横髪左"], "side": "left", "y": [y0, y1], "depth": 110}
#   layers  重ねて 1 つの外形として測るレイヤー。髪の房にも使える
#   side    直すふち（絵の中の "left" / "right"）
#   y       直す高さの範囲（3 倍の絵）。y0 と y1 の所の、ふちの位置と傾きをそのまま使い、間を、傾きがなだらかに変わる 1 本の線（3 次の線）でつなぐ
#   depth   ふちから内側へ、絵をずらす幅（画素。書かなければ 110）。ふちで全部ずらし、depth で 0 に戻す
#   どのレイヤーも、同じ場所を同じだけ横へずらすので、輪郭線の太さと、レイヤーの間のつながりは変わらない。ずらすのは外側へだけ（内側へは削らない）
#   頭の土台と横の髪の、つなぎ目のへこみは、正面ではツノに隠れて見えないが、横を向くと、髪のふちが角ばって見えた（akuma）
#   確認の絵: 作業フォルダの _check/round_edge_<番号>.png（左が前、右があと）
def op_layer_round_edge(cc_, ci_):
    names_ = [n_ for n_, *_ in spec]
    js_ = [names_.index(n_) for n_ in cc_["layers"] if n_ in names_ and spec[names_.index(n_)][2] is not None]
    if len(js_) != len(cc_["layers"]):
        print("layer_round_edge: 無いレイヤーがあります %s" % "・".join(cc_["layers"])); return
    left_ = cc_.get("side", "left") != "right"
    y0_, y1_ = int(cc_["y"][0]), int(cc_["y"][1])
    dep_ = float(cc_.get("depth", 110))
    sl_ = 24                                                     # ふちの傾きを測る幅（上下の画素）
    un_ = np.zeros((Hh, Ww), np.float32)
    for j_ in js_:
        L_ = spec[j_][2]
        un_ = np.maximum(un_, L_.full_alpha() if isinstance(L_, Sparse) else L_[1])

    def edge_(y):
        r_ = un_[y] if left_ else un_[y][::-1]
        i_ = int(np.argmax(r_ > 0.5))
        if r_[i_] <= 0.5:
            return np.nan
        e_ = i_ - (r_[i_] - 0.5) / max(r_[i_] - r_[i_ - 1], 1e-3) if i_ else 0.0
        return e_ if left_ else Ww - 1 - e_
    ys_ = np.arange(y0_ - sl_, y1_ + sl_ + 1)
    ex_ = np.array([edge_(y) for y in ys_])
    if np.isnan(ex_).any():
        print("layer_round_edge: y %d〜%d に、絵の無い高さがあります" % (y0_ - sl_, y1_ + sl_)); return
    a_, b_ = sl_, len(ys_) - 1 - sl_
    pa_, pb_ = np.polyfit(ys_[:2 * sl_ + 1] - y0_, ex_[:2 * sl_ + 1], 1), np.polyfit(ys_[-2 * sl_ - 1:] - y1_, ex_[-2 * sl_ - 1:], 1)
    n_ = float(y1_ - y0_)
    t_ = (ys_[a_:b_ + 1] - y0_) / n_
    tg_ = (2 * t_ ** 3 - 3 * t_ ** 2 + 1) * ex_[a_] + (t_ ** 3 - 2 * t_ ** 2 + t_) * n_ * pa_[0] + (3 * t_ ** 2 - 2 * t_ ** 3) * ex_[b_] + (t_ ** 3 - t_ ** 2) * n_ * pb_[0]
    d_ = np.maximum(0.0, (ex_[a_:b_ + 1] - tg_) if left_ else (tg_ - ex_[a_:b_ + 1]))      # 外側へずらす量（高さごと）
    d_ = cv2.GaussianBlur(np.pad(d_, 40).astype(np.float32)[:, None], (1, 0), sigmaX=1, sigmaY=5)[40:-40, 0]
    mx_ = int(np.ceil(d_.max())) + 4
    dy_, ty_ = np.zeros(Hh, np.float32), np.zeros(Hh, np.float32)
    dy_[y0_:y1_ + 1] = d_
    ty_[y0_:y1_ + 1] = tg_
    before_ = None
    if check_on_():
        bx_ = (int(max(0, min(tg_.min(), ex_.min()) - 60)) if left_ else int(ex_.min() - 260), y0_ - 60, int(ex_.max() + 260) if left_ else int(min(Ww, ex_.max() + 60)), y1_ + 60)

        def view_():
            v_ = np.full((bx_[3] - bx_[1], bx_[2] - bx_[0], 3), 128, np.float32)
            for j_ in sorted(js_):
                L_ = spec[j_][2]
                if isinstance(L_, Sparse):
                    al_, rg_ = L_.full_alpha(), np.zeros((Hh, Ww, 3), np.float32)
                    h_, w_ = L_.a.shape
                    X0_, Y0_, X1_, Y1_ = max(L_.x, 0), max(L_.y, 0), min(L_.x + w_, Ww), min(L_.y + h_, Hh)
                    rg_[Y0_:Y1_, X0_:X1_] = L_.rgb[Y0_ - L_.y:Y1_ - L_.y, X0_ - L_.x:X1_ - L_.x]
                else:
                    rg_, al_ = L_[0].astype(np.float32), L_[1]
                m_ = al_[bx_[1]:bx_[3], bx_[0]:bx_[2], None]
                v_ = v_ * (1 - m_) + rg_[bx_[1]:bx_[3], bx_[0]:bx_[2]] * m_
            return v_
        before_ = view_()
    for j_ in js_:
        L_ = spec[j_][2]
        sp_ = L_ if isinstance(L_, Sparse) else None
        if sp_ is not None:                                      # 髪の房: 外へ広げるぶんの余白を、左右に足す
            c_, al_, X_, Y_ = np.pad(sp_.rgb, ((0, 0), (mx_, mx_), (0, 0))), np.pad(sp_.a, ((0, 0), (mx_, mx_))), sp_.x - mx_, sp_.y
        else:
            c_, al_, X_, Y_ = L_[0], L_[1], 0, 0
        h_, w_ = al_.shape[:2]
        r0_, r1_ = max(0, y0_ - Y_), min(h_, y1_ + 1 - Y_)
        if r1_ <= r0_:
            continue
        rows_ = np.arange(r0_, r1_)
        xg_ = np.arange(w_, dtype=np.float32)[None, :] + X_
        in_ = (xg_ - ty_[rows_ + Y_][:, None]) * (1.0 if left_ else -1.0)       # 直したふちから、内側への距離
        k_ = np.clip(1.0 - in_ / dep_, 0.0, 1.0)
        k_ = k_ * k_ * (3 - 2 * k_)
        mpx_ = (xg_ - X_ + dy_[rows_ + Y_][:, None] * k_ * (1.0 if left_ else -1.0)).astype(np.float32)
        mpy_ = np.repeat((rows_ - r0_).astype(np.float32)[:, None], w_, 1)
        ca_ = al_[r0_:r1_].astype(np.float32)
        pm_ = np.dstack([c_[r0_:r1_].astype(np.float32) * ca_[..., None], ca_])
        o_ = cv2.remap(pm_, mpx_, mpy_, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
        same_ = mpx_ == (xg_ - X_).astype(np.float32)            # ずらさない所は、もとの画素のまま
        nc_, na_ = c_.astype(np.float32).copy(), al_.astype(np.float32).copy()
        col_ = np.where(o_[..., 3:4] > 1e-4, o_[..., :3] / np.maximum(o_[..., 3:4], 1e-4), 0)
        nc_[r0_:r1_] = np.where(same_[..., None], nc_[r0_:r1_], col_)
        na_[r0_:r1_] = np.where(same_, na_[r0_:r1_], o_[..., 3])
        if sp_ is not None:
            out_ = Sparse.__new__(Sparse)
            out_.x, out_.y, out_.rgb, out_.a = X_, Y_, np.clip(nc_, 0, 255).astype(c_.dtype), na_
        else:
            out_ = (nc_, na_)
        spec[j_] = spec[j_][:2] + (out_,) + spec[j_][3:]
    if before_ is not None:
        save_check_("round_edge_%d.png" % ci_, cv2.resize(np.clip(np.hstack([before_, np.full((before_.shape[0], 8, 3), 255.0), view_()]), 0, 255).astype(np.uint8), None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC))
    print("layer_round_edge: %s の%sのふちを丸くした（y %d〜%d、外へ最大 %.1f 画素）" % ("・".join(cc_["layers"]), "左" if left_ else "右", y0_, y1_, d_.max()))


LAYER_OP_FUNCS["layer_round_edge"] = op_layer_round_edge
