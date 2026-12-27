# -*- coding: utf-8 -*-
"""公開の前の確かめを、順に走らせて、1 つの表にまとめる。

  python tools/release_check.py [--quick] [--models usagi,akuma,kuro] [--rebase]

  --quick   数秒で終わる物だけ（下の 1〜4）。ふだんの変更のあとに。
  （標準）  全部（1〜8）。公開の前に。作業フォルダのある PC で、所要時間はモデル数と PC による。
  --models  確かめるモデル（標準は models/index.json の全モデル）
  --rebase  6 の基準の絵を、撮り直す（エンジンの見た目を、わざと変えたあとに）

  1 JS の文法（node --check。GitHub Actions の ci.yml と同じ範囲）と、エンジンの単体の確かめ（ボディトラッキングの値の向き bodypose_check.mjs・URL の指定の表 urlopts_check.mjs・体の姿勢の計算 pose_check.mjs・揺れ物 physics_check.mjs・ST の表 state_check.mjs・ペア配信の配置とサブの動き pair_check.mjs・離れた相方と動かす部屋のサーバー room_check.py）
  2 tools/check_repo.py
  3 git の衛生: 入れないはずのファイル（.gitignore に当たる物）が追跡されていないか・
    追跡しているファイルに、手元のパス（C:\\Users\\<名前>\\ など）が無いか。
    画像生成まわりの道具の単体の確かめ（partsgen/tools/genlib_check.py。.venv の Python。画像生成はしない）
  4 pipeline.py calib（基準画像との照らし合わせ）: FIX が 0・WARN が前より増えていない
  5 別名（<モデル>_rc）で書き出し直して、models/<モデル>/ とファイルごとに比べる。試しの物は、失敗しても必ず消す
  6 決まった 64 姿勢を撮って、作業フォルダの基準と画素で比べる（demo_* も。乱数は seed=1 で決まった並び。基準が無ければ作るだけ）
  7 画面の操作（partsgen/tools/uicheck.mjs と、ペア配信の pair_uicheck.mjs・離れた相方と動かす部屋の room_uicheck.mjs）
  8 撮影の処理が残っていないか（partsgen/tools/procs.ps1。Windows だけ）

4・5 は、作業フォルダ（partsgen/tools/kenv.py。描かせた絵のある所）があるモデルだけ。無ければ「飛ばした」。
撮影の道具（6・7）は、1 つずつ順に走らせる。始める前に、ほかの撮影が走っていれば、撮影は飛ばす。
記録（WARN の数・基準の絵・各段の出力）は、作業フォルダの _release_check/ に置く（リポジトリには入れない）。
このファイルは標準ライブラリだけで動く（4・5 は .venv の Python を呼ぶ）。
"""
import argparse, filecmp, glob, json, os, re, shutil, subprocess, sys, tempfile, time, unicodedata

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
PT = os.path.join(ROOT, "partsgen", "tools")
sys.path.insert(0, PT)
import kenv  # noqa: E402  作業フォルダの置き場所（標準ライブラリだけ）

ENV = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
VPY = next((p for p in (os.path.join(ROOT, ".venv", "Scripts", "python.exe"), os.path.join(ROOT, ".venv", "bin", "python")) if os.path.isfile(p)), None)
if not VPY and sys.prefix != sys.base_prefix:
    VPY = sys.executable  # 展開した配布版は、起動元の仮想環境でも検査できる
NODE = shutil.which("node")
RESULTS = []          # (段, 確かめ, 結果, 一言)
T0 = time.time()


def pad(s, n):
    """日本語を 2 文字分と数えて、幅 n にそろえる"""
    w = sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)
    return s + " " * max(0, n - w)


def say(step, name, state, note=""):
    RESULTS.append((step, name, state, note))
    print("%s %d %s  %s" % (pad(state, 6), step, pad(name, 18), note), flush=True)


