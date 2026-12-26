# -*- coding: utf-8 -*-
# build2.py の段階: レイヤーの後処理（char.json の layer_ops）の、髪のあとの分を行う（layer_cut_top・hat_parts・layer_order など）。
# 髪より前の分と、layer_ops の書き方は s70_layer_ops.py。処理の中身は build/ops/<名前>.py
# build2.py が、ほかの段階と同じ名前の場所（globals）で、順に実行する（ここだけで単独には動かない）。

run_layer_ops_(LAYER_OPS_POST)
# char.json の "headRound": {"auto": true}（ひな形に入っている。書かなければ、しない = 前と同じ）: 後頭部の丸みと、てっぺんの線を、絵から決めて作る（ops/head_dome.py）。
# layer_ops に head_dome を自分で書いたキャラ・headRound に "dome": null と書いたキャラでは、しない。headRound の残りの値は、書き出し（s99_model.py の head_round_auto_）で決める
HEAD_ROUND_ = CHAR.get("headRound")
if isinstance(HEAD_ROUND_, dict) and HEAD_ROUND_.get("auto") and HEAD_ROUND_.get("dome", "") is not None \
        and not any(k_ == "head_dome" for k_, _, _ in LAYER_OPS_PRE + LAYER_OPS_POST):
    op_head_dome({"op": "head_dome", "auto": True}, 0)
