from pathlib import Path

import pytest

import desktop_launcher
from oauth_config import OAUTH_ENV_FIELDS


def test_find_port_skips_ports_in_use(monkeypatch):
    attempts = []

    class FakeSocket:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def bind(self, address):
            attempts.append(address)
            if address[1] < 9002:
                raise OSError("port in use")

    monkeypatch.setattr(desktop_launcher.socket, "socket", FakeSocket)

    assert desktop_launcher.find_port(start=9000) == 9002
    assert attempts == [("127.0.0.1", 9000), ("127.0.0.1", 9001), ("127.0.0.1", 9002)]


def test_find_port_raises_when_no_local_port_is_available(monkeypatch):
    class BusySocket:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def bind(self, _address):
            raise OSError("port in use")

    monkeypatch.setattr(desktop_launcher.socket, "socket", BusySocket)

    with pytest.raises(RuntimeError, match="No free local port"):
        desktop_launcher.find_port(start=9000)


def test_open_browser_uses_localhost_url(monkeypatch):
    opened = []
    monkeypatch.setattr(desktop_launcher.webbrowser, "open_new", opened.append)

    desktop_launcher.open_browser(8765)

    assert opened == ["http://127.0.0.1:8765"]


def test_open_browser_can_use_redirect_hostname(monkeypatch):
    opened = []
    monkeypatch.setattr(desktop_launcher.webbrowser, "open_new", opened.append)

    desktop_launcher.open_browser(8501, "localhost")

    assert opened == ["http://localhost:8501"]


def test_main_starts_local_streamlit_and_schedules_browser(monkeypatch):
    calls = {}
    for name in OAUTH_ENV_FIELDS:
        monkeypatch.setenv(name, "")

    class FakeTimer:
        def __init__(self, delay, function, args):
            calls["timer"] = (delay, function, args)

        def start(self):
            calls["timer_started"] = True

    monkeypatch.setattr(desktop_launcher, "find_port", lambda: 8765)
    monkeypatch.setattr(desktop_launcher.threading, "Timer", FakeTimer)
    monkeypatch.setattr(
        desktop_launcher.bootstrap,
        "load_config_options",
        lambda **kwargs: calls.setdefault("loaded_options", kwargs["flag_options"]),
    )
    monkeypatch.setattr(
        desktop_launcher.bootstrap, "run", lambda *args: calls.setdefault("run", args)
    )

    desktop_launcher.main()

    app_path, is_hello, args, options = calls["run"]
    assert app_path.endswith("streamlit_app.py")
    assert is_hello is False
    assert args == []
    assert options["global_developmentMode"] is False
    assert options["server_address"] == "127.0.0.1"
    assert options["server_port"] == 8765
    assert options["server_headless"] is True
    assert calls["loaded_options"] == options
    assert calls["timer"] == (1.5, desktop_launcher.open_browser, (8765, "127.0.0.1"))
    assert calls["timer_started"] is True


def test_main_uses_pyinstaller_contents_directory(monkeypatch, tmp_path):
    calls = {}
    contents_dir = tmp_path / "_internal"
    contents_dir.mkdir()
    app_path = contents_dir / "streamlit_app.py"
    app_path.write_text("", encoding="utf-8")
    monkeypatch.setattr(desktop_launcher.sys, "frozen", True, raising=False)
    monkeypatch.setattr(
        desktop_launcher.sys, "executable", str(tmp_path / "TidyLocal.exe")
    )
    monkeypatch.setattr(
        desktop_launcher.sys, "_MEIPASS", str(contents_dir), raising=False
    )
    monkeypatch.setattr(
        desktop_launcher,
        "load_oauth_environment",
        lambda path: calls.setdefault("env_path", path),
    )
    monkeypatch.setattr(desktop_launcher, "find_port", lambda: 8765)
    monkeypatch.setattr(
        desktop_launcher.streamlit_config, "_main_script_path", "", raising=False
    )

    class FakeTimer:
        def __init__(self, _delay, _function, args):
            pass

        def start(self):
            pass

    monkeypatch.setattr(desktop_launcher.threading, "Timer", FakeTimer)
    monkeypatch.setattr(
        desktop_launcher.bootstrap, "load_config_options", lambda **_kwargs: None
    )
    monkeypatch.setattr(
        desktop_launcher.bootstrap,
        "run",
        lambda path, *_args: calls.setdefault("app_path", path),
    )

    for name in OAUTH_ENV_FIELDS:
        monkeypatch.delenv(name, raising=False)

    desktop_launcher.main()

    assert Path(calls["app_path"]) == app_path
    assert calls["env_path"] == tmp_path / ".env"


def test_main_uses_oauth_redirect_port(monkeypatch):
    calls = {}
    startup_steps = []
    monkeypatch.setenv("OAUTH_ENABLED", "true")
    monkeypatch.setenv("OAUTH_CLIENT_ID", "test-client")
    monkeypatch.setenv("OAUTH_CLIENT_SECRET", "test-client-secret")
    monkeypatch.setenv("OAUTH_REDIRECT_URI", "http://localhost:8501/oauth2callback")
    monkeypatch.setenv("OAUTH_COOKIE_SECRET", "c" * 40)
    monkeypatch.setenv(
        "OAUTH_SERVER_METADATA_URL",
        "https://accounts.google.com/.well-known/openid-configuration",
    )
    monkeypatch.setenv("OAUTH_SCOPES", "openid profile email")

    class FakeTimer:
        def __init__(self, delay, function, args):
            calls["timer"] = (delay, function, args)

        def start(self):
            calls["timer_started"] = True

    def run_app(_app_path, _is_hello, _args, options):
        calls["options"] = options

    def load_config(**kwargs):
        startup_steps.append("load_config")
        calls["loaded_options"] = kwargs["flag_options"]

    monkeypatch.setattr(
        desktop_launcher,
        "require_port_available",
        lambda port: calls.setdefault("port", port),
    )
    monkeypatch.setattr(desktop_launcher.threading, "Timer", FakeTimer)
    monkeypatch.setattr(
        desktop_launcher.bootstrap, "load_config_options", load_config
    )
    monkeypatch.setattr(
        desktop_launcher,
        "configure_streamlit_secrets",
        lambda: startup_steps.append("configure_secrets"),
    )

    def run_app_with_order(*args):
        startup_steps.append("run")
        run_app(*args)

    monkeypatch.setattr(desktop_launcher.bootstrap, "run", run_app_with_order)

    desktop_launcher.main()

    assert startup_steps == ["load_config", "configure_secrets", "run"]
    assert calls["port"] == 8501
    assert calls["options"]["server_port"] == 8501
    assert calls["loaded_options"] == calls["options"]
    assert calls["timer"] == (1.5, desktop_launcher.open_browser, (8501, "localhost"))
