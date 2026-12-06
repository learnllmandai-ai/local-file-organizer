"""Launch TidyLocal as one local desktop application.

The Streamlit dashboard and FileService run in the same local Python bundle.
No public server or remote file access is involved.
"""

from __future__ import annotations

import socket
import threading
import webbrowser
from pathlib import Path

from streamlit.web import bootstrap


def find_port(start: int = 8501) -> int:
    for port in range(start, start + 30):
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise RuntimeError("No free local port was found.")


def open_browser(port: int) -> None:
    webbrowser.open_new(f"http://127.0.0.1:{port}")


def main() -> None:
    app_path = Path(__file__).with_name("streamlit_app.py")
    if not app_path.exists():
        raise FileNotFoundError(f"Bundled dashboard not found: {app_path}")
    port = find_port()
    threading.Timer(1.5, open_browser, args=(port,)).start()
    bootstrap.run(
        str(app_path),
        "",
        [],
        {
            "server.headless": True,
            "server.address": "127.0.0.1",
            "server.port": port,
            "browser.gatherUsageStats": False,
        },
    )


if __name__ == "__main__":
    main()
