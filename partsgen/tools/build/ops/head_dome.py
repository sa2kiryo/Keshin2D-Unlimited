# -*- coding: utf-8 -*-
# layer_ops の処理「head_dome」: 頭のてっぺんの髪の外形から、その奥に置く「後頭部の丸み」を作る
# 実行役は build/s70_layer_ops.py（char.json の layer_ops の順に呼ぶ）。ほかの段階と同じ名前の場所（globals）で動く（spec・CHAR・np・cv2 など）。

# ---------- 後頭部の丸み（char.json の layer_ops の {"op": "head_dome", ...}。{"op": "hair"} より後ろに書く。書かなければ、しない = 前と同じ）
#   {"op": "head_dome", "from": "頭頂ベース", "name": "後頭部の丸み", "line": "てっぺんの線", "under": すぐ下に置く相手, "gap": [左の耳, 右の耳]}
#   絵 1 枚から作った頭には、前から見える髪しか無い。下や斜め下を向くと、前髪の面だけが縦に伸びて、頭が卵の形に見えた。
#   お手本の動画の頭は、前髪の丸みの後ろに、もう 1 つの丸（後頭部）があり、下を向くと、耳の後ろ・髪飾りの後ろから、それが出てくる。
#   作る物（動かし方は、エンジンの js/rig.js の headRound.dome。char.json の headRound に、同じ名前を書く）:
#   1. name: from の外形に内側から合わせた、なめらかな丸。輪郭線・そのすぐ内側の明るいふち・塗りの色は、from の、てっぺんの線の断面の色を写す。
#      正面では、from の後ろに、全部隠れる。下の端は、髪飾りの高さから下へ、だんだん透明にする
#   2. line: from のてっぺんの線のうち、gap の 2 枚（頭の上の耳）の間だけを、別のレイヤーに分ける。下を向いたとき、この線を消すと、
#      前髪と後頭部が、ひとつながりの髪に見える（残すと、前髪が、かぶり物のふちに見えた）。gap は、耳の無いキャラでは [左の x, 右の x]（3 倍の絵の画素）
#   line_area: [[x, y], ...]（3 倍の絵の多角形。書かなければ、無し）… この中の、つむじの影などの描き込みも、line へ移す（from の側は、まわりの髪の色で埋める）。
#      線のすぐ下の描き込みを from に残すと、下を向いて線が消えたあと、髪の中ほどに、それだけが浮いて見えた（usagi の、つむじの V 字の影）
#   name を書かなければ、1 は作らず、2 の線を分けるだけにする（後頭部まで描いた後ろ髪が、もうあるキャラ。その後ろ髪を、headRound の dome と domeMix で動かす。akuma）
#   auto: true … 書かなかった項目（from・name・line・under・gap・fade）を、絵から決める（head_dome_auto_）。char.json の "headRound": {"auto": true}（ひな形）は、
#      head_dome を layer_ops に書かなくても、これを行う（s85_layer_ops_post.py）。一部だけ変えたいときは {"op": "head_dome", "auto": true, "drop": 0.08} と書く
#   数の指定（書かなければ、下の値）: inset 2（外形より内側へ入れる画素）・drop 0.055（丸を下げる量。丸みの高さの割合。
#   下げないと、横を向いたとき、前髪の丸と後頭部の丸が同じ高さに並び、てっぺんが 2 つのこぶに見えた）・taper 110（線が消えていく長さ）・fade [0.05, 0.5]（下の端を透明にする範囲。いちばん広い所から下へ、丸みの高さの割合）
HEAD_DOME_ = {}      # head_dome で決まった、headRound の dome・line・cap の名前（headRound の auto が、書き出しで使う。s99_model.py）
HEAD_LINE_COLOR = 120.0    # auto: てっぺんの線の下の髪の色の差（RGB の距離）が、これより小さければ、線を分ける（usagi 1・shiro 30・usagi_agy 58・akuma 68、黒と金の kuro 247）
HEAD_BACK_COVER = 0.9      # auto: 後ろ髪の土台が、頭の外形（いちばん広い所から上）を、この割合より多く覆っていれば、頭の丸みまで描いてあると見なす（usagi 0.62・usagi_agy 0.53、akuma・kuro・shiro 1.0）


