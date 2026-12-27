# -*- coding: utf-8 -*-
"""離れた相方が、ペアのサブを自分のカメラで動かす「部屋」（ベータ。serve.py が使う）。設計は docs/ONLINE_DESIGN.md。

- 使う人が「部屋を開く」を押すまで、何も始めない。閉じると、入口も URL も無くなる。
- 相方の入口は、いつもの画面（8770 番）とは別の番号で待つ。いつもの画面は、部屋を開いている間も、外からは見えない。
- インターネットの URL は、cloudflared（各自が入れる。同梱しない）の Quick Tunnel で作る。Cloudflare が「試験と開発用」としている物なので、
  ふだんの配信には、自分のアカウントで作った Tunnel を使えるようにしてある（serve.py の --room-url と --room-port）。
- 入るには、パスワードと、操作画面での「許可する」の両方が要る。入れるのは 1 人だけ。
- **キャラの絵とモデルは、配らない。** 相方に配るのは、FILES に書いた物（カメラを読む部品）と、room_web/ の 4 つだけ。
- 相方から受け取るのは、動きの数字と、表情の名前だけ（motion・face で、作り直してから渡す）。映像と音は、受け取る所が無い。
"""
import atexit, hmac, http.client, http.server, json, math, os, re, secrets, shutil, subprocess, sys, threading, time, urllib.request
import roomnet as net

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WEB = os.path.join(HERE, "room_web")
FILES = ("js/input/camera.js", "js/bodypose.js", "js/presets.js", "js/pair/remote.js",   # 許可した相方に配る物（ほかに、room_web/ の guest.html・guest.js）
         "vendor/mediapipe/tasks-vision", "vendor/mediapipe/face_landmarker")
TYPES = {".js": "text/javascript", ".mjs": "text/javascript", ".wasm": "application/wasm"}
COUNT = 14                   # 動きの数字の数（js/pair/remote.js の KEYS と同じ。partsgen/tools/room_check.py が、つき合わせる）
TRIES, LOCK = 5, 60          # 続けて 5 回まちがえたら、60 秒のあいだ受け付けない
KNOCK, AWAY = 12, 60         # 秒。許可を待つ画面が閉じられたとみなすまで・切れた相方の席を空けるまで
ALONE = 60                   # 秒。操作画面が 1 つも無いまま、これだけたったら、部屋を閉じる（URL の消し忘れを防ぐ）
LETTERS = "abcdefghjkmnpqrstuvwxyz23456789"   # パスワードの文字（読みまちがえやすい i・l・o・0・1 を除く）
QUICK = re.compile(rb"https://([a-z0-9-]+\.trycloudflare\.com)")
OWN = re.compile(r"(https)://([a-z0-9-]+(?:\.[a-z0-9-]+)+)/?|(http)://((?:127\.0\.0\.1|localhost):\d+)/?")   # --room-url に書ける形（http は、この PC の中で試すときだけ）


def find_cloudflared():
    here = os.path.join(HERE, "cloudflared.exe" if sys.platform == "win32" else "cloudflared")
    return here if os.path.isfile(here) else shutil.which("cloudflared")


def tie(proc):
    """この窓がどんな終わり方をしても、cloudflared も一緒に終わるようにする（Windows のジョブ）。URL だけが残ると危ないので"""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes as w

    class Basic(ctypes.Structure):
        _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("flags", w.DWORD), ("c", ctypes.c_size_t), ("d", ctypes.c_size_t),
                    ("e", w.DWORD), ("f", ctypes.c_size_t), ("g", w.DWORD), ("h", w.DWORD)]

    class Limits(ctypes.Structure):
        _fields_ = [("basic", Basic), ("io", ctypes.c_uint64 * 6), ("m", ctypes.c_size_t * 4)]

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = w.HANDLE
    k.CreateJobObjectW.argtypes = [w.LPVOID, w.LPCWSTR]
    k.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD]
    k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    job, lim = k.CreateJobObjectW(None, None), Limits()
    lim.basic.flags = 0x2000   # KILL_ON_JOB_CLOSE
    if not (job and k.SetInformationJobObject(job, 9, ctypes.byref(lim), ctypes.sizeof(lim)) and k.AssignProcessToJobObject(job, int(proc._handle))):
        raise OSError("ジョブを作れませんでした（%d）" % ctypes.get_last_error())
    return job   # 持っている間だけ、つながっている