def run(cmd, log=None, timeout=1800):
    """(終了コード, 出力)。出力は log にも書く。時間切れは終了コード -9"""
    try:
        p = subprocess.run(cmd, cwd=ROOT, env=ENV, capture_output=True, timeout=timeout)
        rc, out = p.returncode, (p.stdout + p.stderr).decode("utf-8", "replace")
    except subprocess.TimeoutExpired as e:
        rc, out = -9, ((e.stdout or b"") + (e.stderr or b"")).decode("utf-8", "replace") + "\n（時間切れ: %d 秒）" % timeout
    if log:
        os.makedirs(os.path.dirname(log), exist_ok=True)
        with open(log, "w", encoding="utf-8", newline="\n") as f:
            f.write(" ".join(cmd) + "\n\n" + out)
    return rc, out


# ---- 1〜3: 数秒で終わる物

UNIT_MJS = ["bodypose_check.mjs", "urlopts_check.mjs", "pose_check.mjs", "physics_check.mjs", "state_check.mjs", "pair_check.mjs"]   # エンジンの単体の確かめ（partsgen/tools/。ci.yml でも走らせる）


def js_syntax():
    if not NODE:
        return say(1, "JS の文法", "飛ばし", "node がありません")
    files = sorted(glob.glob(os.path.join(PT, "*.mjs")) + glob.glob(os.path.join(PT, "ref", "*.mjs")))
    bad = []
    with tempfile.TemporaryDirectory() as td:
        # エンジンは ES モジュール（.mjs として読ませる。ci.yml と同じ）。js/ の下のフォルダも（名前は「フォルダ_ファイル」にして並べる）
        for f in sorted(glob.glob(os.path.join(ROOT, "js", "**", "*.js"), recursive=True)) + sorted(glob.glob(os.path.join(ROOT, "tools", "room_web", "*.js"))):
            dst = os.path.join(td, os.path.relpath(f, ROOT)[:-3].replace(os.sep, "_") + ".mjs")
            shutil.copy(f, dst); files.append(dst)
        for f in files:
            rc, out = run([NODE, "--check", f])
            if rc:
                bad.append("%s: %s" % (os.path.basename(f), out.strip().splitlines()[-1] if out.strip() else rc))
    # エンジンの単体の確かめ（カメラ・ブラウザは使わない）: ボディトラッキングの値の向き・URL の指定の表
    for u in UNIT_MJS:
        rc, out = run([NODE, os.path.join(PT, u)])
        if rc:
            bad.append(u + ": " + (out.strip().splitlines()[-1] if out.strip() else str(rc)))
    rc, out = run([sys.executable, "-I", os.path.join(PT, "room_check.py")], timeout=120)   # 離れた相方と動かす部屋（ベータ）のサーバー。この PC の中だけで試す
    if rc:
        bad.append("room_check.py: " + (out.strip().splitlines()[-1] if out.strip() else str(rc)))
    say(1, "JS の文法", "NG" if bad else "ok", "%d ファイル・単体の確かめ %d 本" % (len(files), len(UNIT_MJS) + 1) + ("。" + " / ".join(bad[:3]) if bad else ""))


def check_repo(logd):
    rc, out = run([sys.executable, "-I", os.path.join(ROOT, "tools", "check_repo.py")], os.path.join(logd, "2_check_repo.txt"), timeout=300)
    ng = [l[3:].strip() for l in out.splitlines() if l.startswith("NG")]
    say(2, "check_repo.py", "NG" if rc else "ok", (" / ".join(ng[:3]) if ng else out.strip().splitlines()[-1] if out.strip() else "出力なし"))


PERSONAL = re.compile(r"[A-Za-z]:[\\/]+Users[\\/]+([^\\/\s\"'`<>%$*{}…]+)|/(?:Users|home)/([^/\s\"'`<>%$*{}…]+)/")
PLACEHOLDER = {"public", "default", "runner", "user", "username", "you", "name", "me", "xxx"}


