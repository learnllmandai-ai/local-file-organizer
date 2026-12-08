"""Launch TidyLocal as one local desktop application.

The Streamlit dashboard and FileService run in the same local Python bundle.
No public server or remote file access is involved.
"""

from __future__ import annotations

import os
import socket
import sys
import threading
import webbrowser
from pathlib import Path

from streamlit import config as streamlit_config
from streamlit.web import bootstrap

from oauth_config import (
    configure_streamlit_secrets,
    load_oauth_environment,
    oauth_configuration,
    oauth_redirect_target,
)


def find_port(start: int = 8501) -> int:
    for port in range(start, start + 30):
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise RuntimeError("No free local port was found.")


def require_port_available(port: int) -> None:
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", port))
        except OSError as exc:
            raise RuntimeError(
                f"OAuth redirect port {port} is already in use. Close the other "
                "application or update OAUTH_REDIRECT_URI and the Google client."
            ) from exc


def open_browser(port: int, hostname: str = "127.0.0.1") -> None:
    webbrowser.open_new(f"http://{hostname}:{port}")


def main() -> None:
    if getattr(sys, "frozen", False):
        app_dir = Path(sys.executable).resolve().parent
        bundle_dir = Path(getattr(sys, "_MEIPASS", app_dir))
    else:
        app_dir = Path(__file__).resolve().parent
        bundle_dir = app_dir
    app_path = bundle_dir / "streamlit_app.py"
    if not app_path.exists():
        raise FileNotFoundError(f"Bundled dashboard not found: {app_path}")
    load_oauth_environment(app_dir / ".env")
    os.environ["TIDYLOCAL_MODE"] = "desktop"
    oauth_config = oauth_configuration()
    redirect_target = oauth_redirect_target() if oauth_config else None
    if redirect_target:
        browser_host, port = redirect_target
        require_port_available(port)
    else:
        browser_host, port = "127.0.0.1", find_port()

    threading.Timer(1.5, open_browser, args=(port, browser_host)).start()
    config_options = {
        "global_developmentMode": False,
        "server_headless": True,
        "server_address": "127.0.0.1",
        "server_port": port,
        "browser_gatherUsageStats": False,
    }
    streamlit_config._main_script_path = str(app_path)
    bootstrap.load_config_options(flag_options=config_options)
    if oauth_config:
        configure_streamlit_secrets()
    bootstrap.run(str(app_path), False, [], config_options)


if __name__ == "__main__":
    main()