def num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and abs(v) < 1e9


def motion(m):
    """動きの 1 コマ: { t: 'f', v: [数字 COUNT 個], n: 相方の時計での時刻（ミリ秒） }。値の範囲は、受け取る画面（js/pair/remote.js）が見る"""
    v = m.get("v")
    if isinstance(v, list) and len(v) == COUNT and all(map(num, v)) and num(m.get("n")):
        return {"t": "gf", "v": [round(x, 3) for x in v], "n": round(m["n"])}


def face(m):
    """表情: { t: 'e', x: 名前 }。その名前の表情があるかは、受け取る画面が見る"""
    x = m.get("x")
    if isinstance(x, str) and 0 < len(x) <= 24:
        return {"t": "ge", "x": x}


def dump(m):
    return json.dumps(m, ensure_ascii=False).encode()


class Room:
    """url・port: 自分で用意した Tunnel を使うとき（空なら、cloudflared の Quick Tunnel）"""

    def __init__(self, url="", port=0):
        m = OWN.fullmatch(url) if url else None
        if url and not (m and port):
            raise ValueError("--room-url は、https://名前 の形で、--room-port と一緒に書いてください（この PC の中で試すときは http://127.0.0.1:番号）")
        self.own = (m.group(1) or m.group(3), m.group(2) or m.group(4)) if m else None
        self.port, self.lock = port, threading.RLock()
        self.state, self.scheme, self.host, self.err, self.pw = "closed", "https", "", "", ""
        self.srv = self.proc = self.job = None
        self.run = 0                 # 開くたびに増える。閉じたあとに届いた、前の部屋の知らせを捨てる
        self.ctl, self.left = set(), 0   # つながっている操作画面（送る列）・最後の 1 つが閉じた時刻
        self.setting = None          # 操作画面から相方へ渡す設定の、いちばん新しい文（あとから入った相方に渡す）
        self.clear()
        atexit.register(lambda: self.proc and self.proc.kill())

    def clear(self):
        self.knock = None            # 許可を待っている人の印
        self.guest = None            # 許可した相方の印
        self.out = None              # 相方へ送る列（つながっている間だけ）
        self.sock = None
        self.seen = 0                # 許可待ち・相方を、最後に見た時刻
        self.denied = None
        self.fails, self.until = 0, 0
        self.face = None             # 相方の表情の、いちばん新しい文（操作画面を開き直したときに渡す）

    # ---- 操作画面（いつもの番号の /ws。この PC の、このページからだけ）
    def info(self):
        who, on = "wait" if self.knock else "none" if not self.guest else "in" if self.out else "away", self.state == "open"
        return dump({"t": "room", "state": self.state, "url": "%s://%s/" % (self.scheme, self.host) if on else "", "pw": self.pw if on else "",
                     "guest": who, "err": self.err})

    def send(self, data):
        with self.lock:
            for q in self.ctl:
                net.put(q, data)

    def tell(self):
        self.send(self.info())

    def control(self, h):
        """操作画面をつなぐ（serve.py の /ws）"""
        port = h.server.server_address[1]
        hosts = {"127.0.0.1:%d" % port, "localhost:%d" % port}
        if h.headers.get("Host") not in hosts or h.headers.get("Origin") not in {"http://" + x for x in hosts}:   # ほかのサイトのページが、裏からつなぐのを断る
            return h.send_error(403)
        out = net.accept(h)
        if not out:
            return
        with self.lock:
            self.ctl.add(out)
            net.put(out, self.info())
            if self.out and self.face:
                net.put(out, self.face)

        def got(data):
            try:
                m = json.loads(data)
                t = m["t"]
            except (ValueError, KeyError, TypeError, RecursionError):
                return
            if t == "do":
                self.order(m.get("do"))
            elif t == "s":
                self.setting = data
                guest = self.out
                if guest:
                    net.put(guest, data)
        try:
            net.read(h, out, got, 8192)
        finally:
            net.put(out, None)
            with self.lock:
                self.ctl.discard(out)
                self.left = time.time()

    def order(self, do):
        with self.lock:
            if do == "open" and self.state == "closed":
                self.open()
            elif do == "close":
                self.close()
                self.err = ""
            elif do == "allow" and self.knock:
                self.kick("other")
                self.guest, self.knock, self.seen = self.knock, None, time.time()
            elif do == "deny" and self.knock:
                self.denied, self.knock, self.until = self.knock, None, max(self.until, time.time() + 10)
            elif do == "kick":
                self.kick("out")
            self.tell()

    # ---- 部屋を開く・閉じる
    def open(self):
        self.err, exe = "", None if self.own else find_cloudflared()
        if not self.own and not exe:
            self.err = "nofile"
            return
        self.clear()
        self.run += 1
        self.pw = "".join(secrets.choice(LETTERS) for _ in range(10))
        self.state, self.scheme, self.host = "opening", "https", ""
        try:
            self.srv = net.Server(("127.0.0.1", self.port), Guest)
            self.srv.room, self.srv.files = self, listing()
            if not self.own:
                self.proc = subprocess.Popen([exe, "tunnel", "--no-autoupdate", "--url", "http://127.0.0.1:%d" % self.srv.server_address[1]],
                                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                self.job = tie(self.proc)
        except OSError as e:
            what = "相方の入口（%d 番）を開けませんでした" % self.port if not self.srv else "cloudflared を始められませんでした"
            self.close()
            self.err = "%s: %s" % (what, e)
            return
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        threading.Thread(target=self.tidy, args=(self.run,), daemon=True).start()
        if self.own:
            (self.scheme, self.host), self.state = self.own, "open"
        else:
            threading.Thread(target=self.watch, args=(self.run, self.proc), daemon=True).start()

    def watch(self, run, proc):
        """cloudflared の知らせを読み、URL が使えるようになるのを待つ。終わったら、部屋も閉じる"""
        host, last = "", b""
        for line in proc.stderr:
            m = QUICK.search(line)
            if m and m.group(1) != b"api.trycloudflare.com":
                host = m.group(1).decode()
            if b" ERR " in line:
                last = line
            if host and b"Registered tunnel connection" in line:
                with self.lock:
                    if self.run == run and self.state == "opening" and not self.host:
                        self.host = host
                        threading.Thread(target=self.reach, args=(run, host), daemon=True).start()
        proc.wait()
        with self.lock:
            if self.run == run and self.state != "closed":
                was = self.state
                self.close()
                self.err = "URL が切れました。もう一度「部屋を開く」を押してください。" if was == "open" else "URL を作れませんでした。ネットの接続を確かめて、もう一度押してください。"
                sys.stderr.write("  cloudflared: %s\n" % last.decode("utf-8", "replace").strip())
                self.tell()

    def reach(self, run, host):
        """外から本当に開けるようになってから、URL を見せる（できてすぐは、名前がまだ行きわたっていなくて、開けない）"""
        ok, t0 = False, time.time()
        while not ok and self.run == run and time.time() - t0 < 40:
            time.sleep(3 if time.time() - t0 < 1 else 1.5)
            try:
                with urllib.request.urlopen(urllib.request.Request("https://%s/wait" % host, headers={"User-Agent": "keshin2d"}), timeout=6) as a:
                    ok = a.read(8) == b"gone"
            except (OSError, ValueError, http.client.HTTPException):
                pass
        with self.lock:
            if self.run == run and self.state == "opening":
                self.state = "open"
                self.err = "" if ok else "URL はできましたが、この PC からは、まだ開けません。相方が開けないときは、少し待ってもらってください。"
                self.tell()

    def tidy(self, run):
        """許可を待つ画面が閉じられていたら、待ちを消す。URL が、いつまでもできないとき・操作画面が無くなったときは、部屋を閉じる"""
        t0 = time.time()
        while True:
            time.sleep(1)
            with self.lock:
                if self.run != run or self.state == "closed":
                    return
                if not self.ctl and time.time() - self.left > ALONE:
                    self.close()
                    return
                if self.state == "opening" and time.time() - t0 > 90:
                    self.close()
                    self.err = "URL を作れませんでした。ネットの接続を確かめて、もう一度押してください。"
                    self.tell()
                    return
                if self.knock and time.time() - self.seen > KNOCK:
                    self.knock = None
                    self.tell()

    def kick(self, why):
        self.guest = self.face = None
        self.drop(why)

    def drop(self, why):
        out, sock, self.out, self.sock = self.out, self.sock, None, None
        if out:
            net.put(out, dump({"t": "bye", "why": why}))
            net.put(out, bytearray(net.frame(8, b"\x03\xe8")))
            net.put(out, None)
            threading.Timer(0.5, net.hang_up, [sock]).start()

    def close(self):
        with self.lock:
            if self.state == "closed":
                return
            self.kick("closed")
            self.state, self.host, self.pw, self.knock = "closed", "", "", None
            srv, proc, job, self.srv, self.proc, self.job = self.srv, self.proc, self.job, None, None, None

            def end():
                time.sleep(0.6)   # 「閉じました」が届くのを待つ
                if proc:
                    proc.kill()
                if job:
                    import ctypes
                    ctypes.WinDLL("kernel32").CloseHandle(ctypes.c_void_p(job))
                if srv:
                    if srv.up:
                        srv.shutdown()
                    srv.server_close()
            t = threading.Thread(target=end, daemon=True)
            t.start()
            return t

    # ---- 相方の画面
    def join(self, pw):
        """パスワードを確かめて、許可待ちにする。（印, 断る理由）を返す"""
        with self.lock:
            now = time.time()
            if now < self.until:
                return None, "いまは受け付けていません。%d 秒ほど待ってください。" % (self.until - now + 1)
            if not self.pw or not hmac.compare_digest(pw.encode(), self.pw.encode()):
                self.fails += 1
                if self.fails >= TRIES:
                    self.fails, self.until = 0, now + LOCK
                return None, "パスワードがちがいます。"
            self.fails = 0
            if self.knock or self.guest and (self.out or now - self.seen < AWAY):
                return None, "ほかの人が入っているか、許可を待っています。"
            self.knock, self.seen = secrets.token_urlsafe(32), now
            self.tell()
            return self.knock, ""

    def stand(self, key):
        """この印の人は、いまどうなっているか"""
        with self.lock:
            if key and self.guest and hmac.compare_digest(key, self.guest):
                return "ok"
            if key and self.knock and hmac.compare_digest(key, self.knock):
                self.seen = time.time()
                return "wait"
            return "no" if key and self.denied and hmac.compare_digest(key, self.denied) else "gone"

    def enter(self, h, key):
        out = net.accept(h)
        if not out:
            return
        with self.lock:
            if self.stand(key) != "ok":   # つなぐ間に、退出になった
                net.put(out, None)
                return
            self.drop("other")            # 同じ人が、別のタブで開き直した: 前の方を切る
            self.out, self.sock = out, h.connection
            if self.setting:
                net.put(out, self.setting)
            self.tell()
        spare = [40.0, time.time()]       # 1 秒に 60 通まで（まとまって届く分として、40 通の余裕）

        def got(data):
            now = time.time()
            spare[0], spare[1] = min(40.0, spare[0] + (now - spare[1]) * 60), now
            if spare[0] < 1 or self.out is not out:
                return
            spare[0] -= 1
            try:
                m = json.loads(data)
                m = {"f": motion, "e": face}[m["t"]](m)   # ほかの種類（つながっている印の p など）は、捨てる
            except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
                return
            if m:
                data = dump(m)
                if m["t"] == "ge":
                    self.face = data
                self.send(data)

        h.connection.settimeout(12)       # 相方の画面は、いつも送り続ける。12 秒とだえたら、切れている
        try:
            net.read(h, out, got, 2048)
        finally:
            net.put(out, None)
            with self.lock:
                if self.out is out:
                    self.out, self.sock, self.seen = None, None, time.time()
                    self.tell()


def listing():
    """配ってよい物の一覧（URL → ファイル）。ここに無い URL は、何であっても 404"""
    got = {"/guest.js": os.path.join(WEB, "guest.js")}
    for name in FILES:
        path = os.path.join(ROOT, name)
        for p in [path] if os.path.isfile(path) else [os.path.join(d, f) for d, _, fs in os.walk(path) for f in fs]:
            got["/" + os.path.relpath(p, ROOT).replace(os.sep, "/")] = p
    return got


class Guest(http.server.BaseHTTPRequestHandler):
    """相方の入口"""
    timeout = 20
    server_version, sys_version = "keshin2d", ""

    def reply(self, code, body=b"", kind="text/plain; charset=utf-8", keep="no-store", **more):
        room = self.server.room
        self.send_response(code)
        for k, v in {
            "Content-Type": kind, "Content-Length": str(len(body)), "Cache-Control": keep,
            # ページが、この入口のほかへは、何も送れないようにする
            "Content-Security-Policy": "default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; worker-src blob:; connect-src 'self' %s://%s; "
                                       "img-src data:; media-src 'self' blob:; style-src 'unsafe-inline'; "
                                       "base-uri 'none'; form-action 'none'; frame-ancestors 'none'" % ("wss" if room.scheme == "https" else "ws", room.host),
            "Permissions-Policy": "camera=(self), microphone=()", "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff", "X-Robots-Tag": "noindex", **{k.replace("_", "-"): v for k, v in more.items()},
        }.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def key(self):
        m = re.search(r"(?:^|;\s*)keshin2d_room=([A-Za-z0-9_-]{20,64})(?:;|$)", self.headers.get("Cookie") or "")
        return m.group(1) if m else ""

    def ours(self, need=False):
        """この部屋の URL から来たか。need: Origin が付いていることも要る"""
        room, origin = self.server.room, self.headers.get("Origin")
        return bool(room.host) and self.headers.get("Host") == room.host and (origin == "%s://%s" % (room.scheme, room.host) or origin is None and not need)

    def do_GET(self):
        room, path = self.server.room, self.path.partition("?")[0]
        if not self.ours(path == "/ws"):
            return self.reply(403)
        key = self.key()
        stand = room.stand(key)
        if path == "/wait":
            return self.reply(200, stand.encode())
        if path == "/":
            return self.reply(200, read(os.path.join(WEB, "guest.html" if stand == "ok" else "join.html")), "text/html; charset=utf-8")
        if path == "/join.js":
            return self.reply(200, read(os.path.join(WEB, "join.js")), "text/javascript; charset=utf-8")
        if stand != "ok":
            return self.reply(403)
        if path == "/ws":
            return room.enter(self, key)
        file = self.server.files.get(path)
        if not file:
            return self.reply(404)
        kind = TYPES.get(os.path.splitext(file)[1], "application/octet-stream")
        self.reply(200, read(file), kind, "private, max-age=86400" if path.startswith("/vendor/") else "no-store")   # 重い読み取りの部品だけ、相方のブラウザに覚えさせる

    def do_POST(self):
        room, n = self.server.room, self.headers.get("Content-Length") or ""
        if self.path != "/join" or not self.ours(True) or not n.isdigit() or int(n) > 500:
            return self.reply(403)
        key, why = room.join(self.rfile.read(int(n)).decode("utf-8", "replace"))
        if why:
            return self.reply(401, why.encode())
        self.reply(200, b"wait", Set_Cookie="keshin2d_room=%s; Path=/; %sHttpOnly; SameSite=Strict" % (key, "Secure; " if room.scheme == "https" else ""))

    def log_message(self, fmt, *args):
        pass


def read(path):
    with open(path, "rb") as f:
        return f.read()
