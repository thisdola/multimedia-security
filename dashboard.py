"""Web page for the viewer: live picture, check a picture, movement history, event log.

Run `python dashboard.py` next to client.py and open http://127.0.0.1:8000
"""
import argparse
import base64
import csv
import datetime
import io
import json
import os
import time
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
from urllib.parse import parse_qs, unquote, urlsplit

from PIL import Image

import events
import history
from protocol import load_secret
from signature import check_signature, load_public
from verify import examine

CAMERA = re.compile(r"[A-Za-z0-9._-]{1,80}")  # a camera's folder name, as client.py makes it
MAX_UPLOAD = 10_000_000
MAX_PIXELS = 16_000_000
ROTATIONS_FILE = "camera-rotations.json"  # {camera folder: degrees clockwise} for how the pictures are shown
TURNS = (90, 180, 270)
NAMES_FILE = "camera-names.json"  # in the folder of the cameras: {camera folder: name shown}
MAX_NAME = 40
MAX_DELETE = 500  # pictures in one delete request
MAX_EXPORT = 500_000_000  # bytes of pictures in one export; the zip is built in memory
SHOWN = 24  # newest history pictures listed on the page
WEB = Path(__file__).parent / "web"
FILES = {"/": ("index.html", "text/html; charset=utf-8"),
         "/style.css": ("style.css", "text/css; charset=utf-8"),
         "/app.js": ("app.js", "text/javascript; charset=utf-8")}


