import json
import os
import tempfile
from collections.abc import Mapping
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv


_STREAMLIT_SECRETS_DIRECTORY: tempfile.TemporaryDirectory | None = None

OAUTH_ENV_FIELDS = (
    "OAUTH_ENABLED",
    "OAUTH_CLIENT_ID",
    "OAUTH_CLIENT_SECRET",
    "OAUTH_REDIRECT_URI",
    "OAUTH_COOKIE_SECRET",
    "OAUTH_SERVER_METADATA_URL",
    "OAUTH_SCOPES",
)
OAUTH_REQUIRED_FIELDS = OAUTH_ENV_FIELDS[1:-1]


def load_oauth_environment(env_file: Path) -> None:
    load_dotenv(env_file, override=False)


def _environment(environment: Mapping[str, str] | None) -> Mapping[str, str]:
    return os.environ if environment is None else environment


def oauth_enabled(environment: Mapping[str, str] | None = None) -> bool:
    value = _environment(environment).get("OAUTH_ENABLED", "")
    return value.strip().casefold() in {"1", "true", "yes", "on"}


def oauth_field_status(environment: Mapping[str, str] | None = None) -> dict[str, bool]:
    values = _environment(environment)
    return {name: bool(values.get(name, "").strip()) for name in OAUTH_ENV_FIELDS}


def missing_oauth_fields(environment: Mapping[str, str] | None = None) -> list[str]:
    values = _environment(environment)
    return [name for name in OAUTH_REQUIRED_FIELDS if not values.get(name, "").strip()]


def oauth_configuration(
    environment: Mapping[str, str] | None = None,
) -> dict[str, str] | None:
    values = _environment(environment)
    if not oauth_enabled(values):
        return None

    missing = missing_oauth_fields(values)
    if missing:
        raise ValueError(
            "Google sign-in is enabled but these .env settings are missing: "
            + ", ".join(missing)
        )

    redirect_uri = values["OAUTH_REDIRECT_URI"].strip()
    parsed_redirect = urlsplit(redirect_uri)
    try:
        redirect_port = parsed_redirect.port
    except ValueError as exc:
        raise ValueError("OAUTH_REDIRECT_URI must contain a valid port.") from exc
    if (
        parsed_redirect.scheme != "http"
        or parsed_redirect.hostname not in {"localhost", "127.0.0.1"}
        or parsed_redirect.path != "/oauth2callback"
        or not redirect_port
        or parsed_redirect.username is not None
        or parsed_redirect.password is not None
        or parsed_redirect.query
        or parsed_redirect.fragment
    ):
        raise ValueError(
            "OAUTH_REDIRECT_URI must be a local URL with an explicit port and "
            "the /oauth2callback path."
        )

    metadata_url = values["OAUTH_SERVER_METADATA_URL"].strip()
    parsed_metadata = urlsplit(metadata_url)
    if parsed_metadata.scheme != "https" or not parsed_metadata.netloc:
        raise ValueError("OAUTH_SERVER_METADATA_URL must be an absolute HTTPS URL.")

    cookie_secret = values["OAUTH_COOKIE_SECRET"].strip()
    if len(cookie_secret) < 32:
        raise ValueError("OAUTH_COOKIE_SECRET must contain at least 32 characters.")

    scopes = values.get("OAUTH_SCOPES", "").strip() or "openid profile email"
    if "openid" not in scopes.split():
        raise ValueError("OAUTH_SCOPES must include the openid scope.")

    return {
        "client_id": values["OAUTH_CLIENT_ID"].strip(),
        "client_secret": values["OAUTH_CLIENT_SECRET"].strip(),
        "redirect_uri": redirect_uri,
        "cookie_secret": cookie_secret,
        "server_metadata_url": metadata_url,
        "scope": scopes,
    }


def oauth_redirect_target(
    environment: Mapping[str, str] | None = None,
) -> tuple[str, int] | None:
    config = oauth_configuration(environment)
    if config is None:
        return None
    parsed = urlsplit(config["redirect_uri"])
    return parsed.hostname or "localhost", parsed.port or 8501


def _toml_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=True)


def _secrets_toml(configuration: Mapping[str, str]) -> str:
    return "\n".join(
        (
            "[auth]",
            f"redirect_uri = {_toml_string(configuration['redirect_uri'])}",
            f"cookie_secret = {_toml_string(configuration['cookie_secret'])}",
            f"client_id = {_toml_string(configuration['client_id'])}",
            f"client_secret = {_toml_string(configuration['client_secret'])}",
            f"server_metadata_url = {_toml_string(configuration['server_metadata_url'])}",
            f'client_kwargs = {{ scope = {_toml_string(configuration["scope"])} }}',
            "",
        )
    )


def configure_streamlit_secrets(
    environment: Mapping[str, str] | None = None,
) -> None:
    global _STREAMLIT_SECRETS_DIRECTORY

    configuration = oauth_configuration(environment)
    if configuration is None:
        return

    if _STREAMLIT_SECRETS_DIRECTORY is None:
        _STREAMLIT_SECRETS_DIRECTORY = tempfile.TemporaryDirectory(
            prefix="tidylocal-oidc-"
        )
    secrets_file = Path(_STREAMLIT_SECRETS_DIRECTORY.name) / "secrets.toml"
    secrets_contents = _secrets_toml(configuration)
    if (
        not secrets_file.exists()
        or secrets_file.read_text(encoding="utf-8") != secrets_contents
    ):
        secrets_file.write_text(secrets_contents, encoding="utf-8")

    from streamlit import config

    config.set_option("secrets.files", [str(secrets_file)])
