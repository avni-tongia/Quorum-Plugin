#!/usr/bin/env python3
"""Run Quorum in a browser. Prints a private link; open it. Stop with Ctrl-C."""

import json
import os
import signal
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from core import store, webapp  # noqa: E402


def main() -> None:
    app = webapp.App()
    server, port = webapp.serve(app)
    link = f"http://127.0.0.1:{port}/?t={app.token}"
    info = store.data_root() / ".web" / "server.json"
    info.parent.mkdir(parents=True, exist_ok=True)
    info.write_text(json.dumps({"pid": os.getpid(), "port": port, "link": link}))
    print(f"Quorum is running. Open: {link}\nClaude Code: {app.binary or 'NOT FOUND'}\nCtrl-C to stop.", flush=True)
    if "--no-open" not in sys.argv and sys.platform == "darwin":
        subprocess.run(["open", link], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    def stop(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, stop)  # so `kill` also removes server.json
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        try:
            info.unlink()
        except OSError:
            pass


if __name__ == "__main__":
    main()
