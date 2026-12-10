import os
from pathlib import Path

import pytest

from oauth_config import (
    OAUTH_REQUIRED_FIELDS,
    configure_streamlit_secrets,
    load_oauth_environment,
    oauth_configuration,
    oauth_field_status,
    oauth_redirect_target,
    configured_admin_emails,
    configured_allowed_emails,
    is_email_allowed,
    resolve_user_role,
)


def valid_oauth_environment() -> dict[str, str]:
    return {
        "OAUTH_ENABLED": "true",
        "OAUTH_CLIENT_ID": "test-client",
        "OAUTH_CLIENT_SECRET": "test-client-secret",
        "OAUTH_REDIRECT_URI": "http://localhost:8501/oauth2callback",
        "OAUTH_COOKIE_SECRET": "c" * 40,
        "OAUTH_SERVER_METADATA_URL": "https://accounts.google.com/.well-known/openid-configuration",
        "OAUTH_SCOPES": "openid profile email",
    }


def test_loads_local_oauth_environment_without_overriding_process_values(
    tmp_path, monkeypatch
):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "OAUTH_CLIENT_ID=file-client\nOAUTH_CLIENT_SECRET=file-secret\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("OAUTH_CLIENT_ID", "process-client")
    monkeypatch.delenv("OAUTH_CLIENT_SECRET", raising=False)

    load_oauth_environment(env_file)

    assert oauth_field_status()["OAUTH_CLIENT_ID"] is True
    assert oauth_field_status()["OAUTH_CLIENT_SECRET"] is True
    assert oauth_field_status()["OAUTH_SERVER_METADATA_URL"] is False
    assert os.environ["OAUTH_CLIENT_ID"] == "process-client"
    assert "file-secret" not in repr(oauth_field_status())


def test_oauth_configuration_maps_environment_to_streamlit_oidc():
    config = oauth_configuration(valid_oauth_environment())

    assert config is not None
    assert config["client_id"] == "test-client"
    assert config["redirect_uri"] == "http://localhost:8501/oauth2callback"
    assert config["server_metadata_url"].startswith("https://")
    assert config["scope"] == "openid profile email"
    assert oauth_redirect_target(valid_oauth_environment()) == ("localhost", 8501)


def test_web_mode_accepts_public_https_callback_and_rejects_plain_http():
    environment = valid_oauth_environment()
    environment.update(
        TIDYLOCAL_MODE="web",
        OAUTH_REDIRECT_URI="https://files.example.com/oauth2callback",
    )

    config = oauth_configuration(environment)
    assert config is not None
    assert config["redirect_uri"] == "https://files.example.com/oauth2callback"

    environment["OAUTH_REDIRECT_URI"] = "http://files.example.com/oauth2callback"
    with pytest.raises(ValueError, match="absolute HTTPS"):
        oauth_configuration(environment)


def test_admin_role_requires_verified_allowlisted_email_and_other_users_default():
    environment = {"OAUTH_ADMIN_EMAILS": " Admin@Example.com, OWNER@example.com "}

    assert resolve_user_role("admin@example.com", True, environment) == "admin"
    assert resolve_user_role("admin@example.com", False, environment) == "user"
    assert resolve_user_role("visitor@example.com", True, environment) == "user"
    assert resolve_user_role(None, False, environment) == "user"


def test_web_admin_email_configuration_is_validated():
    assert configured_admin_emails(
        {"OAUTH_ADMIN_EMAILS": "a@example.com, B@example.com"}
    ) == {
        "a@example.com",
        "b@example.com",
    }

    with pytest.raises(ValueError, match="administrator"):
        configured_admin_emails({"OAUTH_ADMIN_EMAILS": ""})
    with pytest.raises(ValueError, match="Invalid email"):
        configured_admin_emails({"OAUTH_ADMIN_EMAILS": "not-an-email"})


def test_optional_allowed_email_policy_normalizes_and_denies_accounts():
    environment = {
        "OAUTH_ADMIN_EMAILS": " Admin@Example.com ",
        "OAUTH_ALLOWED_EMAILS": " ALLOWED@Example.com, teammate@example.com ",
    }

    assert configured_allowed_emails(environment) == {
        "allowed@example.com",
        "teammate@example.com",
    }
    assert is_email_allowed("Allowed@Example.com", environment)
    assert is_email_allowed("admin@example.com", environment)
    assert not is_email_allowed("visitor@example.com", environment)

    with pytest.raises(ValueError, match="Invalid email"):
        configured_allowed_emails({"OAUTH_ALLOWED_EMAILS": "not-an-email"})


def test_unset_allowed_email_policy_preserves_default_user_access():
    environment = {"OAUTH_ADMIN_EMAILS": "admin@example.com"}

    assert is_email_allowed("visitor@example.com", environment)


def test_oauth_configuration_stays_disabled_unless_explicitly_enabled():
    environment = valid_oauth_environment()
    environment["OAUTH_ENABLED"] = "false"

    assert oauth_configuration(environment) is None


def test_enabled_oauth_requires_all_streamlit_settings():
    environment = valid_oauth_environment()
    environment.pop("OAUTH_COOKIE_SECRET")

    with pytest.raises(ValueError, match="OAUTH_COOKIE_SECRET"):
        oauth_configuration(environment)

    assert "OAUTH_SERVER_METADATA_URL" in OAUTH_REQUIRED_FIELDS


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("OAUTH_REDIRECT_URI", "http://localhost:8501/", "oauth2callback"),
        ("OAUTH_COOKIE_SECRET", "short", "32 characters"),
        ("OAUTH_SERVER_METADATA_URL", "http://accounts.google.com/oidc", "HTTPS"),
        ("OAUTH_SCOPES", "profile email", "openid"),
    ],
)
def test_oauth_configuration_rejects_invalid_oidc_settings(field, value, message):
    environment = valid_oauth_environment()
    environment[field] = value

    with pytest.raises(ValueError, match=message):
        oauth_configuration(environment)


def test_configure_streamlit_secrets_applies_environment_to_streamlit(monkeypatch):
    environment = valid_oauth_environment()
    options = {}

    from streamlit import config

    monkeypatch.setattr(
        config,
        "set_option",
        lambda name, value: options.update({name: value}),
    )

    configure_streamlit_secrets(environment)

    secrets_file = options["secrets.files"][0]
    contents = Path(secrets_file).read_text(encoding="utf-8")
    assert "[auth]" in contents
    assert 'redirect_uri = "http://localhost:8501/oauth2callback"' in contents
    assert 'scope = "openid profile email"' in contents
    assert "test-client-secret" in contents
