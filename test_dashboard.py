import csv
import http.client
import io
import json
import os
import tempfile
import threading
import time
import unittest
import zipfile
from unittest import mock

import numpy as np
from PIL import Image
from PIL.PngImagePlugin import PngInfo
from skimage import data

import events
from client import replace_when_free
from dashboard import MAX_UPLOAD, make_server
from server_enchanced import prepare_image
from signature import create_keys, load_private, load_public

SECRET = os.urandom(32)
UPLOAD = {"Content-Type": "application/octet-stream"}


class DashboardTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        create_keys(self.path("signing.key"), self.path("signing.pub"))
        Image.fromarray(data.astronaut()).save(self.path("raw.png"))
        self.genuine = prepare_image(self.path("raw.png"), SECRET, load_private(self.path("signing.key")))
        self.server = make_server(0, self.dir, load_public(self.path("signing.pub")), SECRET)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def path(self, name):
        return os.path.join(self.dir, name)

    def request(self, method, url, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)
        self.addCleanup(connection.close)
        connection.request(method, url, body, headers or {})
        response = connection.getresponse()
        payload = response.read()
        if response.headers["Content-Type"] == "application/json":
            payload = json.loads(payload)
        return response.status, payload

    def test_live_picture(self):
        self.assertIsNone(self.request("GET", "/api/status")[1]["picture"])
        with open(self.path("filenameDec.png"), "wb") as f:
            f.write(self.genuine)
        self.assertTrue(self.request("GET", "/api/status")[1]["picture"]["genuine"])
        self.assertEqual(self.request("GET", "/latest.png")[1], self.genuine)

    def test_history_is_listed_and_served(self):
        self.assertEqual(self.request("GET", "/api/status")[1]["history"], [])
        os.makedirs(self.path("history"))
        for name in ("1000.png", "2000.png"):
            with open(os.path.join(self.path("history"), name), "wb") as f:
                f.write(self.genuine)
        status = self.request("GET", "/api/status")[1]
        self.assertEqual((status["history"], status["history_total"]),
                         ([{"taken": 2000, "camera": "", "label": None}, {"taken": 1000, "camera": "", "label": None}], 2))
        with open(os.path.join(self.path("history"), "1000.txt"), "w") as f:
            f.write("person")
        status = self.request("GET", "/api/status?people")[1]
        self.assertEqual((status["history"], status["history_total"]), ([{"taken": 1000, "camera": "", "label": "person"}], 1))
        self.assertEqual(self.request("GET", "/history/1000.png")[1], self.genuine)
        for url in ["/history/3.png", "/history/../signing.key", "/history/..%2Fsigning.key", "/history/"]:
            self.assertEqual(self.request("GET", url)[0], 404)

    def test_several_cameras_are_listed_and_chosen(self):
        for name in ("10.0.0.5_5555", "10.0.0.6_5555"):
            os.makedirs(os.path.join(self.path(name), "history"))
        with open(os.path.join(self.path("10.0.0.6_5555"), "filenameDec.png"), "wb") as f:
            f.write(self.genuine)
        with open(os.path.join(self.path("10.0.0.5_5555"), "history", "1000.png"), "wb") as f:
            f.write(self.genuine)
        status = self.request("GET", "/api/status")[1]
        self.assertEqual([c["name"] for c in status["cameras"]], ["10.0.0.5_5555", "10.0.0.6_5555"])
        self.assertEqual((status["camera"], status["picture"], status["history_total"]),
                         ("10.0.0.5_5555", None, 1))
        status = self.request("GET", "/api/status?cam=10.0.0.6_5555")[1]
        self.assertTrue(status["picture"]["genuine"])
        self.assertEqual(status["history_total"], 0)
        self.assertEqual(self.request("GET", "/latest.png?cam=10.0.0.6_5555")[1], self.genuine)
        self.assertEqual(self.request("GET", "/history/1000.png?cam=10.0.0.5_5555")[1], self.genuine)
        # history of all cameras, newest first, or of one chosen camera
        for name, times in (("10.0.0.5_5555", (1000, 3000)), ("10.0.0.6_5555", (2000,))):
            os.makedirs(os.path.join(self.path(name), "history"), exist_ok=True)
            for taken in times:
                with open(os.path.join(self.path(name), "history", f"{taken}.png"), "wb") as f:
                    f.write(self.genuine)
        with open(os.path.join(self.path("10.0.0.6_5555"), "history", "2000.txt"), "w") as f:
            f.write("person")
        everything = self.request("GET", "/api/status?filter=all")[1]
        self.assertEqual([(h["taken"], h["camera"]) for h in everything["history"]],
                         [(3000, "10.0.0.5_5555"), (2000, "10.0.0.6_5555"), (1000, "10.0.0.5_5555")])
        self.assertEqual(everything["history_total"], 3)
        one = self.request("GET", "/api/status?filter=10.0.0.6_5555")[1]
        self.assertEqual([h["taken"] for h in one["history"]], [2000])
        people = self.request("GET", "/api/status?filter=all&people")[1]
        self.assertEqual([(h["taken"], h["label"]) for h in people["history"]], [(2000, "person")])
        for url in ["/api/status?cam=..", "/api/status?cam=history", "/api/status?filter=..", "/api/status?filter=x", "/latest.png?cam=..%2F..", "/history/1000.png?cam=x"]:
            self.assertEqual(self.request("GET", url)[0], 404)

    def test_history_is_exported_as_a_zip_of_the_signed_pictures(self):
        for name, times in (("10.0.0.5_5555", (1000, 3000)), ("10.0.0.6_5555", (2000,))):
            os.makedirs(os.path.join(self.path(name), "history"))
            for taken in times:
                with open(os.path.join(self.path(name), "history", f"{taken}.png"), "wb") as f:
                    f.write(self.genuine)
        with open(os.path.join(self.path("10.0.0.6_5555"), "history", "2000.txt"), "w") as f:
            f.write("person")

        def export(url):
            status, body = self.request("GET", url)
            return status, (zipfile.ZipFile(io.BytesIO(body)) if status == 200 else body)

        status, archive = export("/api/export")  # no filter means all cameras
        self.assertEqual(status, 200)
        self.assertEqual(sorted(archive.namelist()),
                         ["10.0.0.5_5555/1000.png", "10.0.0.5_5555/3000.png", "10.0.0.6_5555/2000.png", "pictures.csv"])
        self.assertEqual(archive.read("10.0.0.6_5555/2000.png"), self.genuine)  # still checkable
        rows = list(csv.reader(io.StringIO(archive.read("pictures.csv").decode())))
        self.assertEqual(rows[0][:3], ["file", "camera", "taken_ms"])
        self.assertEqual(rows[1][0], "10.0.0.5_5555/3000.png")  # newest first
        self.assertEqual([r[4] for r in rows[1:]], ["", "person", ""])
        self.assertEqual(export("/api/export?filter=10.0.0.5_5555")[1].namelist().count("10.0.0.6_5555/2000.png"), 0)
        self.assertEqual(export("/api/export?filter=all&people")[1].namelist()[0], "10.0.0.6_5555/2000.png")
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)
        self.addCleanup(connection.close)
        connection.request("GET", "/api/export?filter=all&people")
        response = connection.getresponse()
        response.read()
        self.assertRegex(response.headers["Content-Disposition"], r'^attachment; filename="people-all-[0-9-]+\.zip"$')
        self.assertEqual(export("/api/export?filter=x")[0], 404)
        self.assertEqual(export("/api/export?filter=..")[0], 404)
        os.remove(os.path.join(self.path("10.0.0.6_5555"), "history", "2000.txt"))
        self.assertEqual(export("/api/export?filter=all&people")[0], 404)  # nothing to export
        with mock.patch("dashboard.MAX_EXPORT", 10):
            self.assertEqual(export("/api/export")[0], 413)

    def test_a_saved_picture_is_deleted_with_its_label(self):
        history_dir = os.path.join(self.path("10.0.0.5_5555"), "history")
        os.makedirs(history_dir)
        os.makedirs(os.path.join(self.path("10.0.0.6_5555"), "history"))
        for taken in (1000, 2000):
            with open(os.path.join(history_dir, f"{taken}.png"), "wb") as f:
                f.write(self.genuine)
        with open(os.path.join(history_dir, "1000.txt"), "w") as f:
            f.write("person")

        def delete(body, headers=UPLOAD):
            return self.request("POST", "/api/delete", body if isinstance(body, bytes) else json.dumps(body).encode(),
                                headers)

        self.assertEqual(delete({"camera": "10.0.0.5_5555", "taken": 1000}), (200, {"deleted": True}))
        self.assertEqual(sorted(os.listdir(history_dir)), ["2000.png"])  # the label went too, the other stayed
        self.assertIn("Deleted", self.request("GET", "/api/status")[1]["events"][0]["message"])
        self.assertEqual(self.request("GET", "/api/status?cam=10.0.0.5_5555")[1]["history_total"], 1)
        self.assertEqual(delete({"camera": "10.0.0.5_5555", "taken": 1000})[0], 404)  # already gone
        for bad in ({"camera": "..", "taken": 2000}, {"camera": "10.0.0.5_5555", "taken": "2000"},
                    {"camera": "10.0.0.5_5555", "taken": -1}, {"camera": "10.0.0.5_5555", "taken": 2000.0},
                    {"camera": "10.0.0.6_5555"}, {"camera": ["10.0.0.5_5555"], "taken": 2000}, [1], "x", b"not json"):
            self.assertEqual(delete(bad)[0], 400, bad)
        self.assertEqual(delete({"camera": "10.0.0.6_5555", "taken": 2000})[0], 404)  # that camera's folder, not this one
        self.assertEqual(delete({"camera": "10.0.0.5_5555", "taken": 2000}, {"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(self.request("GET", "/api/delete")[0], 404)
        self.assertEqual(sorted(os.listdir(history_dir)), ["2000.png"])  # nothing else was touched

    def test_several_pictures_are_deleted_at_once(self):
        folders = {name: os.path.join(self.path(name), "history") for name in ("10.0.0.5_5555", "10.0.0.6_5555")}
        for name, times in (("10.0.0.5_5555", (1000, 2000, 3000)), ("10.0.0.6_5555", (4000, 5000))):
            os.makedirs(folders[name])
            for taken in times:
                with open(os.path.join(folders[name], f"{taken}.png"), "wb") as f:
                    f.write(self.genuine)
        with open(os.path.join(folders["10.0.0.5_5555"], "1000.txt"), "w") as f:
            f.write("person")

        def delete(pictures):
            return self.request("POST", "/api/delete", json.dumps({"pictures": pictures}).encode(), UPLOAD)

        def left(name):
            return sorted(os.listdir(folders[name]))

        five, six = "10.0.0.5_5555", "10.0.0.6_5555"
        # a repeat counts once, and a picture already gone is counted, not an error
        status, result = delete([{"camera": five, "taken": 1000}, {"camera": five, "taken": 1000},
                                 {"camera": six, "taken": 4000}, {"camera": six, "taken": 9999}])
        self.assertEqual((status, result), (200, {"deleted": 2, "missing": 1, "busy": 0}))
        self.assertEqual((left(five), left(six)), (["2000.png", "3000.png"], ["5000.png"]))
        event = self.request("GET", "/api/status")[1]["events"][0]
        self.assertEqual((event["kind"], event["message"]), ("deleted", "Deleted 2 pictures taken 1000 to 4000"))
        # one bad entry and nothing at all is deleted
        for bad in ([], {"camera": five, "taken": 2000}, "x", [{"camera": five, "taken": 2000}, {"camera": "..", "taken": 1}],
                    [{"camera": five, "taken": 2000}, {"camera": five, "taken": "3000"}],
                    [{"camera": five, "taken": 2000}, 5], [{"camera": five}]):
            self.assertEqual(delete(bad)[0], 400, bad)
        with mock.patch("dashboard.MAX_DELETE", 1):
            self.assertEqual(delete([{"camera": five, "taken": 2000}, {"camera": five, "taken": 3000}])[0], 400)
        self.assertEqual((left(five), left(six)), (["2000.png", "3000.png"], ["5000.png"]))
        # a later batch is logged too, even though it is also "2 pictures"
        self.assertEqual(delete([{"camera": five, "taken": 2000}, {"camera": six, "taken": 5000}])[1]["deleted"], 2)
        self.assertEqual(self.request("GET", "/api/status")[1]["events"][0]["message"],
                         "Deleted 2 pictures taken 2000 to 5000")
        self.assertEqual(left(five), ["3000.png"])

    def test_a_camera_can_be_renamed(self):
        five, six = "10.0.0.5_5555", "10.0.0.6_5555"
        for name in (five, six):
            os.makedirs(os.path.join(self.path(name), "history"))

        def rename(body, headers=UPLOAD):
            return self.request("POST", "/api/rename", body if isinstance(body, bytes) else json.dumps(body).encode(),
                                headers)

        def labels():
            return {c["name"]: c["label"] for c in self.request("GET", "/api/status")[1]["cameras"]}

        self.assertEqual(labels(), {five: None, six: None})
        self.assertEqual(rename({"camera": five, "name": "  Front \t door "}), (200, {"name": "Front door"}))
        self.assertEqual(labels(), {five: "Front door", six: None})
        event = self.request("GET", "/api/status")[1]["events"][0]
        self.assertEqual((event["kind"], event["message"]), ("renamed", 'Camera 10.0.0.5_5555 is now called "Front door"'))
        self.assertEqual(rename({"camera": six, "name": "front DOOR"})[0], 409)  # two cameras, one name
        self.assertEqual(rename({"camera": five, "name": "FRONT door"})[0], 200)  # its own name, other case
        self.assertEqual(rename({"camera": six, "name": "Garage"})[0], 200)
        self.assertEqual(labels(), {five: "FRONT door", six: "Garage"})
        for bad in ({"camera": "..", "name": "x"}, {"camera": five}, {"camera": five, "name": 5},
                    {"camera": five, "name": "x" * 41}, {"camera": five, "name": "a\x00b"}, {"name": "x"}, [1], "x",
                    b"not json"):
            self.assertEqual(rename(bad)[0], 400, bad)
        self.assertEqual(rename({"camera": five, "name": "x" * 40})[0], 200)
        self.assertEqual(rename({"camera": five, "name": "x"}, {"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(rename({"camera": five, "name": "   "}), (200, {"name": None}))  # empty: the address again
        self.assertEqual(labels(), {five: None, six: "Garage"})
        self.assertEqual(rename({"camera": six, "name": "Front door"})[0], 200)  # the name is free again
        with open(self.path("camera-names.json"), "w") as f:  # a damaged file means no names, not an error
            f.write("{broken")
        self.assertEqual(labels(), {five: None, six: None})
        self.assertEqual(rename({"camera": five, "name": "New"})[0], 200)
        self.assertEqual(labels(), {five: "New", six: None})

    def test_a_cameras_pictures_can_be_shown_turned_without_changing_them(self):
        five, six = "10.0.0.5_5555", "10.0.0.6_5555"
        for name in (five, six):
            os.makedirs(os.path.join(self.path(name), "history"))
        with open(os.path.join(self.path(five), "filenameDec.png"), "wb") as f:
            f.write(self.genuine)

        def rotate(body, headers=UPLOAD):
            return self.request("POST", "/api/rotate", body if isinstance(body, bytes) else json.dumps(body).encode(),
                                headers)

        def turns():
            return {c["name"]: c["rotation"] for c in self.request("GET", "/api/status")[1]["cameras"]}

        self.assertEqual(turns(), {five: 0, six: 0})
        self.assertEqual(rotate({"camera": five, "degrees": 90}), (200, {"degrees": 90}))
        self.assertEqual(rotate({"camera": six, "degrees": 270})[0], 200)
        self.assertEqual(turns(), {five: 90, six: 270})
        event = self.request("GET", "/api/status")[1]["events"][0]
        self.assertEqual((event["kind"], event["message"]),
                         ("rotated", "Pictures of camera 10.0.0.6_5555 are shown turned 270 degrees"))
        # only the display changes: the saved picture is the same bytes and still genuine
        self.assertEqual(self.request("GET", f"/latest.png?cam={five}")[1], self.genuine)
        self.assertTrue(self.request("GET", f"/api/status?cam={five}")[1]["picture"]["genuine"])
        for bad in ({"camera": five, "degrees": 45}, {"camera": five, "degrees": 360}, {"camera": five, "degrees": -90},
                    {"camera": five, "degrees": "90"}, {"camera": five, "degrees": 90.0}, {"camera": five, "degrees": True},
                    {"camera": "..", "degrees": 90}, {"camera": five}, {"degrees": 90}, [1], "x", b"not json"):
            self.assertEqual(rotate(bad)[0], 400, bad)
        self.assertEqual(rotate({"camera": five, "degrees": 90}, {"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(turns(), {five: 90, six: 270})
        self.assertEqual(rotate({"camera": five, "degrees": 0}), (200, {"degrees": 0}))  # as taken again
        self.assertEqual(turns(), {five: 0, six: 270})
        self.assertEqual(self.request("GET", "/api/status")[1]["events"][0]["message"],
                         "Pictures of camera 10.0.0.5_5555 are shown as taken")
        with open(self.path("camera-rotations.json"), "w") as f:  # unusable values mean as taken, not an error
            json.dump({five: 45, six: "90"}, f)
        self.assertEqual(turns(), {five: 0, six: 0})
        with open(self.path("camera-rotations.json"), "w") as f:
            f.write("{broken")
        self.assertEqual(turns(), {five: 0, six: 0})
        self.assertEqual(rotate({"camera": five, "degrees": 180})[0], 200)
        self.assertEqual(turns(), {five: 180, six: 0})

    def test_pages_are_served(self):
        for url in ["/", "/app.js", "/style.css"]:
            self.assertEqual(self.request("GET", url)[0], 200)
        self.assertEqual(self.request("GET", "/../secret.key")[0], 404)
        self.assertEqual(self.request("GET", "/signing.key")[0], 404)

    def test_check_genuine_and_edited(self):
        status, result = self.request("POST", "/api/verify", self.genuine, UPLOAD)
        self.assertEqual((status, result["verdict"]), (200, "signed"))

        with Image.open(io.BytesIO(self.genuine)) as picture:
            img, info = np.array(picture), PngInfo()
            for name, value in picture.text.items():
                info.add_text(name, value)
        img[40:90, 40:90] = 0
        edited = io.BytesIO()
        Image.fromarray(img).save(edited, "PNG", pnginfo=info)
        _, result = self.request("POST", "/api/verify", edited.getvalue(), UPLOAD)
        self.assertEqual(result["verdict"], "edited")
        self.assertTrue(result["map"].startswith("data:image/png;base64,"))
        self.assertIn("edited", self.request("GET", "/api/status")[1]["events"][0]["message"])

    def test_bad_requests_are_refused(self):
        tiny = io.BytesIO()
        Image.new("RGB", (8, 8)).save(tiny, "PNG")
        self.assertEqual(self.request("POST", "/api/verify", tiny.getvalue(), UPLOAD)[1]["verdict"], "unknown")
        self.assertEqual(self.request("POST", "/api/verify", b"not a picture", UPLOAD)[0], 400)
        self.assertEqual(self.request("POST", "/api/verify", self.genuine[:100], UPLOAD)[0], 400)
        self.assertEqual(self.request("POST", "/api/verify", self.genuine, {"Content-Type": "text/plain"})[0], 415)
        too_long = {**UPLOAD, "Content-Length": str(MAX_UPLOAD + 1)}
        self.assertEqual(self.request("POST", "/api/verify", None, too_long)[0], 413)
        self.assertEqual(self.request("GET", "/api/status", headers={"Host": "evil.example"})[0], 403)


class EventTest(unittest.TestCase):
    def test_repeats_are_skipped_and_the_log_stays_small(self):
        with tempfile.TemporaryDirectory() as folder:
            log = os.path.join(folder, "new", "events.db")
            for _ in range(3):
                events.record(log, "disconnected", "refused")
            self.assertEqual(len(events.recent(log)), 1)
            for number in range(events.KEEP + 20):
                events.record(log, "checked", str(number))
            kept = events.recent(log, limit=10_000)
            self.assertEqual(len(kept), events.KEEP)
            self.assertEqual(kept[0]["message"], str(events.KEEP + 19))


class ReplaceTest(unittest.TestCase):
    def test_picture_being_read_is_replaced_afterwards(self):
        with tempfile.TemporaryDirectory() as folder:
            old, new = os.path.join(folder, "old"), os.path.join(folder, "new")
            for path in (old, new):
                with open(path, "w") as f:
                    f.write(os.path.basename(path))
            reader = open(old)  # on Windows this blocks the replace until closed

            def close_later():
                time.sleep(0.3)
                reader.close()

            thread = threading.Thread(target=close_later)
            thread.start()
            replace_when_free(new, old)
            thread.join()
            with open(old) as f:
                self.assertEqual(f.read(), "new")


if __name__ == "__main__":
    unittest.main()
