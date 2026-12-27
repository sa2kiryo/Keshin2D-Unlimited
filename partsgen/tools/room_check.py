# -*- coding: utf-8 -*-
"""離れた相方と動かす部屋（ベータ。tools/room.py）の、サーバーの側の確かめ。ブラウザも、インターネットも使わない（127.0.0.1 の中だけ）。

  python partsgen/tools/room_check.py

- 開くまでは何も始めない・許可するまでは合言葉の画面しか配らない・許可しても、キャラの絵や設定は配らない
- パスワードのまちがい・2 人目・ほかのサイトからの接続を断る・こわれた文を捨てる・閉じると入口が無くなる
- cloudflared の代わりに、同じ知らせを出す小さなプログラムを使って、URL を読み取る所も確かめる（本物の cloudflared は動かさない）
"""
import base64, http.client, json, os, re, socket, struct, sys, tempfile, threading, time

sys.dont_write_bytecode = True
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import room as R
import serve

bad = n = 0


def say(ok, text):
    global bad, n
    n += 1
    bad += not ok
    print(("ok " if ok else "NG ") + text)


def free():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class WS:
    """確かめ用の、小さな WebSocket の客"""

    def __init__(self, port, origin, cookie="", host=None):
        self.s = socket.create_connection(("127.0.0.1", port), 5)
        head = ["GET /ws HTTP/1.1", "Host: " + (host or "127.0.0.1:%d" % port), "Upgrade: websocket", "Connection: Upgrade", "Sec-WebSocket-Version: 13",
                "Sec-WebSocket-Key: " + base64.b64encode(os.urandom(16)).decode()] + (["Origin: " + origin] if origin else []) + (["Cookie: " + cookie] if cookie else [])
        self.s.sendall(("\r\n".join(head) + "\r\n\r\n").encode())
        self.f = self.s.makefile("rb")
        self.code = int(self.f.readline().split()[1])
        while self.f.readline().strip():
            pass
        self.got, self.over = [], False
        if self.code == 101:
            threading.Thread(target=self.loop, daemon=True).start()

    def loop(self):
        try:
            while True:
                h = self.f.read(2)
                if len(h) < 2 or h[0] & 15 == 8:
                    break
                k = h[1] & 127
                if k == 126:
                    k = struct.unpack(">H", self.f.read(2))[0]
                self.got.append(json.loads(self.f.read(k)))
        except (OSError, ValueError):
            pass
        self.over = True

    def raw(self, data):
        mask, k = os.urandom(4), len(data)
        self.s.sendall(b"\x81" + (bytes([0x80 | k]) if k < 126 else b"\xfe" + struct.pack(">H", k)) + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def send(self, m):
        self.raw(json.dumps(m).encode())

    def last(self, t):
        return next((m for m in reversed(self.got) if m.get("t") == t), None)

    def wait(self, f, sec=3.0):
        t0 = time.time()
        while time.time() - t0 < sec:
            if f():
                return True
            time.sleep(0.02)
        return bool(f())


def http_(port, path, method="GET", body=None, **head):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        c.request(method, path, body, {k.replace("_", "-"): v for k, v in head.items()})
        r = c.getresponse()
        return r.status, r.read(), dict(r.getheaders())
    except OSError:
        return 0, b"", {}
    finally:
        c.close()


def main():
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    keys = re.search(r"export const KEYS = \[(.*?)\]", open(os.path.join(ROOT, "js", "pair", "remote.js"), encoding="utf-8").read(), re.S).group(1)
    say(len(re.findall(r"'(\w+)'", keys)) == R.COUNT, "動きの数字の数が、js/pair/remote.js の KEYS と同じ（%d 個）" % R.COUNT)
    for u, p in (("http://example.com", 80), ("https://a.example.com/x", 80), ("https://a.example.com", 0), ("javascript:1", 80)):
        try:
            R.Room(u, p)
            say(False, "おかしな --room-url を断る（%s）" % u)
        except ValueError:
            pass
    say(R.Room("https://avatar.example.com", 8771).own == ("https", "avatar.example.com"), "--room-url は、https の名前だけ（この PC の中で試すときは http://127.0.0.1:番号）")

    gate = free()
    room = R.Room("http://127.0.0.1:%d" % gate, gate)
    srv = serve.bind(free())
    srv.room = room
    main_ = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    here, there = "http://127.0.0.1:%d" % main_, "http://127.0.0.1:%d" % gate
    say(http_(main_, "/index.html")[0] == 200 and http_(gate, "/")[0] == 0, "部屋を開くまでは、相方の入口が無い")
    say(WS(main_, "https://evil.example").code == 403 and WS(main_, None).code == 403 and WS(main_, here, host="evil.example").code == 403, "操作画面の接続は、この PC のこのページからだけ")

    ctl = WS(main_, here)
    ctl.wait(lambda: ctl.last("room"))
    say(ctl.last("room") == {"t": "room", "state": "closed", "url": "", "pw": "", "guest": "none", "err": ""}, "つないだだけでは、部屋は閉じたまま")
    ctl.send({"t": "s", "side": 1, "exprs": ["通常", "笑顔"], "cam": None})
    ctl.send({"t": "do", "do": "open"})
    ctl.wait(lambda: ctl.last("room")["state"] == "open")
    info = ctl.last("room")
    pw = info["pw"]
    say(info["url"] == there + "/" and len(pw) == 10, "「部屋を開く」で、URL と、10 文字のパスワードができる")

    st, body, head = http_(gate, "/")
    csp = head.get("Content-Security-Policy", "")
    say(st == 200 and "部屋に入る".encode() in body and "default-src 'none'" in csp and "frame-ancestors 'none'" in csp, "許可する前は、合言葉の画面")
    say(all(http_(gate, p)[0] == 403 for p in ("/guest.js", "/js/input/camera.js", "/vendor/mediapipe/tasks-vision/0.10.14/vision_bundle.mjs", "/models/index.json")), "許可する前は、ほかの物を配らない")
    say(http_(gate, "/", Host="evil.example")[0] == 403 and http_(gate, "/join", "POST", pw)[0] == 403 and http_(gate, "/join", "POST", pw, Origin="https://evil.example")[0] == 403, "ほかの名前・ほかのサイトからは、断る")
    say(WS(gate, there).code == 403, "許可する前は、動きも送れない")
    codes = [http_(gate, "/join", "POST", "x" * 10, Origin=there)[0] for _ in range(R.TRIES)]
    say(codes == [401] * R.TRIES and http_(gate, "/join", "POST", pw, Origin=there)[0] == 401 and room.until > time.time() + 50, "%d 回まちがえると、正しいパスワードでも、しばらく受け付けない" % R.TRIES)
    room.until = 0
    st, _, head = http_(gate, "/join", "POST", pw, Origin=there)
    cookie = head.get("Set-Cookie", "").split(";")[0]
    say(st == 200 and "HttpOnly" in head.get("Set-Cookie", "") and "SameSite=Strict" in head["Set-Cookie"] and ctl.wait(lambda: ctl.last("room")["guest"] == "wait"), "正しいパスワードで、許可待ちになる")
    say(http_(gate, "/join", "POST", pw, Origin=there)[0] == 401 and WS(gate, there, cookie).code == 403 and http_(gate, "/wait", Cookie=cookie)[1] == b"wait", "許可を待つ間は、2 人目も、動きも受け付けない")
    ctl.send({"t": "do", "do": "allow"})
    ctl.wait(lambda: ctl.last("room")["guest"] == "away")
    st, body, _ = http_(gate, "/", Cookie=cookie)
    ok = [http_(gate, p, Cookie=cookie)[0] for p in ("/guest.js", "/js/input/camera.js", "/js/bodypose.js", "/js/presets.js", "/js/pair/remote.js",
                                                    "/vendor/mediapipe/tasks-vision/0.10.14/vision_bundle.mjs", "/vendor/mediapipe/face_landmarker/float16/1/face_landmarker.task")]
    say(st == 200 and "相方の画面".encode() in body and ok == [200] * len(ok), "許可すると、カメラの画面と、読み取りの部品を配る")
    no = [p for p in ("/models/index.json", "/models/usagi/model.json", "/models/kuro/parts/", "/partsgen/chars/usagi/char.json", "/partsgen/chars/usagi/src.png", "/js/avatar.js", "/index.html", "/tools/room.py",
                      "/js/../index.html", "/js/%2e%2e/index.html", "/..%5cREADME.md", "/.git/config", "/js/", "/room_web/guest.js") if http_(gate, p, Cookie=cookie)[0] != 404]
    say(not no, "許可したあとも、キャラの絵・設定・ほかのファイルは配らない" + ("（配った: %s）" % no if no else ""))
    names = " ".join(room.srv.files)
    say(not re.search(r"models|chars|\.png|\.jpg|avatar", names), "配る物の一覧に、キャラの絵とモデルが無い（%d ファイル）" % len(room.srv.files))

    g = WS(gate, there, cookie)
    say(g.code == 101 and g.wait(lambda: g.last("s")) and g.last("s")["exprs"] == ["通常", "笑顔"] and ctl.wait(lambda: ctl.last("room")["guest"] == "in"), "相方がつながり、選べる表情が届く")
    g.send({"t": "f", "v": [0.12345] * R.COUNT, "n": 1000.4, "extra": "x"})
    g.send({"t": "e", "x": "笑顔", "html": "<b>"})
    say(ctl.wait(lambda: ctl.last("ge")) and ctl.last("gf") == {"t": "gf", "v": [0.123] * R.COUNT, "n": 1000} and ctl.last("ge") == {"t": "ge", "x": "笑顔"}, "動きと表情が、決まった項目だけで、操作画面へ届く")
    k = len(ctl.got)
    for d in (b"", b"{", b"[]", b"[[[[", b'"f"', b"\xff\xfe", b'{"t":"f"}', b'{"t":"room","state":"open"}', b'{"t":"do","do":"close"}', b'{"t":"s"}', json.dumps({"t": "f", "v": [1] * (R.COUNT + 1), "n": 1}).encode(),
              json.dumps({"t": "f", "v": ["1"] * R.COUNT, "n": 1}).encode(), json.dumps({"t": "f", "v": [float("nan")] * R.COUNT, "n": 1}).encode(), json.dumps({"t": "f", "v": [True] * R.COUNT, "n": 1}).encode(),
              json.dumps({"t": "e", "x": "あ" * 25}).encode(), b'{"t":"e","x":5}', b'{"t":"p"}'):
        g.raw(d)
    time.sleep(0.4)
    say(len(ctl.got) == k and not g.over and room.state == "open", "こわれた文・知らない種類・操作画面のふりをした文は、捨てる（つながったまま）")
    time.sleep(0.7)
    k = len([m for m in ctl.got if m["t"] == "gf"])
    for i in range(300):
        g.send({"t": "f", "v": [0] * R.COUNT, "n": 2000 + i})
    time.sleep(0.5)
    got = len([m for m in ctl.got if m["t"] == "gf"]) - k
    say(got <= 80, "一度にたくさん送られても、通すのは決まった数まで（300 通のうち %d 通）" % got)
    big = WS(gate, there, cookie)
    say(big.wait(lambda: g.over) and g.last("bye")["why"] == "other", "同じ人が開き直すと、前の画面は終わる")
    big.raw(b"x" * 3000)
    say(big.wait(lambda: big.over) and ctl.wait(lambda: ctl.last("room")["guest"] == "away"), "大きすぎる文を送ると、切る")
    g = WS(gate, there, cookie)
    g.wait(lambda: g.last("s"))
    ctl.send({"t": "do", "do": "kick"})
    say(g.wait(lambda: g.last("bye")) and g.last("bye")["why"] == "out" and http_(gate, "/", Cookie=cookie)[1].find("部屋に入る".encode()) > 0, "「退出してもらう」で切れ、前の許可では戻れない")
    ctl.send({"t": "do", "do": "close"})
    say(ctl.wait(lambda: ctl.last("room")["state"] == "closed") and ctl.last("room")["pw"] == "" and ctl.wait(lambda: http_(gate, "/")[0] == 0, 5), "「部屋を閉じる」で、入口が無くなる")

    # 操作画面が無くなったら、しばらくして閉じる
    R.ALONE = 1
    ctl.send({"t": "do", "do": "open"})
    ctl.wait(lambda: ctl.last("room")["state"] == "open")
    ctl.s.shutdown(socket.SHUT_RDWR)
    say(ctl.wait(lambda: room.state == "closed", 6), "操作画面を閉じたままにすると、部屋も閉じる")
    R.ALONE = 60

    # cloudflared の代わり
    q = R.Room()
    srv.room = q
    ctl = WS(main_, here)
    ctl.wait(lambda: ctl.last("room"))
    R.find_cloudflared = lambda: None
    ctl.send({"t": "do", "do": "open"})
    say(ctl.wait(lambda: ctl.last("room")["err"] == "nofile") and q.state == "closed", "cloudflared が無いときは、開かずに知らせる")
    with tempfile.TemporaryDirectory() as td:
        fake = os.path.join(td, "fake.py")
        with open(fake, "w", encoding="utf-8") as f:
            f.write("import sys,time\nprint('INF Requesting new quick Tunnel on https://api.trycloudflare.com', file=sys.stderr)\n"
                    "print('INF |  https://some-test-words.trycloudflare.com  |', file=sys.stderr)\nprint('INF Registered tunnel connection connIndex=0', file=sys.stderr, flush=True)\ntime.sleep(60)\n")
        R.find_cloudflared = lambda: fake
        popen, seen = R.subprocess.Popen, []
        R.subprocess.Popen = lambda a, **k: seen.append(a) or popen([sys.executable, "-I", a[0]], **k)
        tried = []

        class Answer:   # 外から開けるかの確かめ（reach）の代わり。インターネットへは出ない
            def __enter__(self): return self
            def __exit__(self, *a): pass
            def read(self, k): return b"gone"
        R.urllib.request.urlopen = lambda req, timeout: tried.append(req.full_url) or Answer()
        ctl.send({"t": "do", "do": "open"})
        ok = ctl.wait(lambda: ctl.last("room")["state"] == "open", 15)
        proc = q.proc
        say(ok and ctl.last("room")["url"] == "https://some-test-words.trycloudflare.com/" and tried == ["https://some-test-words.trycloudflare.com/wait"] and seen[0][1:3] == ["tunnel", "--no-autoupdate"], "cloudflared の知らせから URL を読み、開けることを確かめてから見せる")
        proc.kill()
        say(ctl.wait(lambda: ctl.last("room")["state"] == "closed") and "切れました" in ctl.last("room")["err"], "cloudflared が止まると、部屋も閉じて知らせる")
        ctl.send({"t": "do", "do": "open"})
        ctl.wait(lambda: ctl.last("room")["state"] == "open", 15)
        proc = q.proc
        end = q.close()
        end.join(5)
        say(proc.wait(5) is not None, "部屋を閉じると、cloudflared も終わる")
        R.subprocess.Popen = popen
    srv.shutdown()
    srv.server_close()
    print("NG %d 個（%d 項目）" % (bad, n) if bad else "全部 ok（%d 項目）" % n)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
