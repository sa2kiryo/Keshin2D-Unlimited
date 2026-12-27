# -*- coding: utf-8 -*-
"""離れた相方と動かす「部屋」（room.py）が使う、通信の部品（サーバーの土台と、WebSocket の受け渡し）。標準ライブラリだけで動く。"""
import base64, hashlib, http.server, queue, socket, struct, sys, threading


class Server(http.server.ThreadingHTTPServer):
    # Windows の SO_REUSEADDR は、ほかの処理が使っているポートにも重ねて結び付くので、使わない（serve.py と同じ）
    allow_reuse_address = sys.platform != "win32"
    daemon_threads = True
    up = False

    def server_bind(self):
        if sys.platform == "win32" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def serve_forever(self, *a):
        self.up = True
        super().serve_forever(*a)

    def handle_error(self, request, client_address):   # 画面を閉じたときの切断は、知らせない
        if not isinstance(sys.exc_info()[1], OSError):
            super().handle_error(request, client_address)


def hang_up(sock):
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass


def frame(op, data):
    n = len(data)
    return bytes([0x80 | op]) + (bytes([n]) if n < 126 else b"\x7e" + struct.pack(">H", n)) + data


def put(out, data):
    """送る列に入れる。読むのが遅い画面には、古い動きを溜めない"""
    try:
        out.put_nowait(data)
    except queue.Full:
        pass


def accept(h):
    """つなぐ。送る列を返す（bytes = 文、bytearray = 組み立て済みの枠、None = 終わり）。WebSocket でなければ None"""
    key = h.headers.get("Sec-WebSocket-Key")
    if not key:
        h.send_error(400)
        return None
    h.close_connection = True
    ok = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
    h.wfile.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                   "Sec-WebSocket-Accept: %s\r\n\r\n" % ok).encode())
    h.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    out = queue.Queue(maxsize=30)

    def writer():
        try:
            while True:
                m = out.get()
                if m is None:
                    return
                h.connection.sendall(m if isinstance(m, bytearray) else frame(1, m))
        except OSError:
            hang_up(h.connection)   # 送れなくなったら、読む方も終わらせる

    threading.Thread(target=writer, daemon=True).start()
    return out


def read(h, out, got, most):
    """切れるまで読み、文が届くたびに got(文) を呼ぶ。most: 1 通の長さの上限（超えたら切る）"""
    try:
        buf = b""
        while True:
            head = h.rfile.read(2)
            if len(head) < 2:
                break
            fin, op, n = head[0] & 0x80, head[0] & 15, head[1] & 127
            if n == 126:
                n = struct.unpack(">H", h.rfile.read(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", h.rfile.read(8))[0]
            if n > most or not head[1] & 0x80:
                break
            mask, data = h.rfile.read(4), h.rfile.read(n)
            if n:
                pad = (mask * (n // 4 + 1))[:n]
                data = (int.from_bytes(data, "big") ^ int.from_bytes(pad, "big")).to_bytes(n, "big")
            if op == 8:
                break
            if op == 9:
                put(out, bytearray(frame(10, data)))
            elif op in (0, 1):
                buf += data
                if len(buf) > most:
                    break
                if fin:
                    got(buf)
                    buf = b""
    except (OSError, struct.error):
        pass
