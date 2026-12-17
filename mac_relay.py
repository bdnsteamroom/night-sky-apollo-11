"""Serves the night sky and Apollo 11 pages on this computer, and passes them
the head movement that AirPods Sender reads.

Usage:     python3 mac_relay.py        (on Windows: py mac_relay.py)
Then open: http://127.0.0.1:8080

AirPods Sender runs only on a Mac. Everything else also works on Windows,
where you look around with the arrow keys or by dragging.
"""
import base64
import hashlib
import json
import math
import os
import socket
import struct
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

OSC_PORT, WEB_PORT = 3001, 8080
HERE = os.path.dirname(os.path.abspath(__file__))
SAT_FILE = os.path.join(HERE, "data", "satellites_cache.json")
SAT_URL = "https://celestrak.org/NORAD/elements/gp.php?GROUP=%s&FORMAT=json"
SAT_HOURS = 6  # CelesTrak asks people not to download more often than every 2 hours
LOCAL_FILES = {
    "/sky": ("web/sky.html", "text/html; charset=utf-8"),
    "/moon": ("web/moon.html", "text/html; charset=utf-8"),
    "/moon/meta.json": ("data/moon/meta.json", "application/json"),
    "/moon/height.bin": ("data/moon/height.bin", "application/octet-stream"),
    "/moon/wide.bin": ("data/moon/wide.bin", "application/octet-stream"),
    "/moon/near.bin": ("data/moon/near.bin", "application/octet-stream"),
    "/moon/audio.json": ("data/moon/audio.json", "application/json"),
    "/moon/sound": ("data/moon/audio.wav", "application/octet-stream"),
    **{f"/moon/sound{n}": (f"data/moon/clip{n}.wav", "application/octet-stream") for n in range(1, 10)},
    "/dock/sound1": ("data/dock/clip1.wav", "application/octet-stream"),
    "/dock/sound2": ("data/dock/clip2.wav", "application/octet-stream"),
    "/dock": ("web/dock.html", "text/html; charset=utf-8"),
    "/dock/meta.json": ("data/dock/meta.json", "application/json"),
    "/dock/moon.jpg": ("data/dock/moon.jpg", "image/jpeg"),
    "/dock/height.bin": ("data/dock/height.bin", "application/octet-stream"),
    "/dock/audio.json": ("data/dock/audio.json", "application/json"),
    "/dock/clip1.wav": ("data/dock/clip1.wav", "audio/wav"),
    "/dock/clip2.wav": ("data/dock/clip2.wav", "audio/wav"),
}
HOME = """<!DOCTYPE html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Night sky and Apollo 11</title><style>body{margin:0;min-height:100vh;display:grid;place-content:center;gap:14px;
padding:24px;background:#0a0f1c;color:#eef2f8;font:17px/1.5 system-ui,sans-serif}h1{margin:0 0 6px;font-size:26px}
a{display:block;padding:14px 20px;border:1px solid #46536b;border-radius:8px;color:inherit;text-decoration:none}
a:hover,a:focus-visible{background:#1b2740;border-color:#ffd166}b{display:block;color:#ffd166}</style>
<h1>Where would you like to look?</h1>
<a href="/sky"><b>Night sky</b>Stars, planets and satellites over Barcelona now</a>
<a href="/moon"><b>Apollo 11 landing</b>From Columbia all the way down to the Moon</a>
<a href="/dock"><b>Apollo 11 docking</b>Eagle returns to Columbia in lunar orbit</a></html>"""
sat_lock = threading.Lock()
sat_tried = 0.0
clients = set()
lock = threading.Lock()
last_data = 0.0


def read_ypr(packet):
    """Returns (yaw, pitch, roll) from an OSC message, or None."""
    try:
        end = packet.index(b"\0")
        types_at = (end + 4) & ~3
        types_end = packet.index(b"\0", types_at)
        if packet[:1] != b"/" or packet[types_at:types_end] != b",fff":
            return None
        values = struct.unpack_from(">fff", packet, (types_end + 4) & ~3)
    except (ValueError, struct.error):
        return None
    return values if all(map(math.isfinite, values)) else None


def ws_frame(text):
    data = text.encode()
    return bytes([0x81, len(data)]) + data  # always shorter than 126 bytes