def git_hygiene():
    if not shutil.which("git") or not os.path.isdir(os.path.join(ROOT, ".git")):
        return say(3, "git の衛生", "飛ばし", "git のリポジトリではありません")
    rc, out = run(["git", "ls-files", "-ci", "--exclude-standard"])
    if rc:
        return say(3, "git の衛生", "NG", out.strip()[:300])
    ign = [l for l in out.splitlines() if l.strip() and not l.startswith("warning: ")]
    rc, out = run(["git", "grep", "-n", "-I", "-E", r"[A-Za-z]:[\\/]+Users[\\/]|/(Users|home)/[^/ ]+/", "--", ".", ":!vendor"])
    if rc not in (0, 1):
        return say(3, "git の衛生", "NG", out.strip()[:300])
    hits = []
    for l in out.splitlines():
        for m in PERSONAL.finditer(l):
            if (m.group(1) or m.group(2) or "").lower() not in PLACEHOLDER:
                hits.append(l.split(":", 2)[0] + ":" + l.split(":", 2)[1]); break
    rc, st = run(["git", "status", "--porcelain", "--untracked-files=all"])
    if rc:
        return say(3, "git の衛生", "NG", st.strip()[:300])
    untracked = [l[3:] for l in st.splitlines() if l.startswith("?? ") and
                 l[3:].startswith(("models/", "partsgen/tools/", "partsgen/chars/", "partsgen/workflow/", "tools/", "js/"))]
    dirty = len([l for l in st.splitlines() if l.strip() and not l.startswith("warning: ")])
    note = []
    if untracked:
        note.append("配布対象の未追跡ファイル: " + "・".join(untracked[:5]))
    if ign:
        note.append("入れないはずのファイルが追跡されている: " + "・".join(ign[:5]))
    if hits:
        note.append("手元のパスがある: " + "・".join(hits[:5]))
    note.append("コミットしていない変更 %d 件" % dirty if dirty else "コミットしていない変更なし")
    say(3, "git の衛生", "NG" if (ign or hits or untracked) else "ok", "。".join(note))


def tool_units(logd):
    """画像生成まわりの道具の単体の確かめ（指示文の直し・白い背景で止まる・描けた絵の確かめ）。作業フォルダは使わない"""
    if not VPY:
        return say(3, "道具の単体", "飛ばし", ".venv がありません")
    rc, out = run([VPY, "-I", os.path.join(PT, "genlib_check.py")], os.path.join(logd, "3_genlib_check.txt"), timeout=120)
    ng = [l[3:].strip() for l in out.splitlines() if l.startswith("NG  ")]
    n = len([l for l in out.splitlines() if l.startswith("ok  ")])
    say(3, "道具の単体", "NG" if rc else "ok", ("・".join(ng[:3]) if ng else "%d 項目" % n) if rc else "%d 項目（genlib_check.py）" % n)


# ---- 4〜5: 作業フォルダを使う物

def char_work(name):
    base, _ = kenv.work_base_info()
    w = os.path.join(base, name) if base else None
    return w if w and os.path.isfile(os.path.join(w, "01_base_nohair_3x.png")) else None