def png_data_url(img):
    buffer = io.BytesIO()
    Image.fromarray(img).save(buffer, "PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()


def history_of(folder, sources, people):
    """(capture time, camera) of the saved pictures of these cameras, newest first."""
    kept = sorted(((t, c) for c in sources for t in history.times(os.path.join(folder, c, "history"))), reverse=True)
    if people:
        # shortcut: reads every label on each call, index them if the history gets slow
        kept = [(t, c) for t, c in kept if history.label(os.path.join(folder, c, "history"), t) == "person"]
    return kept


def read_settings(folder, file, valid):
    """A {camera folder: value} file of the dashboard. Anything unreadable counts as none."""
    try:
        data = json.loads(Path(folder, file).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {c: v for c, v in data.items() if valid(v)} if isinstance(data, dict) else {}


def read_names(folder):
    """The names given to cameras, by camera folder."""
    return read_settings(folder, NAMES_FILE, lambda v: isinstance(v, str))


def read_rotations(folder):
    """How far each camera's pictures are turned when shown, clockwise."""
    return read_settings(folder, ROTATIONS_FILE, lambda v: type(v) is int and v in TURNS)


def save_settings(folder, file, data):
    """Write a settings file in one step. False if Windows refuses because it is being read."""
    path = Path(folder, file)
    try:
        path.with_suffix(".tmp").write_text(json.dumps(data), encoding="utf-8")
        os.replace(path.with_suffix(".tmp"), path)
    except OSError:
        return False
    return True


def remove_picture(folder, cam, taken):
    """Delete a saved picture and its label: "ok", "missing" or "busy" (Windows refuses while it is read)."""
    base = os.path.join(folder, cam, "history", str(taken))  # a number and a listed camera only
    try:
        os.remove(base + ".png")
    except FileNotFoundError:
        return "missing"
    except OSError:
        return "busy"
    try:
        os.remove(base + ".txt")
    except OSError:  # no label, or in use: the picture is gone, the label is not shown without it
        pass
    return "ok"


def export_zip(folder, kept):
    """The saved pictures byte for byte (so they can still be checked), and a list of them. None if too big."""
    paths = [(t, c, os.path.join(folder, c, "history", f"{t}.png")) for t, c in kept]
    try:
        if sum(os.stat(path).st_size for _, _, path in paths) > MAX_EXPORT:
            return None
    except OSError:  # one was deleted just now; the next try sees the new list
        return None
    table = io.StringIO()
    writer = csv.writer(table)
    writer.writerow(["file", "camera", "taken_ms", "taken_utc", "seen (not signed)"])
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as archive:  # pictures are already compressed
        for t, c, path in paths:
            try:
                data = Path(path).read_bytes()
            except OSError:  # removed by the clean-up meanwhile
                continue
            name = f"{c}/{t}.png" if c else f"{t}.png"
            archive.writestr(name, data)
            when = datetime.datetime.fromtimestamp(t / 1000, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            writer.writerow([name, c, t, when, history.label(os.path.join(folder, c, "history"), t) or ""])
        archive.writestr("pictures.csv", table.getvalue())
    return out.getvalue()


class Server(ThreadingHTTPServer):
    # on Windows "reuse" lets a second dashboard take the same port without any error
    allow_reuse_address = os.name != "nt"


def cameras(folder):
    """Folder names of the cameras client.py has received from. [""] is the folder itself (one camera)."""
    try:
        found = sorted(d.name for d in Path(folder).iterdir() if CAMERA.fullmatch(d.name) and d.is_dir()
                       and ((d / "filenameDec.png").exists() or (d / "history").is_dir()))
    except OSError:
        found = []
    return found or [""]


def make_server(port, folder, public, secret):
    log = os.path.join(folder, "events.db")

    def picture_of(latest):
        """The newest picture's bytes and what we know about it, or (None, None)."""
        try:
            received = latest.stat().st_mtime
            data = latest.read_bytes()
        except OSError:  # no picture yet, or being replaced right now
            return None, None
        taken = check_signature(io.BytesIO(data), public)
        # age since arrival uses this computer's clock only; the camera's may differ
        return data, {"genuine": taken is not None, "taken_ms": taken,
                      "received": received, "age": max(0, time.time() - received)}

    class Handler(BaseHTTPRequestHandler):
        timeout = 10

        def reply(self, status, body, content_type="application/json", headers=()):
            if not isinstance(body, bytes):
                body = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            for name, value in headers:
                self.send_header(name, value)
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
            url = urlsplit(self.path)
            if url.path in FILES:
                name, content_type = FILES[url.path]
                return self.reply(200, (WEB / name).read_bytes(), content_type)
            query = parse_qs(url.query, keep_blank_values=True)
            known = cameras(folder)
            cam = query.get("cam", [known[0]])[0]
            if cam not in known:  # only a folder client.py made, so no other path can be asked for
                return self.reply(404, {"error": "Not found"})
            latest = Path(folder, cam, "filenameDec.png")
            saved = os.path.join(folder, cam, "history")
            if url.path.startswith("/history/"):
                name = url.path[len("/history/"):]
                if history.NAME.fullmatch(name):  # digits only, so no other file can be asked for
                    try:
                        return self.reply(200, (Path(saved) / name).read_bytes(), "image/png")
                    except OSError:
                        pass
                return self.reply(404, {"error": "Not found"})
            if url.path not in ("/api/status", "/latest.png", "/api/export"):
                return self.reply(404, {"error": "Not found"})
            if url.path == "/latest.png":
                data, _ = picture_of(latest)
                if data is None:
                    return self.reply(404, {"error": "No picture yet"})
                return self.reply(200, data, "image/png")
            # the history of the camera shown, or with ?filter= of all cameras or one chosen
            chosen = query.get("filter", [None if url.path == "/api/status" else "all"])[0]
            if chosen is not None and chosen != "all" and chosen not in known:
                return self.reply(404, {"error": "Not found"})
            sources = [cam] if chosen is None else known if chosen == "all" else [chosen]
            kept = history_of(folder, sources, "people" in query)
            if url.path == "/api/export":
                if not kept:
                    return self.reply(404, {"error": "There are no pictures to export."})
                data = export_zip(folder, kept)
                if data is None:
                    return self.reply(413, {"error": "Too many pictures to export at once. Choose one camera."})
                stamp = time.strftime("%Y%m%d-%H%M%S")
                label = "people" if "people" in query else "pictures"
                return self.reply(200, data, "application/zip", [(
                    "Content-Disposition", f'attachment; filename="{label}-{chosen}-{stamp}.zip"')])
            # shortcut: checks every camera's signature on each refresh, cache by file time for many cameras
            names = read_names(folder)
            turns = read_rotations(folder)
            overview = [{"name": c, "label": names.get(c), "rotation": turns.get(c, 0),
                         "picture": picture_of(Path(folder, c, "filenameDec.png"))[1]} for c in known]
            self.reply(200, {"camera": cam, "cameras": overview,
                             "picture": next(o["picture"] for o in overview if o["name"] == cam),
                             "events": events.recent(log),
                             "history": [{"taken": t, "camera": c,
                                          "label": history.label(os.path.join(folder, c, "history"), t)}
                                         for t, c in kept[:SHOWN]],
                             "history_total": len(kept)})

        def do_POST(self):
            if not self.local_request():
                return
            if self.path not in ("/api/verify", "/api/delete", "/api/rename", "/api/rotate"):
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
            if self.path == "/api/delete":
                return self.delete(data)
            if self.path == "/api/rename":
                return self.rename(data)
            if self.path == "/api/rotate":
                return self.rotate(data)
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

        def rename(self, data):
            """Give a camera the name shown on the dashboard, or an empty name to go back to its address."""
            try:
                request = json.loads(data)
                cam, name = request["camera"], request["name"]
                if cam not in cameras(folder) or not isinstance(name, str):
                    raise ValueError
                name = " ".join(name.split())  # no stray spaces, tabs or line breaks
                if len(name) > MAX_NAME or not name.isprintable():
                    raise ValueError
            except (ValueError, KeyError, TypeError):
                return self.reply(400, {"error": f"Choose a name of up to {MAX_NAME} letters."})
            names = read_names(folder)
            if name and any(other.casefold() == name.casefold() for c, other in names.items() if c != cam):
                return self.reply(409, {"error": "Another camera already has that name."})
            if name:
                names[cam] = name
            else:
                names.pop(cam, None)
            if not save_settings(folder, NAMES_FILE, names):
                return self.reply(409, {"error": "Could not save the name. Try again."})
            events.record(log, "renamed", f'Camera {cam or "1"} is now called "{name}"' if name
                          else f'Camera {cam or "1"} is called by its address again')
            self.reply(200, {"name": name or None})

        def rotate(self, data):
            """Show a camera's pictures turned clockwise by 90, 180 or 270 degrees, or 0 for as taken.
            Only how they are shown: the saved files are never changed, so their signatures stay valid."""
            try:
                request = json.loads(data)
                cam, degrees = request["camera"], request["degrees"]
                if cam not in cameras(folder) or type(degrees) is not int or degrees not in (0, *TURNS):
                    raise ValueError
            except (ValueError, KeyError, TypeError):
                return self.reply(400, {"error": "Choose 0, 90, 180 or 270 degrees."})
            turns = read_rotations(folder)
            if degrees:
                turns[cam] = degrees
            else:
                turns.pop(cam, None)
            if not save_settings(folder, ROTATIONS_FILE, turns):
                return self.reply(409, {"error": "Could not save the turn. Try again."})
            events.record(log, "rotated", f'Pictures of camera {cam or "1"} are shown turned {degrees} degrees' if degrees
                          else f'Pictures of camera {cam or "1"} are shown as taken')
            self.reply(200, {"degrees": degrees})

        def delete(self, data):
            """Delete saved pictures (and their labels): one as {camera, taken}, or {pictures: [...]}. Permanent."""
            try:
                request = json.loads(data)
                many = isinstance(request, dict) and "pictures" in request
                items = request["pictures"] if many else [request]
                if not isinstance(items, list) or not 0 < len(items) <= MAX_DELETE:
                    raise ValueError
                known = cameras(folder)
                wanted = {}  # a set of (camera, time), so a repeat counts once
                for item in items:
                    cam, taken = item["camera"], item["taken"]
                    if cam not in known or type(taken) is not int or taken < 0:
                        raise ValueError
                    wanted[cam, taken] = None
            except (ValueError, KeyError, TypeError):  # nothing is deleted unless the whole request is good
                return self.reply(400, {"error": "Not a saved picture."})
            results = [remove_picture(folder, cam, taken) for cam, taken in wanted]
            if not many and results[0] != "ok":
                return self.reply(*(404, {"error": "That picture is already gone."}) if results[0] == "missing"
                                  else (409, {"error": "The picture is in use. Try again in a moment."}))
            deleted = [pair for pair, result in zip(wanted, results) if result == "ok"]
            if len(deleted) == 1:
                (cam, taken), = deleted
                events.record(log, "deleted", f"Deleted the picture from {taken}" + (f" of {cam}" if cam else ""))
            elif deleted:  # the times make the line differ from an earlier one, which would be skipped
                times = sorted(taken for _, taken in deleted)
                events.record(log, "deleted", f"Deleted {len(deleted)} pictures taken {times[0]} to {times[-1]}")
            if not many:
                return self.reply(200, {"deleted": True})
            self.reply(200, {"deleted": len(deleted), "missing": results.count("missing"),
                             "busy": results.count("busy")})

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
