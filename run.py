"""Start Couch Arcade: run the server and open the TV screen."""

import argparse
import json
import logging
import os
import subprocess
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

from arcade import netinfo
from arcade.room import Room
from arcade.server import ArcadeServer
from arcade.store import Store, data_dir

PORT = 8090
IDLE_QUIT = 120     # seconds with no TV page and no phones before the program closes itself


def already_running(port):
    """True if another Couch Arcade is already answering on this port."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=1) as reply:
            return json.loads(reply.read()).get("app") == "couch-arcade"
    except Exception:
        return False


def open_tv(port):
    """Open the TV screen full screen in Edge's app mode, or the normal browser."""
    url = f"http://127.0.0.1:{port}/tv"
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles")):
        if not base:
            continue
        edge = Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe"
        if edge.is_file():
            try:
                subprocess.Popen([str(edge), f"--app={url}", "--start-fullscreen"])
                return
            except OSError:
                break
    webbrowser.open(url)


def main():
    parser = argparse.ArgumentParser(description="Couch Arcade")
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--no-open", action="store_true", help="do not open the TV screen")
    parser.add_argument("--stay", action="store_true", help="do not close when nobody is connected")
    parser.add_argument("--speed", type=float, default=1.0, help="timer speed, for testing (0.1 = ten times faster)")
    parser.add_argument("--home", help="folder for saved files, for testing (default: your user folder)")
    args = parser.parse_args()
    if args.home:
        os.environ["COUCH_ARCADE_HOME"] = args.home

    logging.basicConfig(filename=str(data_dir() / "couch-arcade.log"), level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")

    if already_running(args.port):
        if not args.no_open:
            open_tv(args.port)
        return

    port = netinfo.free_port(args.port)
    room = Room(Store(), speed=args.speed)
    server = ArcadeServer(room, port)
    logging.info("started on port %s, join at %s", port, room.join)
    print(f"Couch Arcade is running. TV screen: http://127.0.0.1:{port}/tv   Phones: http://{room.join}/", flush=True)

    if not args.no_open:
        open_tv(port)

    def watch_idle():
        time.sleep(30)                      # give the TV window time to open
        while not room.closing:
            time.sleep(5)
            if not args.stay and room.idle_for() > IDLE_QUIT:
                logging.info("nobody connected, closing")
                server.shutdown()
                return

    threading.Thread(target=watch_idle, daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
