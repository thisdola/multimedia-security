"""Start the camera server, the client and the dashboard on this computer. Ctrl+C stops all.

For two computers, run the programs separately as the README describes.
"""
import argparse
import os
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

URL = "http://127.0.0.1:8000"


def run(first, others, ready_file, on_started, delay=2):
    """Start `first`, wait for `ready_file`, start the others. When one ends, stop them all."""
    processes = []

    def start(arguments):
        # their own process group, so Ctrl+C reaches only this program, which then stops them
        processes.append(subprocess.Popen(
            [sys.executable, "-u", *arguments], start_new_session=True,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0))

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
        while all_running():
            time.sleep(0.5)
        return 1
    except KeyboardInterrupt:
        print("Stopping.")
        return 0
    finally:
        for process in processes:
            process.kill()
            process.wait()


def main():
    parser = argparse.ArgumentParser(description="Run the whole system on this computer.")
    parser.add_argument("--no-browser", action="store_true", help="do not open the dashboard")
    args = parser.parse_args()
    os.chdir(Path(__file__).parent)

    def started():
        print(f"\nRunning. Dashboard: {URL}\nThe camera is on. Press Ctrl+C or close this window to stop.\n")
        if not args.no_browser:
            webbrowser.open(URL)

    code = run(["server_enchanced.py"], [["client.py"], ["dashboard.py"]], "signing.pub", started)
    if code:
        print("One part stopped, so everything was stopped. See the message above.")
    raise SystemExit(code)


if __name__ == "__main__":
    main()
