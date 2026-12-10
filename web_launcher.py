"""Launch TidyLocal behind a local HTTPS reverse proxy or secure tunnel."""

from __future__ import annotations

import os
from pathlib import Path

from streamlit import config as streamlit_config
from streamlit.web import bootstrap

from oauth_config import (
    configure_streamlit_secrets,
    load_oauth_environment,
    oauth_configuration,
    configured_admin_emails,
    configured_allowed_emails,
)


def _web_port() -> int:
    value = os.environ.get("TIDYLOCAL_WEB_PORT", "8501").strip()
    try:
        port = int(value)
    except ValueError as exc:
        raise ValueError("TIDYLOCAL_WEB_PORT must be an integer from 1 to 65535.") from exc
    if not 1 <= port <= 65535:
        raise ValueError("TIDYLOCAL_WEB_PORT must be an integer from 1 to 65535.")
    return port


def main() -> None:
    app_dir = Path(__file__).resolve().parent
    app_path = app_dir / "streamlit_app.py"
    if not app_path.exists():
        raise FileNotFoundError(f"Dashboard not found: {app_path}")

    load_oauth_environment(app_dir / ".env")
    web_redirect_uri = os.environ.get("TIDYLOCAL_WEB_REDIRECT_URI", "").strip()
    if not web_redirect_uri:
        raise ValueError(
            "Set TIDYLOCAL_WEB_REDIRECT_URI to the public HTTPS callback URL "
            "ending in /oauth2callback."
        )
    os.environ["TIDYLOCAL_MODE"] = "web"
    os.environ["OAUTH_REDIRECT_URI"] = web_redirect_uri

    configuration = oauth_configuration()
    if configuration is None:
        raise ValueError("Web mode requires OAUTH_ENABLED=true.")
    configured_admin_emails()
    configured_allowed_emails()

    state_dir = os.environ.get("TIDYLOCAL_STATE_DIR", "").strip()
    if not state_dir:
        raise ValueError("Web mode requires a persistent TIDYLOCAL_STATE_DIR.")
    state_path = Path(state_dir).expanduser()
    if not state_path.is_absolute():
        raise ValueError("TIDYLOCAL_STATE_DIR must be an absolute path.")
    state_path.mkdir(parents=True, exist_ok=True)

    port = _web_port()
    configure_streamlit_secrets()

    config_options = {
        "global_developmentMode": False,
        "server_headless": True,
        "server_address": "127.0.0.1",
        "server_port": port,
        "browser_gatherUsageStats": False,
    }
    streamlit_config._main_script_path = str(app_path)
    bootstrap.load_config_options(flag_options=config_options)
    bootstrap.run(str(app_path), False, [], config_options)


if __name__ == "__main__":
    main()