def osc_loop(udp):
    global last_data
    while True:
        values = read_ypr(udp.recv(512))
        if not values:
            continue
        if time.time() - last_data > 3:
            print("Receiving head data")
        last_data = time.time()
        frame = ws_frame("%.2f,%.2f,%.2f" % values)
        with lock:
            targets = list(clients)
        for c in targets:
            try:
                c.sendall(frame)
            except OSError:
                with lock:
                    clients.discard(c)


def satellites():
    """Orbits of bright satellites and space stations, kept on disk between downloads."""
    global sat_tried
    with sat_lock:
        try:
            with open(SAT_FILE) as f:
                saved = json.load(f)
        except (OSError, ValueError):
            saved = None
        age = (time.time() - saved["time"]) / 3600 if saved else None
        # After a failed download, wait 10 minutes before asking again
        if (age is None or age > SAT_HOURS) and time.time() - sat_tried > 600:
            sat_tried = time.time()
            try:
                found = []
                for group in ("stations", "visual"):
                    out = subprocess.run(["curl", "-fsSL", "--max-time", "20", SAT_URL % group],
                                         capture_output=True, check=True).stdout
                    found += json.loads(out)
                saved, age = {"time": time.time(), "satellites": found}, 0.0
                os.makedirs(os.path.dirname(SAT_FILE), exist_ok=True)
                with open(SAT_FILE, "w") as f:
                    json.dump(saved, f)
                print(f"Downloaded {len(found)} satellite orbits from CelesTrak")
            except (OSError, ValueError, subprocess.CalledProcessError) as e:
                detail = getattr(e, "stderr", None)
                print("Could not download satellites:", detail.decode().strip() if detail else e)
        if not saved:
            return None
        return json.dumps({"age_hours": age, "satellites": saved["satellites"]}).encode()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, kind, body):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def local(self):
        """Only this Mac's own page may use the relay."""
        origin = self.headers.get("Origin")
        hosts = (f"127.0.0.1:{WEB_PORT}", f"localhost:{WEB_PORT}")
        return self.headers.get("Host") in hosts and (
            origin is None or origin in ["http://" + h for h in hosts])

    def do_GET(self):
        if not self.local():
            return self.reply(403, "text/plain", b"Not allowed")
        if self.headers.get("Upgrade", "").lower() == "websocket":
            return self.websocket()
        if self.path in LOCAL_FILES:
            name, kind = LOCAL_FILES[self.path]
            try:
                with open(os.path.join(HERE, name), "rb") as f:
                    return self.reply(200, kind, f.read())
            except OSError:
                return self.reply(404, "text/plain", f"{name} was not found".encode())
        if self.path == "/satellites.json":
            body = satellites()
            if body:
                return self.reply(200, "application/json", body)
            return self.reply(502, "text/plain", b"CelesTrak could not be reached. Trying again later.")
        if self.path == "/":
            return self.reply(200, "text/html; charset=utf-8", HOME.encode())
        self.reply(404, "text/plain", b"Not found")

    def websocket(self):
        key = self.headers.get("Sec-WebSocket-Key", "") + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
        accept = base64.b64encode(hashlib.sha1(key.encode()).digest()).decode()
        self.wfile.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
                          f"Connection: Upgrade\r\nSec-WebSocket-Accept: {accept}\r\n\r\n").encode())
        self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        with lock:
            clients.add(self.connection)
        try:
            while True:  # the page sends nothing except a close frame
                data = self.connection.recv(256)
                if not data or data[0] & 0x0F == 8:
                    break
        except OSError:
            pass
        with lock:
            clients.discard(self.connection)
        self.close_connection = True


if __name__ == "__main__":
    if sys.argv[1:] in (["-h"], ["--help"]):
        sys.exit(__doc__)
    udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        udp.bind(("127.0.0.1", OSC_PORT))
        web = ThreadingHTTPServer(("127.0.0.1", WEB_PORT), Handler)
    except OSError as e:
        sys.exit(f"Could not start: {e}. Is another copy already running?")
    web.daemon_threads = True
    threading.Thread(target=osc_loop, args=(udp,), daemon=True).start()
    print(f"Night sky: http://127.0.0.1:{WEB_PORT}/sky\n"
          f"Landing:   http://127.0.0.1:{WEB_PORT}/moon\n"
          f"Docking:   http://127.0.0.1:{WEB_PORT}/dock\n"
          "Ctrl+C stops.")
    try:
        web.serve_forever()
    except KeyboardInterrupt:
        print()
