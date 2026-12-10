"""Start the programs with one command. Ctrl+C stops them all.

    python run.py             everything on this computer
    python run.py camera      on the computer with the webcam
    python run.py viewer      on the computer you watch from
    python run.py viewer ADDRESS1 ADDRESS2 ...   watch several cameras
"""
import argparse
import os
import socket
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

from signature import check_not_viewer_folder

URL = "http://127.0.0.1:8000"
ADDRESS_FILE = "camera-address.txt"
KEYS = ("secret.key", "signing.pub")


def run(first, others, ready_file, on_started, delay=2, restart_first=False, pause=5):
    """Start `first`, wait for `ready_file`, start the others. When one ends, stop them all.
    With `restart_first`, `first` is started again if it ends after everything had started."""
    processes = []

    def launch(arguments):
        # their own process group, so Ctrl+C reaches only this program, which then stops them
        return subprocess.Popen(
            [sys.executable, "-u", *arguments], start_new_session=True,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0)

    def start(arguments):
        processes.append(launch(arguments))

    def all_running():
        return all(p.poll() is None for p in processes)

    try:
        start(first)
        while not os.path.exists(ready_file) and all_running():
            time.sleep(0.2)
        if all_running():
            time.sleep(delay)
            for arguments in others:
                start(arguments)
            time.sleep(delay)
        if all_running():
            on_started()
            while True:
                # the camera library can crash the whole program, so only a new one recovers
                if restart_first and processes[0].poll() is not None:
                    print(f"The camera program stopped. Starting it again in {pause} s.")
                    time.sleep(pause)
                    processes[0] = launch(first)
                if not all_running():
                    break
                time.sleep(0.5)
        return 1
    except KeyboardInterrupt:
        print("Stopping.")
        return 0
    finally:
        for process in processes:
            process.kill()
            process.wait()


def lan_address():
    """This computer's address on the local network."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))  # sends nothing, only picks the network card
            address = s.getsockname()[0]
        except OSError:
            address = "127."
    if address.startswith("127."):
        raise SystemExit("No network found. Connect to your network, or give the address: camera.bat ADDRESS")
    return address


def split_addresses(value):
    """A list of addresses from "a b", "a,b" or ["a", "b"]."""
    if isinstance(value, str):
        value = [value]
    return [name for text in value or [] for name in text.replace(",", " ").split()]


def plan(role, address):
    """What to start for a role: first program, the others, the file to wait for, the message."""
    if role != "viewer":
        check_not_viewer_folder("signing.key", "signing.pub")
    if role == "camera":
        given = split_addresses(address)
        if len(given) > 1:
            raise SystemExit("A camera computer has one address. Give several only to the viewer.")
        address = given[0] if given else lan_address()
        message = (f"The camera computer is ready at address {address}\n"
                   f"Copy {KEYS[0]} and {KEYS[1]} to the viewer's folder (USB stick), then run viewer.bat there.\n"
                   "If Windows Firewall asks, allow access on private networks.\n"
                   "If the viewer cannot connect and you use a VPN, turn it off and start again.\n"
                   "The camera turns on when a viewer connects.")
        return ["server_enchanced.py", address], [], "signing.pub", message
    if role == "viewer":
        missing = [name for name in KEYS if not os.path.exists(name)]
        if missing:
            raise SystemExit(f"Copy {' and '.join(missing)} from the camera computer into this folder first.")
        saved = Path(ADDRESS_FILE)
        addresses = split_addresses(address)
        if not addresses:
            previous = saved.read_text().strip() if saved.exists() else ""
            hint = f"[{previous}] (Enter keeps it)" if previous else "(shown in its window)"
            try:
                text = input(f"Address of the camera computer, or several with spaces between {hint}: ")
            except EOFError:  # no keyboard attached
                text = ""
            addresses = split_addresses(text or previous)
        if not addresses:
            raise SystemExit("No address given.")
        saved.write_text(" ".join(addresses))
        message = f"Watching the camera{'s' if len(addresses) > 1 else ''} at {', '.join(addresses)}.\nDashboard: {URL}"
        if os.path.exists("signing.key"):
            message += ("\nNote: signing.key is in this folder. Unless this is also the camera computer,\n"
                        "delete it here: whoever has it can fake your pictures.")
        return ["client.py", *addresses], [["dashboard.py"]], "signing.pub", message
    message = f"Dashboard: {URL}\nThe camera is on."
    return ["server_enchanced.py"], [["client.py"], ["dashboard.py"]], "signing.pub", message


def main():
    parser = argparse.ArgumentParser(description="Start the programs with one command.")
    parser.add_argument("role", nargs="?", choices=["both", "camera", "viewer"], default="both")
    parser.add_argument("address", nargs="*", help="the camera computer's network address "
                        "(the viewer accepts several)")
    parser.add_argument("--no-browser", action="store_true", help="do not open the dashboard")
    args = parser.parse_args()
    os.chdir(Path(__file__).parent)
    first, others, ready_file, message = plan(args.role, args.address)

    def started():
        print(f"\n{message}\nPress Ctrl+C or close this window to stop.\n")
        if args.role != "camera" and not args.no_browser:
            webbrowser.open(URL)

    code = run(first, others, ready_file, started, restart_first=args.role != "viewer")
    if code:
        print("One part stopped, so everything was stopped. See the message above.")
    raise SystemExit(code)


if __name__ == "__main__":
    main()
