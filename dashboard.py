"""Web page for the viewer: live picture, check a picture, movement history, event log.

Run `python dashboard.py` next to client.py and open http://127.0.0.1:8000
"""
import argparse
import base64
import io
import json
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

from PIL import Image

import events
import history
from protocol import load_secret
from signature import check_signature, load_public
from verify import examine

MAX_UPLOAD = 10_000_000
MAX_PIXELS = 16_000_000
SHOWN = 24  # newest history pictures listed on the page
WEB = Path(__file__).parent / "web"
FILES = {"/": ("index.html", "text/html; charset=utf-8"),
         "/style.css": ("style.css", "text/css; charset=utf-8"),
         "/app.js": ("app.js", "text/javascript; charset=utf-8")}


def png_data_url(img):
    buffer = io.BytesIO()
    Image.fromarray(img).save(buffer, "PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()


class Server(ThreadingHTTPServer):
    # on Windows "reuse" lets a second dashboard take the same port without any error
    allow_reuse_address = os.name != "nt"


def make_server(port, folder, public, secret):
    latest = Path(folder) / "filenameDec.png"
    log = os.path.join(folder, "events.db")
    saved = os.path.join(folder, "history")

    class Handler(BaseHTTPRequestHandler):
        timeout = 10

        def reply(self, status, body, content_type="application/json"):
            if not isinstance(body, bytes):
                body = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")  # no embedding elsewhere
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; img-src 'self' blob: data:; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(body)

        def local_request(self):
            # a web page elsewhere can point its own name at 127.0.0.1; refuse that
            port = self.server.server_port
            if self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}"):
                return True
            self.reply(403, {"error": "Open the dashboard at http://127.0.0.1"})
            return False

        def do_GET(self):
            if not self.local_request():
                return
            if self.path in FILES:
                name, content_type = FILES[self.path]
                return self.reply(200, (WEB / name).read_bytes(), content_type)
            if self.path.startswith("/history/"):
                name = self.path[len("/history/"):]
                if history.NAME.fullmatch(name):  # digits only, so no other file can be asked for
                    try:
                        return self.reply(200, (Path(saved) / name).read_bytes(), "image/png")
                    except OSError:
                        pass
                return self.reply(404, {"error": "Not found"})
            if self.path not in ("/api/status", "/api/status?people", "/latest.png"):
                return self.reply(404, {"error": "Not found"})
            try:
                received = latest.stat().st_mtime
                data = latest.read_bytes()
            except OSError:  # no picture yet, or being replaced right now
                data = None
            if self.path == "/latest.png":
                if data is None:
                    return self.reply(404, {"error": "No picture yet"})
                return self.reply(200, data, "image/png")
            picture = None
            if data is not None:
                taken = check_signature(io.BytesIO(data), public)
                # age since arrival uses this computer's clock only; the camera's may differ
                picture = {"genuine": taken is not None, "taken_ms": taken,
                           "received": received, "age": max(0, time.time() - received)}
            kept = history.times(saved)
            if self.path.endswith("?people"):
                # shortcut: reads every label on each refresh, index them if the history gets slow
                kept = [t for t in kept if history.label(saved, t) == "person"]
            self.reply(200, {"picture": picture, "events": events.recent(log),
                             "history": [{"taken": t, "label": history.label(saved, t)} for t in kept[:SHOWN]],
                             "history_total": len(kept)})

        def do_POST(self):
            if not self.local_request():
                return
            if self.path != "/api/verify":
                return self.reply(404, {"error": "Not found"})
            # other websites cannot send this type without permission, which we never give
            if self.headers.get("Content-Type") != "application/octet-stream":
                return self.reply(415, {"error": "Unsupported upload"})
            try:
                length = int(self.headers.get("Content-Length", ""))
            except ValueError:
                length = -1
            if not 0 < length <= MAX_UPLOAD:
                return self.reply(413, {"error": "Choose a picture smaller than 10 MB."})
            data = self.rfile.read(length)
            try:
                with Image.open(io.BytesIO(data)) as picture:
                    if picture.width * picture.height > MAX_PIXELS:
                        return self.reply(413, {"error": "That picture has too many pixels."})
                result = examine(data, public, secret)
            except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
                return self.reply(400, {"error": "That file is not a readable picture. Choose a PNG or JPEG."})
            if result["map"] is not None:
                result["map"] = png_data_url(result["map"])
            name = unquote(self.headers.get("X-File-Name", "picture"))[:80]
            events.record(log, "checked", f"Checked {name}: {result['verdict']}")
            self.reply(200, result)

        def log_message(self, *args):
            pass

    return Server(("127.0.0.1", port), Handler)


def main():
    parser = argparse.ArgumentParser(description="Local dashboard for the viewer.")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--public", default="signing.pub")
    parser.add_argument("--secret", default="secret.key")
    parser.add_argument("--folder", default="Downloads")
    args = parser.parse_args()
    secret = load_secret(args.secret) if os.path.exists(args.secret) else None
    public = load_public(args.public)
    try:
        server = make_server(args.port, args.folder, public, secret)
    except OSError as err:
        raise SystemExit(f"Cannot use port {args.port} (is the dashboard already running?): {err}")
    with server:
        print(f"Dashboard: http://127.0.0.1:{server.server_port}")
        server.serve_forever()


if __name__ == "__main__":
    main()
