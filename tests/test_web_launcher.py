from pathlib import Path

import pytest

import web_launcher
from oauth_config import OAUTH_ENV_FIELDS


def test_web_launcher_requires_valid_admin_configuration(monkeypatch, tmp_path):
    for name in OAUTH_ENV_FIELDS:
        monkeypatch.setenv(name, "")
    monkeypatch.setenv("OAUTH_ENABLED", "true")
    monkeypatch.setenv("OAUTH_CLIENT_ID", "client-id")
    monkeypatch.setenv("OAUTH_CLIENT_SECRET", "client-secret")
    monkeypatch.setenv("OAUTH_COOKIE_SECRET", "c" * 40)
    monkeypatch.setenv(
        "OAUTH_SERVER_METADATA_URL",
        "https://accounts.google.com/.well-known/openid-configuration",
    )
    monkeypatch.setenv(
        "TIDYLOCAL_WEB_REDIRECT_URI",
        "https://files.example.com/oauth2callback",
    )
    monkeypatch.setenv("TIDYLOCAL_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("OAUTH_COOKIE_SECRET", "c" * 40)
    monkeypatch.setenv(
        "OAUTH_SERVER_METADATA_URL",
        "https://accounts.google.com/.well-known/openid-configuration",
    )
    monkeypatch.setenv(
        "TIDYLOCAL_WEB_REDIRECT_URI",
        "https://files.example.com/oauth2callback",
    )
    monkeypatch.setenv("TIDYLOCAL_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setattr(web_launcher, "load_oauth_environment", lambda _path: None)

    with pytest.raises(ValueError, match="OAUTH_ADMIN_EMAILS"):
        web_launcher.main()


def test_web_launcher_uses_public_callback_and_loopback_server(
    monkeypatch, tmp_path
):
    values = {name: "" for name in OAUTH_ENV_FIELDS}
    values.update(
        OAUTH_ENABLED="true",
        OAUTH_CLIENT_ID="client-id",
        OAUTH_CLIENT_SECRET="client-secret",
        OAUTH_COOKIE_SECRET="c" * 40,
        OAUTH_SERVER_METADATA_URL=(
            "https://accounts.google.com/.well-known/openid-configuration"
        ),
        OAUTH_REDIRECT_URI="http://localhost:8501/oauth2callback",
        OAUTH_ADMIN_EMAILS="admin@example.com",
        TIDYLOCAL_WEB_REDIRECT_URI="https://files.example.com/oauth2callback",
        TIDYLOCAL_STATE_DIR=str(tmp_path / "state"),
        TIDYLOCAL_WEB_PORT="8765",
    )
    for name, value in values.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(web_launcher, "load_oauth_environment", lambda _path: None)
    monkeypatch.setattr(web_launcher, "configure_streamlit_secrets", lambda: None)
    monkeypatch.setattr(
        web_launcher.streamlit_config, "_main_script_path", "", raising=False
    )
    calls = {}
    monkeypatch.setattr(
        web_launcher.bootstrap,
        "load_config_options",
        lambda **kwargs: calls.setdefault("options", kwargs["flag_options"]),
    )
    monkeypatch.setattr(
        web_launcher.bootstrap,
        "run",
        lambda *args: calls.setdefault("run", args),
    )

    web_launcher.main()

    assert Path(values["TIDYLOCAL_STATE_DIR"]).is_dir()
    assert values["TIDYLOCAL_WEB_REDIRECT_URI"] == "https://files.example.com/oauth2callback"
    assert values["OAUTH_REDIRECT_URI"] == "http://localhost:8501/oauth2callback"
    assert calls["options"]["server_address"] == "127.0.0.1"
    assert calls["options"]["server_port"] == 8765
    assert calls["options"]["server_headless"] is True
    assert calls["run"][0].endswith("streamlit_app.py")
    assert web_launcher.os.environ["TIDYLOCAL_MODE"] == "web"
    assert web_launcher.os.environ["OAUTH_REDIRECT_URI"] == (
        "https://files.example.com/oauth2callback"
    )