def head_side_layers_():
    """頭の上・横から出ている物（耳・ツノ・帽子）のレイヤーの名前: 揺れ物の板（frame）の surf が side・crown の物と、extras.pins の surf が dome の物"""
    pre_ = json.load(open(os.path.join(STAGE_DIR, "physics_presets.json"), encoding="utf-8"))
    out_ = []
    for p_ in EXTRAS.get("physics") or []:
        fr_ = p_.get("frame") or (pre_.get(p_.get("preset")) or {}).get("frame") or {}
        if fr_.get("surf") in ("side", "crown"):
            out_ += p_.get("layers") or []
    return out_ + [n_ for n_, v_ in (EXTRAS.get("pins") or {}).items() if isinstance(v_, dict) and v_.get("surf") == "dome"]


def head_dome_auto_(hd_):
    """auto: true の head_dome で、書かなかった項目を決める。
    name・under: 後ろ髪の土台（後頭部）が、頭の丸みまで描いてあれば、丸は作らない（その層を、丸みとして動かす）。描いてなければ、土台のすぐ上に作る
    fade_y: 丸の下の端を透明にする範囲。頭のてっぺんから、顔の半幅の 1.0〜1.43 倍（usagi の手で決めた値が 1.01〜1.43・usagi_agy が 1.10〜1.55。
      いちばん広い所からの割合の fade は、広い所が低い髪型で、丸の下の端が、髪飾りより下の髪の間に、短い線になって出た）
    gap: 頭の上の耳・ツノ（head_side_layers_）の間。無い側は、まん中から、頭の半幅の 0.62 倍
    line: てっぺんの髪の色が、gap の中で大きく変わる髪（黒と金の kuro）では、分けない（null）。線を消すと、下の塗りの色の境目がにじみ、
      後頭部の絵の色の境目とも合わないので、てっぺんに、ぼけた黒い跡が出た。もとの線を残すと、きれいだった"""
    names_ = [n_ for n_, *_ in spec]
    out_ = dict(hd_)
    out_.setdefault("from", "頭頂ベース")
    if out_["from"] not in names_ or spec[names_.index(out_["from"])][2] is None:
        return out_
    full_ = lambda n_: (lambda v_: v_.full_alpha() if isinstance(v_, Sparse) else v_[1])(spec[names_.index(n_)][2])
    cap_ = full_(out_["from"]) > 0.5
    rows_ = np.where(cap_.any(1))[0]
    lo_ = np.array([np.argmax(cap_[y]) for y in rows_]); hi_ = np.array([cap_.shape[1] - 1 - np.argmax(cap_[y, ::-1]) for y in rows_])
    n_ = int(np.argmax(hi_ - lo_)) + 1
    cx_, hw_ = float(np.median((lo_ + hi_)[n_ // 4:n_]) / 2), float(hi_[n_ - 1] - lo_[n_ - 1]) / 2
    if "name" not in out_:
        back_ = "後頭部" if "後頭部" in names_ and spec[names_.index("後頭部")][2] is not None else None
        up_ = cap_.copy(); up_[rows_[n_ - 1]:] = False
        cover_ = float((full_(back_)[up_] > 0.5).mean()) if back_ and up_.any() else 0.0
        if cover_ > HEAD_BACK_COVER:
            HEAD_DOME_["back"] = back_
            print("head_dome（auto）: %s が、頭の丸みまで描いてある（外形の %.0f%%）。丸は作らず、これを丸みとして動かす" % (back_, 100 * cover_))
        else:
            out_["name"] = "後頭部の丸み"
            if "under" not in out_:
                j_ = names_.index(back_) + 1 if back_ else 0
                out_["under"] = names_[j_] if j_ < len(names_) else names_[0]
    if "name" in out_ and "fade" not in out_ and "fade_y" not in out_ and "輪郭ベース" in names_:
        fa_ = full_("輪郭ベース") > 0.5
        fw_ = (fa_.shape[1] - min(int(np.argmax(r) + np.argmax(r[::-1])) for r in fa_ if r.any())) / 2.0      # 顔のいちばん広い行の、半幅
        out_["fade_y"] = [int(round(rows_[0] + v * fw_)) for v in (1.0, 1.43)]
    if "gap" not in out_:
        near_ = cv2.dilate(cap_.astype(np.uint8), ell(17)) > 0
        near_ &= ~np.maximum.accumulate(cap_, axis=0)                                # 外形より上だけ（土台の下側の、前髪の裏で消してあるふちは、外形ではない）
        near_[rows_[n_ - 1]:] = False
        l_, r_ = [], []
        for s_ in head_side_layers_():
            if s_ not in names_ or spec[names_.index(s_)][2] is None:
                continue
            xs_ = np.where((near_ & (full_(s_) > 0.5)).any(0))[0]           # 外形のすぐ外で、耳・ツノのある所
            if len(xs_):
                (l_ if xs_.mean() < cx_ else r_).append(int(xs_.max() if xs_.mean() < cx_ else xs_.min()))
        out_["gap"] = [max(l_) if l_ else int(cx_ - 0.62 * hw_), min(r_) if r_ else int(cx_ + 0.62 * hw_)]
    if "line" not in out_:                                                           # 線を分けるか: 線の下の髪の色が、その範囲で大きく変わらないときだけ
        v_ = spec[names_.index(out_["from"])][2]
        rgb_, x0_, y0_ = (v_.rgb, v_.x, v_.y) if isinstance(v_, Sparse) else (v_[0], 0, 0)
        cols_ = []
        for x in range(*(int(g) for g in out_["gap"]) if all(not isinstance(g, str) for g in out_["gap"]) else (int(cx_ - 0.5 * hw_), int(cx_ + 0.5 * hw_))):
            c_ = np.where(cap_[:, x])[0] if 0 <= x < cap_.shape[1] else []
            if len(c_):
                cols_.append(rgb_[c_[0] + 20 - y0_:c_[0] + 26 - y0_, x - x0_].mean(0))
        md_ = np.array([np.median(c, 0) for c in np.array_split(np.array(cols_), 4)]) if len(cols_) > 40 else np.zeros((1, 3))      # 4 つの区間の中央値どうし（つむじの影などの、細い描き込みは数えない）
        dif_ = float(np.linalg.norm(md_[:, None] - md_[None], axis=2).max())
        out_["line"] = "てっぺんの線" if dif_ < HEAD_LINE_COLOR else None
        print("head_dome（auto）: てっぺんの髪の色の差 %.0f → 線を%s" % (dif_, "分ける" if out_["line"] else "分けない（色の境目が、にじんで見えるため。もとの線のまま）"))
    out_.pop("auto", None)
    print("head_dome（auto）で決めた書き方: " + json.dumps(out_, ensure_ascii=False))
    return out_


def op_head_dome(hd_, k_):
    if hd_.get("auto"):
        hd_ = head_dome_auto_(hd_)
    names_ = [n_ for n_, *_ in spec]
    src_ = hd_.get("from", "頭頂ベース")
    if src_ not in names_ or spec[names_.index(src_)][2] is None:
        print("head_dome: %s はありません" % src_); return
    i_ = names_.index(src_); it_ = spec[i_]
    # もとの髪のまわりだけを切り出した窓で作る（髪のレイヤーは、切り出した絵 Sparse で持っている。x・y は窓の左上 = 3 倍の絵の画素）
    sp_ = it_[2]
    if isinstance(sp_, Sparse):
        r0_, a0_, wx_, wy_ = sp_.rgb, sp_.a, sp_.x, sp_.y
    else:
        q_ = np.where(sp_[1] > 0.003); wy_, wx_ = int(q_[0].min()), int(q_[1].min())
        r0_, a0_ = (v[wy_:q_[0].max() + 1, wx_:q_[1].max() + 1] for v in sp_)
    PD_ = 40
    H_, W_ = a0_.shape[0] + 2 * PD_ + 500, a0_.shape[1] + 2 * PD_
    r_ = np.zeros((H_, W_, 3), np.float32); a_ = np.zeros((H_, W_), np.float32)
    r_[PD_:PD_ + a0_.shape[0], PD_:PD_ + a0_.shape[1]] = r0_; a_[PD_:PD_ + a0_.shape[0], PD_:PD_ + a0_.shape[1]] = a0_
    wx_ -= PD_; wy_ -= PD_
    def sparse_(rr_, aa_):
        o_ = Sparse.__new__(Sparse)
        q_ = np.where(aa_ > 0.003); y0_, y1_, x0_, x1_ = q_[0].min(), q_[0].max() + 1, q_[1].min(), q_[1].max() + 1
        o_.rgb, o_.a, o_.x, o_.y = rr_[y0_:y1_, x0_:x1_].astype(np.float32), aa_[y0_:y1_, x0_:x1_].astype(np.float32), int(x0_ + wx_), int(y0_ + wy_)
        return o_
    def win_alpha_(v_):                                              # ほかのレイヤーの不透明度を、同じ窓で切り出す
        f_ = v_.full_alpha() if isinstance(v_, Sparse) else v_[1]
        o_ = np.zeros((H_, W_), np.float32)
        y0_, x0_ = max(wy_, 0), max(wx_, 0); y1_, x1_ = min(wy_ + H_, f_.shape[0]), min(wx_ + W_, f_.shape[1])
        o_[y0_ - wy_:y1_ - wy_, x0_ - wx_:x1_ - wx_] = f_[y0_:y1_, x0_:x1_]
        return o_
    op_ = a_ > 0.5
    # 外形の点: 行ごとの左右の端。幅がいちばん広い行まで（その下は、髪飾りと横髪の後ろ）
    rows_ = np.where(op_.any(1))[0]
    lo_ = np.array([np.argmax(op_[y]) for y in rows_], np.float32); hi_ = np.array([W_ - 1 - np.argmax(op_[y, ::-1]) for y in rows_], np.float32)
    n_ = int(np.argmax(hi_ - lo_)) + 1
    ys_, lo_, hi_ = rows_[:n_].astype(np.float32), lo_[:n_], hi_[:n_]
    cx_ = float(np.median((lo_ + hi_)[n_ // 4:]) / 2); top_ = float(ys_[0])
    px_ = np.concatenate([lo_, hi_]) - cx_; py_ = np.concatenate([ys_, ys_])
    # 丸（|x/a|^n + |y/b|^n = 1 の上の側）を合わせる。はみ出しは、内側のすき間より重く見る
    best_ = None
    for cy_ in np.arange(ys_[-1] - 0.05 * (hi_[-1] - lo_[-1]), ys_[-1] + 0.25 * (hi_[-1] - lo_[-1]), 6.0):
        b_ = cy_ - top_
        for ax_ in np.arange(0.96, 1.06, 0.005) * (hi_[-1] - lo_[-1]) / 2:
            for p_ in (1.9, 2.0, 2.1, 2.2, 2.3):
                rr_ = (np.abs(px_ / ax_) ** p_ + np.clip((cy_ - py_) / b_, 0, None) ** p_) ** (1 / p_)
                d_ = (1 - rr_) * b_                                  # ＋: 外形の点が、丸の内側（= 丸がはみ出す）
                c_ = float(np.mean(np.where(d_ > 0, 3 * d_ * d_, d_ * d_)))
                if best_ is None or c_ < best_[0]:
                    best_ = (c_, cy_, ax_, p_, float(np.percentile(d_, 98)))
    _, cy_, ax_, p_, over_ = best_
    cut_ = max(over_, 0) + float(hd_.get("inset", 2))
    b_ = cy_ - top_
    cy_ += float(hd_.get("drop", 0.055)) * b_
    # 断面: 外形からの深さごとの色（てっぺんの、まん中の 4 割の幅で）
    dt_ = cv2.distanceTransform(np.pad(op_, 1).astype(np.uint8), cv2.DIST_L2, 5)[1:-1, 1:-1]
    yy_, xx_ = np.mgrid[0:H_, 0:W_].astype(np.float32)
    near_ = op_ & (np.abs(xx_ - cx_) < 0.4 * ax_) & (yy_ < top_ + 0.25 * b_)
    DEEP_ = 24
    prof_ = np.stack([np.median(r_[near_ & (dt_ > d - 0.5) & (dt_ <= d + 0.5)], 0) for d in range(1, DEEP_ + 1)])
    # 丸の内側の深さ（画素）。下の半分は、同じ丸の続き
    ex_ = np.abs(xx_ - cx_) / ax_; ey_ = np.abs(cy_ - yy_) / b_
    f_ = np.maximum((ex_ ** p_ + ey_ ** p_) ** (1 / p_), 1e-3)
    gx_ = (ex_ / f_) ** (p_ - 1) / ax_; gy_ = (ey_ / f_) ** (p_ - 1) / b_
    dep_ = (1 - f_) / np.maximum(np.hypot(gx_, gy_), 1e-6) - cut_
    t_ = np.clip(dep_, 0, DEEP_ - 1); t0_ = np.floor(t_).astype(int); t1_ = np.minimum(t0_ + 1, DEEP_ - 1); w_ = (t_ - t0_)[..., None]
    dr_ = prof_[t0_] * (1 - w_) + prof_[t1_] * w_
    f0_, f1_ = hd_.get("fade", [0.05, 0.5])
    if hd_.get("fade_y"):                                            # 3 倍の絵の y で書いた範囲（auto が使う）
        f0_, f1_ = ((float(v) - wy_ - cy_) / b_ for v in hd_["fade_y"])
    s_ = np.clip((yy_ - (cy_ + f0_ * b_)) / max(1.0, (f1_ - f0_) * b_), 0, 1)
    da_ = np.clip(dep_ + 0.5, 0, 1) * (1 - s_ * s_ * (3 - 2 * s_))
    # てっぺんの線を分ける範囲: 外形の線のうち、両側の耳の間
    gap_ = hd_.get("gap") or []
    line_ = None
    if hd_.get("line") and len(gap_) == 2:
        if all(isinstance(g, str) for g in gap_):
            ends_ = []
            for g in gap_:
                if g not in names_ or spec[names_.index(g)][2] is None:
                    print("head_dome: %s はありません（てっぺんの線は、分けません）" % g); ends_ = None; break
                ea_ = win_alpha_(spec[names_.index(g)][2]) > 0.5
                rim_ = (cv2.dilate(op_.astype(np.uint8), ell(17)) > 0) & ~op_ & ea_          # 外形のすぐ外で、耳のある所
                xs_ = np.where(rim_.any(0))[0]
                ends_.append(None if not len(xs_) else float(xs_.max() if xs_.mean() < cx_ else xs_.min()))
            gap_ = sorted(ends_) if ends_ and None not in ends_ else None
        else:
            gap_ = sorted(float(g) - wx_ for g in gap_)
        if gap_:
            tp_ = float(hd_.get("taper", 110))
            m_ = np.clip(np.minimum(xx_ - gap_[0], gap_[1] - xx_) / tp_, 0, 1) * (yy_ < top_ + 0.35 * b_)
            dep2_ = np.where(op_, dt_, 0)
            mc_ = np.clip(1.5 * m_ - 0.5, 0, 1); mc_ = mc_ * mc_ * (3 - 2 * mc_)            # 線の下の塗りを直す強さ（線を分けた所の内側だけ）
            band_ = np.clip((DEEP_ + 6 - dep2_) / 10.0, 0, 1)                                 # 線と、明るいふちの深さ
            la_ = a_ * np.clip(3 * m_, 0, 1) * band_
            rc_ = r_
            if hd_.get("line_area"):
                m8_ = np.zeros((H_, W_), np.uint8)
                cv2.fillPoly(m8_, [np.round(np.array(hd_["line_area"], np.float32) - np.float32([wx_, wy_])).astype(np.int32)], 255)
                la_ = np.maximum(la_, a_ * cv2.GaussianBlur(cv2.dilate(m8_, ell(9)).astype(np.float32) / 255, (0, 0), 3))
                # 埋める色: 範囲の外の、線とふちより内側の髪の色（まわりの平均を、くり返し入れる）
                fill_ = (m8_ > 0) & op_; ok_ = op_ & (dep2_ > DEEP_ - 4) & ~fill_
                q_ = np.where(fill_); y0_, y1_, x0_, x1_ = max(q_[0].min() - 4, 0), q_[0].max() + 5, max(q_[1].min() - 4, 0), q_[1].max() + 5
                f8_ = fill_[y0_:y1_, x0_:x1_]; w8_ = (f8_ | ok_[y0_:y1_, x0_:x1_]).astype(np.float32); s8_ = r_[y0_:y1_, x0_:x1_].copy()
                s8_[f8_] = np.median(s8_[ok_[y0_:y1_, x0_:x1_]], 0)
                for _ in range(800):
                    de_ = sum(np.roll(w8_, d, a) for d, a in ((1, 0), (-1, 0), (1, 1), (-1, 1)))
                    nu_ = sum(np.roll(s8_ * w8_[..., None], d, a) for d, a in ((1, 0), (-1, 0), (1, 1), (-1, 1)))
                    g8_ = f8_ & (de_ > 0); s8_[g8_] = nu_[g8_] / de_[g8_][:, None]
                rc_ = r_.copy(); rc_[y0_:y1_, x0_:x1_] = s8_
            # 線の下の塗り: 列ごとに、線とふちのすぐ内側の色を、上へ延ばす
            fc_ = np.zeros((W_, 3), np.float32); fw_ = np.zeros(W_, np.float32)
            for x_ in range(int(gap_[0]), int(gap_[1]) + 1):
                c0_ = np.where(op_[:, x_])[0]
                if len(c0_):
                    y0_ = c0_[0] + DEEP_ - 4; fc_[x_] = rc_[y0_:y0_ + 6, x_].mean(0); fw_[x_] = 1
            kn_ = cv2.getGaussianKernel(81, 18).ravel()
            fc_ = np.stack([np.convolve(fc_[:, c] * fw_, kn_, "same") for c in range(3)], 1) / np.maximum(np.convolve(fw_, kn_, "same"), 1e-3)[:, None]
            k3_ = (mc_ * np.clip((DEEP_ - dep2_) / 8.0, 0, 1))[..., None]
            cr_ = rc_ * (1 - k3_) + fc_[None] * k3_
            ca_ = a_ * (1 - mc_) + mc_ * np.minimum(a_, np.clip((dep2_ - 7) / 6.0, 0, 1))    # 塗りの上の端は、線の内側のふちで終わらせる（奥に描いた線が、もとの太さで見える）
            spec[i_] = it_[:2] + (sparse_(cr_, ca_),) + it_[3:]
            spec.insert(i_ + 1, (hd_["line"],) + it_[1:2] + (sparse_(r_, la_),) + it_[3:])
            line_ = [g + wx_ for g in gap_]
            HEAD_DOME_["line"] = hd_["line"]
    HEAD_DOME_["cap"] = src_
    if hd_.get("name"):
        names_ = [n_ for n_, *_ in spec]
        u_ = hd_.get("under")
        j_ = names_.index(u_) if u_ in names_ else 0
        spec.insert(j_, (hd_["name"], "後ろ髪", sparse_(dr_, da_), False))
        HEAD_DOME_["dome"] = hd_["name"]
        print("head_dome: %s を作った（半幅 %d・高さ %d・外形より %.0f 画素 内側%s）" % (
            hd_["name"], ax_, b_, cut_, "。てっぺんの線は x %d〜%d" % tuple(line_) if line_ else ""))
    else:
        da_ = np.zeros_like(da_)
        print("head_dome: 丸は作らない%s" % ("。てっぺんの線は x %d〜%d" % tuple(line_) if line_ else ""))
    if check_on_():
        g_ = np.full((H_, W_, 3), 150, np.float32)
        def on_(bg_, rr_, aa_):
            return bg_ * (1 - aa_[..., None]) + rr_ * aa_[..., None]
        cap_ = (cr_, ca_) if line_ else (r_, a_)
        save_check_("head_dome.png", np.hstack([on_(g_, dr_, da_), on_(g_, *cap_), on_(on_(g_, dr_, da_), *cap_)]).astype(np.uint8))


LAYER_OP_FUNCS["head_dome"] = op_head_dome
