# SecureImageTransmission

The server takes a webcam picture, hides a watermark in it,
encrypts it and sends it to the client. The client decrypts it, checks the watermark
and saves it to `Downloads/filenameDec.png`.

## Quick start (Windows, one computer with a webcam)

Double-click `start.bat`. The first time it installs the libraries into `.venv`, then it
starts everything and opens the dashboard. The camera stays on until you close the window
or press Ctrl+C. You need Python installed. If the camera program crashes while running, it
is started again after 5 seconds.

## Two computers

Both need Python and this folder (on GitHub: Code, then Download ZIP), on the same network.

1. **Camera computer:** double-click `camera.bat`. It shows its address and creates
   `secret.key`, `signing.key` and `signing.pub`. If Windows Firewall asks, allow access on
   private networks.
2. Copy `secret.key` and `signing.pub` into the folder on the viewer computer, by USB stick or
   another safe route. Never send or commit `secret.key` or `signing.key`.
3. **Viewer computer:** double-click `viewer.bat` and type the camera's address. Next time,
   press Enter to keep it or type a new one.

Several cameras: `viewer.bat ADDRESS1 ADDRESS2:6000` (or `python run.py viewer ADDRESS1 ADDRESS2:6000`,
or type the addresses with spaces between them when it asks), or `python client.py ADDRESS1 ADDRESS2:6000 ...` (each `HOST` or `HOST:PORT`, all
using the same `secret.key` and `signing.pub`). With more than one, each camera's pictures and
history go in `Downloads/HOST_PORT/`, and events in the log start with that name. The dashboard
lists every camera as a tile (picture, Live or Not live); select one to see its latest picture and
movement history.

Without the batch files (any system): `pip install -r requirements.txt`, then
`python run.py camera` and `python run.py viewer ADDRESS`. The port is 5555.

## Raspberry Pi camera

The camera computer can be a Raspberry Pi with its ribbon-cable camera (or a USB webcam):

    sudo apt install python3-picamera2 python3-venv
    python3 -m venv --system-site-packages .venv
    .venv/bin/pip install -r requirements.txt
    .venv/bin/python run.py camera

`--camera pi`, `webcam` or `auto` (default: the Pi camera if there is one) can be given to
`server_enchanced.py`. The Pi camera is read at 640x480. Copy `secret.key` and `signing.pub` to the
viewer as usual. This path is tested only with a stand-in for `picamera2`, not on real hardware.

## Dashboard

On the client computer, while `client.py` is running, start in a second terminal:

    python dashboard.py

Then open http://127.0.0.1:8000. It shows the latest picture, checks files you drop on it,
and lists connections and problems. It is reachable only from that computer.

![Dashboard](docs/dashboard.png)

## Movement history

The client keeps a picture in `Downloads/history` when something moves. While movement goes
on it waits longer between pictures: 5 seconds at first, then up to 30. Pictures older than
7 days, or beyond 2 GB, are deleted when new ones are saved. The dashboard lists them, and
selecting one checks it. Each file is the signed original.

Each picture is marked **Person**, **Cat**, **Dog**, **Car** or just **Movement**, and
"Only people" shows the pictures with a person. A small model on the viewer computer does
this (`detector.py`, offline). It can miss things, especially in poor light, so it never
decides what is kept or deleted, and its label is not signed.

**Export ZIP** on the dashboard downloads every picture the list is filtered to (the camera
filter and "Only people" apply, not only the 24 shown) as a ZIP. The pictures are the signed
originals, byte for byte, so `verify.py` or the dashboard can still check them, with `pictures.csv`
listing the camera, time and label of each. Up to 500 MB at a time; choose one camera if it is more.

To name a camera ("Front door" instead of its address), select it and press **Rename camera**; an
empty name goes back to the address. Names are kept in `Downloads/camera-names.json` (up to 40
characters, no two cameras alike). Only the dashboard shows them: folders and the event log's
connection messages still use the address.

If a camera is mounted sideways or upside down, select it and press **Rotate** (each press turns its
pictures another quarter turn clockwise; the setting is kept in `Downloads/camera-rotations.json`).
This only changes how the dashboard shows that camera's live picture, tile and history thumbnails.
The saved pictures, the check panel, exports and signatures are not changed.

To delete a picture, select it in the list and press **Delete this picture**, then confirm. It
removes the file and its label from this computer for good (the dashboard logs it under "What
happened"). Copies you exported, or the 7-day clean-up, are not affected.

To delete several, press **Select pictures**, click the ones to remove (or **Select all shown**),
press **Delete selected** and confirm. Up to 500 at a time; if one request is not valid, none are deleted.

`python client.py --motion 3` needs more of the picture to change (default 1 percent);
`--motion 0` keeps nothing.

## Check a saved picture

    python verify.py picture.png

**Anyone** with `signing.pub` can check that a picture is genuine, and cannot forge one.
Give them the picture file and `signing.pub`:

| Answer | Meaning |
|---|---|
| SIGNED | Genuine and unchanged since this camera took it, with the capture time |
| NOT SIGNED | Changed or re-saved after capture, or not from this camera |

If you also have `secret.key`, a picture that is not signed is examined further:

| Answer | Meaning |
|---|---|
| EDITED | Parts were changed; they are marked red in `picture.png.tamper.png` |
| UNPROVEN | Your watermark is there, but it can be copied, so this proves nothing |
| UNKNOWN | No watermark of yours found |

![Edited picture with the changed area marked red](docs/tamper-example.png)

## Security

- Key: Diffie-Hellman on X25519, mixed with `secret.key`, so both sides prove who they are.
- Signature: Ed25519 over the pixels and capture time (`signature.py`). The client
  refuses pictures without a valid one.
- Encryption: AES-256-GCM, which rejects changed or replayed pictures.
- Watermarks: a block checksum that locates edits (`tamper_watermark.py`), and a DWT-DCT
  mark that survives re-saving (`robust_watermark.py`). The second can be copied onto other
  pictures, so it is not proof of anything.

The server serves one client at a time and sends one picture a second (`--interval`).

## Test and evaluate

    pip install -r requirements-eval.txt
    python -m unittest
    python evaluate.py datasets/kodak
    python tune_watermark.py datasets/kodak
    python evaluate_tamper.py datasets/kodak

The project plan is in `docs/PLAN.md`, the results in `docs/`.
These commands use the 24 Kodak photos (https://r0k.us/graphics/kodak/) in `datasets/kodak`.