def calib(models, rc_dir, logd):
    st_path = os.path.join(rc_dir, "calib_warn.json")
    rec = json.load(open(st_path, encoding="utf-8")) if os.path.isfile(st_path) else {}
    for m in models:
        if not VPY:
            say(4, "calib %s" % m, "飛ばし", ".venv がありません"); continue
        if not char_work(m):
            say(4, "calib %s" % m, "飛ばし", "作業フォルダがありません"); continue
        rc, out = run([VPY, "-I", os.path.join(PT, "pipeline.py"), "calib", m], os.path.join(logd, "4_calib_%s.txt" % m), timeout=300)
        g = re.search(r"FIX (\d+)・WARN (\d+)", out)
        if rc or not g:
            say(4, "calib %s" % m, "NG", "動きませんでした（記録: %s）" % os.path.join(logd, "4_calib_%s.txt" % m)); continue
        fix, warn = int(g.group(1)), int(g.group(2))
        before = rec.get(m)
        worse = before is not None and warn > before
        if not fix and not worse:
            rec[m] = warn
        note = "FIX %d・WARN %d" % (fix, warn) + ("（前は WARN %d）" % before if before is not None and before != warn else "" if before is not None else "（WARN の数を記録した）")
        say(4, "calib %s" % m, "NG" if (fix or worse) else "ok", note)
    os.makedirs(rc_dir, exist_ok=True)
    json.dump(rec, open(st_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def json_diff(a, b, path=""):
    """2 つの JSON の、ちがう所の場所（最大 8 か所）"""
    if type(a) is not type(b):
        return [path or "(全体)"]
    if isinstance(a, dict):
        out = []
        for k in sorted(set(a) | set(b), key=str):
            if k not in a or k not in b:
                out.append("%s%s（%s）" % (path + "." if path else "", k, "足された" if k not in a else "消えた"))
            else:
                out += json_diff(a[k], b[k], path + "." + str(k) if path else str(k))
            if len(out) >= 8:
                break
        return out[:8]
    if isinstance(a, list) and len(a) == len(b):
        out = []
        for i, (x, y) in enumerate(zip(a, b)):
            out += json_diff(x, y, "%s[%d]" % (path, i))
            if len(out) >= 8:
                break
        return out[:8]
    return [] if a == b else [path or "(全体)"]


def export_compare(models, logd):
    for m in models:
        label = "書き出し %s" % m
        if not VPY:
            say(5, label, "飛ばし", ".venv がありません"); continue
        if not char_work(m):
            say(5, label, "飛ばし", "作業フォルダがありません"); continue
        alias = m + "_rc"
        dst, bat = os.path.join(ROOT, "models", alias), os.path.join(ROOT, "start_%s.bat" % alias)
        if any(os.path.lexists(p) for p in (dst, dst + ".new", bat)):
            say(5, label, "NG", "前の試し（models/%s か start_%s.bat）が残っています。中を見て、消してから" % (alias, alias)); continue
        try:
            log = os.path.join(logd, "5_export_%s.txt" % m)
            rc, out = run([VPY, "-I", os.path.join(PT, "pipeline.py"), "model", m, alias], log)
            if rc or not os.path.isfile(os.path.join(dst, "model.json")):
                say(5, label, "NG", "書き出せませんでした（記録: %s）" % log); continue
            src = os.path.join(ROOT, "models", m)
            fa = {os.path.relpath(p, src).replace("\\", "/") for p in glob.glob(os.path.join(src, "**", "*"), recursive=True) if os.path.isfile(p)}
            fb = {os.path.relpath(p, dst).replace("\\", "/") for p in glob.glob(os.path.join(dst, "**", "*"), recursive=True) if os.path.isfile(p)}
            diff = sorted(f for f in fa & fb if not filecmp.cmp(os.path.join(src, f), os.path.join(dst, f), shallow=False))
            note = []
            if fa - fb:
                note.append("書き出しに無い: " + "・".join(sorted(fa - fb)[:5]))
            if fb - fa:
                note.append("書き出しにだけある: " + "・".join(sorted(fb - fa)[:5]))
            if diff:
                note.append("ちがう %d ファイル: %s" % (len(diff), "・".join(diff[:5])))
                if "model.json" in diff:
                    try:
                        note.append("model.json のちがう所: " + "・".join(json_diff(json.load(open(os.path.join(src, "model.json"), encoding="utf-8")),
                                                                                  json.load(open(os.path.join(dst, "model.json"), encoding="utf-8")))))
                    except ValueError:
                        pass
            say(5, label, "NG" if note else "ok", "。".join(note) if note else "%d ファイルが同じ" % len(fa))
        finally:
            shutil.rmtree(dst, ignore_errors=True)
            shutil.rmtree(dst + ".new", ignore_errors=True)
            if os.path.isfile(bat):
                os.remove(bat)


# ---- 6〜8: 撮影（1 つずつ）

def procs_count():
    """撮影の処理の数（Windows 以外は None）"""
    if sys.platform != "win32":
        return None
    rc, out = run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", os.path.join(PT, "procs.ps1")], timeout=120)
    g = re.search(r"撮影の処理: (\d+)", out)
    return int(g.group(1)) if not rc and g else -1


def regress(models, rc_dir, logd, rebase):
    for m in models:
        label = "64 姿勢 %s" % m
        if not VPY:
            say(6, label, "飛ばし", ".venv がありません"); continue
        d = os.path.join(rc_dir, "regress", m)
        base, now, diffd = os.path.join(d, "base"), os.path.join(d, "now"), os.path.join(d, "diff")
        make_base = rebase or not glob.glob(os.path.join(base, "*.png"))
        out_dir = base if make_base else now
        shutil.rmtree(out_dir, ignore_errors=True)
        rc, out = run([VPY, "-I", os.path.join(PT, "regress.py"), "shoot", m, out_dir], os.path.join(logd, "6_shoot_%s.txt" % m), timeout=900)
        n = len(glob.glob(os.path.join(out_dir, "*.png")))
        if rc or n != 64:
            say(6, label, "NG", "撮影結果 %d/64 枚（記録: %s）" % (n, os.path.join(logd, "6_shoot_%s.txt" % m))); continue
        if make_base:
            say(6, label, "記録", "基準を %d 枚撮った（比べていない）: %s" % (n, base)); continue
        shutil.rmtree(diffd, ignore_errors=True)
        rc, out = run([VPY, "-I", os.path.join(PT, "regress.py"), "compare", base, now, "--out", diffd], os.path.join(logd, "6_compare_%s.txt" % m), timeout=600)
        bad = []
        for l in out.splitlines():
            g = re.match(r"(DIFF|MISSING|SIZE)\s+(\S+)", l)
            if g:
                bad.append(g.group(2)[:-4] if g.group(2).endswith(".png") else g.group(2))
        if not bad and (rc or len(re.findall(r"^same\s+", out, re.M)) != n):
            say(6, label, "NG", "比較が完了しませんでした（記録: %s）" % os.path.join(logd, "6_compare_%s.txt" % m))
            continue
        # demo_* も比べる（regress.py が seed=1 を付けて撮るので、乱数も毎回同じ。前は乱数のため demo_* を除いていた）。
        # seed を付ける前に撮った基準では demo_* がちがうので、一度 --rebase で撮り直す
        say(6, label, "NG" if bad else "ok",
            ("ちがう %d 枚: %s（並べた絵: %s）" % (len(bad), "・".join(bad[:6]), diffd) if bad else "%d 枚が基準と同じ" % n)
            + ("。demo_* だけなら、seed を付ける前の基準かもしれない（--rebase で撮り直す）" if bad and all(b.startswith("demo_") for b in bad) else ""))


def uicheck(models, rc_dir, logd):
    # ペア配信（2 体表示）は、1 組だけ。対象のモデルの初めの 2 体（1 体だけなら、同じモデル同士）
    pair = (["kuro", "usagi"] if {"kuro", "usagi"} <= set(models) else [models[0], models[min(1, len(models) - 1)]]) if models else []
    jobs = [("画面の操作 %s" % m, "uicheck.mjs", [m], m) for m in models] + ([("ペア %s + %s" % tuple(pair), "pair_uicheck.mjs", pair, "pair"), ("離れた相方 %s + %s" % tuple(pair), "room_uicheck.mjs", pair, "room")] if pair else [])
    for label, tool, args, name in jobs:
        if not NODE:
            say(7, label, "飛ばし", "node がありません"); continue
        outd = os.path.join(rc_dir, "ui", name)
        rc, out = run([NODE, os.path.join(PT, tool)] + args + [outd], os.path.join(logd, "7_uicheck_%s.txt" % name), timeout=900)
        lines = [l for l in out.splitlines() if l.strip()]
        ng = [l[3:].strip() for l in lines if l.startswith("NG ") and not re.match(r"NG \d+ 件", l)]
        okn = len([l for l in lines if l.startswith("ok ")])
        say(7, label, "NG" if (rc or ng) else "ok", ("NG %d 件: %s" % (len(ng), " / ".join(x[:160] for x in ng[:2])) if ng else "%d 項目 ok" % okn) + "（画面: %s）" % outd)


def main():
    ap = argparse.ArgumentParser(description="公開の前の確かめを、順に走らせて、1 つの表にまとめる")
    ap.add_argument("--quick", action="store_true", help="数秒で終わる物だけ（1〜4）")
    ap.add_argument("--models", help="対象名をカンマ区切りで指定。省略時は同梱の全モデル")
    ap.add_argument("--run-name", help="基準と結果を _release_check/<名前>/ に分ける（例 v2-rc1）")
    ap.add_argument("--rebase", action="store_true", help="64 姿勢の基準を撮り直す")
    o = ap.parse_args()
    try:
        with open(os.path.join(ROOT, "models", "index.json"), encoding="utf-8") as f:
            bundled = [item["name"] for item in json.load(f)["models"]]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        ap.error("models/index.json を確認してください: %s" % exc)
    models = o.models.split(",") if o.models is not None else bundled
    if not models or any(not isinstance(m, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", m) for m in models) or len(set(models)) != len(models):
        ap.error("モデル名には英数字・_・- を使ってください")
    for m in models:
        if not os.path.isfile(os.path.join(ROOT, "models", m, "model.json")):
            sys.exit("models/%s/model.json がありません" % m)
    base, why = kenv.work_base_info()
    rc_dir = os.path.join(base, "_release_check") if base else os.path.join(tempfile.gettempdir(), "keshin2d_release_check")
    if o.run_name:
        if not re.fullmatch(r"[A-Za-z0-9_-]+", o.run_name) or o.run_name.lower() in ("logs", "regress", "ui"):
            ap.error("記録名には英数字・_・- を使い、logs・regress・ui は避けてください")
        rc_dir = os.path.join(rc_dir, o.run_name)
    logd = os.path.join(rc_dir, "logs")
    print("確かめ（%s）: %s。記録: %s\n" % ("--quick" if o.quick else "全部", "・".join(models), rc_dir), flush=True)

    js_syntax()
    check_repo(logd)
    git_hygiene()
    tool_units(logd)
    if VPY and os.path.isfile(VPY):
        rc, out = run([VPY, "-I", os.path.join(PT, "verify_check.py")], os.path.join(logd, "3_verify_check.txt"), timeout=120)
        say(3, "新規制作の検査", "NG" if rc else "ok", out[-300:] if rc else "")
    else:
        say(3, "新規制作の検査", "飛ばし", ".venv がありません")
    calib(models, rc_dir, logd)
    if not o.quick:
        export_compare(models, logd)
        n = procs_count()
        if n == -1:
            say(6, "撮影", "NG", "撮影の処理を確認できません。procs.ps1 の権限を確認してください")
        elif n:     # None（Windows 以外）と 0 は、撮影してよい
            say(6, "撮影", "NG", "始める前に、ほかの撮影の処理が %s 個走っています。終わってから（partsgen/tools/procs.ps1）" % n)
        else:
            regress(models, rc_dir, logd, o.rebase)
            uicheck(models, rc_dir, logd)
            n = procs_count()
            if n is None:
                say(8, "撮影の処理の残り", "飛ばし", "Windows だけ")
            else:
                say(8, "撮影の処理の残り", "ok" if n == 0 else "NG", "%d 個" % n)

    ng = [r for r in RESULTS if r[2] == "NG"]
    skipped = [r for r in RESULTS if r[2] == "飛ばし"]
    print("\n段  確かめ              結果")
    for st, name, state, note in RESULTS:
        print("%2d  %s  %s" % (st, pad(name, 18), state))
    mins = (time.time() - T0) / 60
    recorded = sum(r[2] == "記録" for r in RESULTS)
    head = "NG %d 件" % len(ng) if ng else ("実施分 ok" if skipped or recorded else "全部 ok")
    if skipped or recorded:
        head += "（未実施 %d 件・基準作成のみ %d 件）" % (len(skipped), recorded)
    print("\n%s（%.1f 分。各段の出力: %s）" % (head, mins, logd))
    sys.exit(1 if ng else 0)


if __name__ == "__main__":
    main()
