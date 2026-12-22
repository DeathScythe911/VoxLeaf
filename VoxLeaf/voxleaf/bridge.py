"""Short-lived encrypted chapter transfer, independent of the private desktop API."""

import base64, json, secrets, socket, threading, time
from http.server import BaseHTTPRequestHandler, HTTPServer
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

active = {}


def start(uid, bid, meta, paths):
    key = secrets.token_bytes(16)
    aes = AESGCM(key)
    token = base64.urlsafe_b64encode(key).decode().rstrip("=")
    ip = address()
    session = {"book": bid, "end": time.monotonic() + 600, "result": None, "meta": meta}

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(5)
            super().setup()

        def log_message(self, *args):
            pass

        def do_POST(self):
            try:
                n = int(self.headers.get("Content-Length", "0"))
                if not 28 <= n <= 16384:
                    raise ValueError()
                msg = self.rfile.read(n)
                cmd = json.loads(aes.decrypt(msg[:12], msg[12:], b"request"))
                if active.get(uid) is not session or time.monotonic() > session["end"]:
                    raise ValueError()
                idx = int(cmd["part"])
                if idx == -1:
                    raw = json.dumps(meta).encode()
                elif idx == -2:
                    if session["result"] is not None:
                        raise ValueError()
                    session["result"] = cmd
                    raw = b"ok"
                elif 0 <= idx < len(paths):
                    raw = paths[idx].read_bytes()
                else:
                    raise ValueError()
                iv = secrets.token_bytes(12)
                data = iv + aes.encrypt(iv, raw, msg[:12])
            except Exception:
                self.send_error(400)
                return
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    server = HTTPServer((ip, 0), Handler)
    server.timeout = 0.5
    active[uid] = session

    def serve():
        with server:
            while session is active.get(uid) and time.monotonic() < session["end"]:
                server.handle_request()
        if active.get(uid) is session:
            active.pop(uid, None)

    threading.Thread(target=serve, daemon=True).start()
    return {"address": f"{ip}:{server.server_port}", "key": token}


def address():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.connect(("192.0.2.1", 9))
        ip = sock.getsockname()[0]
    if not __import__("ipaddress").ip_address(ip).is_private:
        raise ValueError("Use a private Wi-Fi connection")
    return ip
