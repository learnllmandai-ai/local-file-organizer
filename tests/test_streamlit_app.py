import os
from pathlib import Path

import pytest
import streamlit as st
from streamlit import user_info
from streamlit.testing.v1 import AppTest

from oauth_config import OAUTH_ENV_FIELDS

APP_PATH = Path(__file__).resolve().parents[1] / "streamlit_app.py"
APP_PAGES = [
    "Onboarding",
    "Overview",
    "File browser",
    "Organize",
    "Duplicates",
    "Storage insights",
    "Activity",
    "Settings",
]


def build_app(
    workspace, page: str, records=None, *, preserve_oauth_environment: bool = False
) -> AppTest:
    service, _ = workspace
    app = AppTest.from_file(str(APP_PATH), default_timeout=15)
    app.session_state["service"] = service
    app.session_state["records"] = service.scan() if records is None else records
    app.session_state["page"] = page
    app.session_state["onboarding_done"] = True
    app.session_state["onboarding_step"] = 1
    original_values = {name: os.environ.get(name) for name in OAUTH_ENV_FIELDS}
    try:
        if not preserve_oauth_environment:
            for name in OAUTH_ENV_FIELDS:
                os.environ[name] = ""
        app.run()
    finally:
        for name, value in original_values.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
    assert not app.exception
    return app


def click_button(app: AppTest, label: str) -> None:
    button = next(button for button in app.button if button.label == label)
    button.click().run()
    assert not app.exception


def configure_web_identity(monkeypatch, tmp_path, claims: dict[str, object]) -> None:
    values = {
        "OAUTH_ENABLED": "true",
        "OAUTH_CLIENT_ID": "test-client",
        "OAUTH_CLIENT_SECRET": "test-client-secret",
        "OAUTH_REDIRECT_URI": "https://files.example.com/oauth2callback",
        "OAUTH_COOKIE_SECRET": "c" * 40,
        "OAUTH_SERVER_METADATA_URL": (
            "https://accounts.google.com/.well-known/openid-configuration"
        ),
        "OAUTH_SCOPES": "openid profile email",
        "OAUTH_ADMIN_EMAILS": "admin@example.com",
        "TIDYLOCAL_WEB_REDIRECT_URI": (
            "https://files.example.com/oauth2callback"
        ),
        "TIDYLOCAL_STATE_DIR": str(tmp_path / "web-state"),
        "TIDYLOCAL_MODE": "web",
    }
    for name in OAUTH_ENV_FIELDS:
        monkeypatch.setenv(name, values.get(name, ""))
    monkeypatch.setattr(user_info, "_get_user_info", lambda: claims)


def test_overview_quick_action_opens_file_browser(workspace):
    app = build_app(workspace, "Overview")

    app.button(key="overview_browse").click().run()

    assert not app.exception
    assert app.session_state["page"] == "File browser"


def test_help_button_opens_readme_style_capabilities_drawer(workspace):
    app = build_app(workspace, "Overview")

    help_button = app.button(key="help_button")
    assert help_button.label == "Help"
    help_button.click().run()

    assert not app.exception
    drawer = app.get("dialog")
    assert drawer
    assert any("# TidyLocal" in item.value for item in app.markdown)
    assert any("Suggested next steps" in item.value for item in app.subheader)


@pytest.mark.parametrize("page", APP_PAGES)
def test_every_app_page_renders_without_exception(workspace, page):
    app = build_app(workspace, page)

    assert not app.exception
    if page == "Onboarding":
        assert app.radio[0].value is None
        assert "Onboarding" not in app.radio[0].options
    else:
        assert app.radio[0].value == page


def test_overview_quick_actions_reflect_workspace_contents(workspace):
    app = build_app(workspace, "Overview")

    assert {metric.label for metric in app.metric} >= {
        "Files scanned",
        "Storage reviewed",
        "Folders approved",
    }
    assert {button.label for button in app.button} >= {
        "Browse files",
        "Organize files",
        "Find duplicates",
    }
    assert app.download_button[0].label == "Export workspace summary (.md)"


def test_scan_button_refreshes_records_and_last_scan_time(workspace):
    service, _ = workspace
    app = build_app(workspace, "Overview", records=[])
    assert app.session_state["last_scan_at"] is None

    click_button(app, "Scan approved folders")

    assert len(app.session_state["records"]) == len(service.scan())
    assert app.session_state["last_scan_at"]


def test_scan_panel_approves_and_scans_entered_folder(workspace, tmp_path):
    service, _ = workspace
    app = build_app(workspace, "Overview")
    new_root = tmp_path / "new-approved"
    new_root.mkdir()
    (new_root / "new.txt").write_text("new file", encoding="utf-8")

    app.text_input(key="folder_path").set_value(str(new_root)).run()
    click_button(app, "Approve folder")
    assert new_root.resolve() in service.approved

    click_button(app, "Scan approved folders")
    assert any(record.name == "new.txt" for record in app.session_state["records"])


def test_file_browser_search_category_view_and_text_preview(workspace):
    app = build_app(workspace, "File browser")

    app.text_input(key="query").set_value("report").run()
    assert not app.exception
    assert [element.value for element in app.text] == ["📁 report.md"]
    assert any("Showing 1 of 6 files" in element.value for element in app.caption)

    app.text_input(key="query").set_value("").run()
    app.segmented_control[0].set_value("Images").run()
    assert not app.exception
    assert all("photo.png" in element.value for element in app.text)

    app.segmented_control[0].set_value("All").run()
    assert app.text_area[0].value in {
        "duplicate contents",
        "hidden content",
        "# Monthly report",
    }


def test_file_browser_hidden_filter_and_table_view(workspace):
    app = build_app(workspace, "File browser")

    assert any(".hidden.txt" in element.value for element in app.text)
    app.checkbox[0].uncheck().run()
    assert not any(".hidden.txt" in element.value for element in app.text)

    app.segmented_control[1].set_value("Table").run()
    assert not app.exception
    assert len(app.dataframe) == 1
    assert ".hidden.txt" not in app.dataframe[0].value["name"].tolist()


def test_file_preview_blocks_file_replaced_by_symlink(workspace, tmp_path):
    service, root = workspace
    records = service.scan()
    outside = tmp_path / "outside.txt"
    outside.write_text("outside secret", encoding="utf-8")
    file_path = root / records[0].name
    file_path.unlink()
    try:
        file_path.symlink_to(outside)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"Symlinks are unavailable: {exc}")

    app = build_app((service, root), "File browser", records=records)

    assert any("Preview blocked" in item.value for item in app.warning)
    assert not app.text_area


def test_onboarding_advances_and_can_skip_to_overview(workspace):
    app = build_app(workspace, "Onboarding", records=[])

    assert "Onboarding" not in app.sidebar.radio[0].options
    assert app.session_state["page"] == "Onboarding"
    assert any("Strict folder boundary" in element.value for element in app.markdown)
    click_button(app, "Get started →")
    assert app.session_state["onboarding_step"] == 2

    click_button(app, "Skip to Overview")
    assert app.session_state["page"] == "Overview"
    assert app.session_state["onboarding_done"] is True


def test_onboarding_next_advances_to_ready_step(workspace):
    app = build_app(workspace, "Onboarding", records=[])

    click_button(app, "Get started →")
    click_button(app, "Next →")

    assert app.session_state["onboarding_step"] == 3
    assert any(metric.label == "Approved folders" for metric in app.metric)
    assert app.session_state["page"] == "Onboarding"


def test_sidebar_can_navigate_away_from_hidden_onboarding_route(workspace):
    app = build_app(workspace, "Onboarding", records=[])

    app.sidebar.radio[0].set_value("Overview").run()

    assert not app.exception
    assert app.session_state["page"] == "Overview"


@pytest.mark.parametrize(
    ("page", "button_label", "onboarding_step"),
    [
        ("Overview", "Approve folder", None),
        ("Onboarding", "Approve & Scan Folder", 2),
    ],
)
def test_folder_approval_requires_a_path(
    workspace, page, button_label, onboarding_step
):
    service, _ = workspace
    app = build_app(workspace, page, records=[])
    if onboarding_step is not None:
        click_button(app, "Get started →")

    approval_button = next(button for button in app.button if button.label == button_label)

    assert approval_button.disabled
    assert any("Folder path (required)" in field.label for field in app.text_input)
    assert Path.cwd() not in service.approved
    assert app.session_state["last_scan_at"] is None


def test_onboarding_can_approve_folder_and_scan(workspace, tmp_path):
    service, _ = workspace
    app = build_app(workspace, "Onboarding", records=[])
    new_root = tmp_path / "onboarding-approved"
    new_root.mkdir()
    (new_root / "welcome.txt").write_text("welcome", encoding="utf-8")

    click_button(app, "Get started →")
    app.text_input(key="onboarding_folder").set_value(str(new_root)).run()
    click_button(app, "Approve & Scan Folder")

    assert new_root.resolve() in service.approved
    assert "welcome.txt" in {record.name for record in app.session_state["records"]}
    assert app.session_state["last_scan_at"]


def test_organize_page_previews_then_applies_a_safe_move(workspace):
    service, root = workspace
    app = build_app(workspace, "Organize")
    destination = root / "Organized"

    app.text_input(key="org_dest").set_value(str(destination)).run()
    click_button(app, "Build dry-run preview")

    assert not app.exception
    assert app.session_state["preview"]
    assert (root / "photo.png").exists()
    assert len(app.dataframe) == 1

    app.checkbox[-1].check().run()
    click_button(app, "Apply selected preview")

    assert not app.exception
    assert not app.session_state["preview"]
    assert (destination / "Images" / "photo.png").exists()
    assert len(service.history()) == 1


def test_organize_page_previews_and_applies_bulk_rename(workspace):
    service, root = workspace
    app = build_app(workspace, "Organize")

    app.segmented_control[0].set_value("Bulk rename").run()
    app.text_input(key="org_prefix").set_value("renamed-").run()
    click_button(app, "Build rename preview")

    assert not app.exception
    assert (root / "report.md").exists()
    assert app.session_state["preview"]

    app.checkbox[-1].check().run()
    click_button(app, "Apply selected preview")

    assert not app.exception
    assert (root / "renamed-report.md").exists()
    assert not (root / "report.md").exists()
    assert len(service.history()) == 1


def test_organize_suggestion_populates_rename_controls(workspace):
    app = build_app(workspace, "Organize")

    app.text_area[0].set_value("rename reports with prefix 2026_").run()
    click_button(app, "Apply suggestion to controls")

    assert not app.exception
    assert app.session_state["org_mode"] == "Bulk rename"
    assert app.session_state["org_prefix"] == "2026_"
    assert app.session_state["human_suggestions"][0]["note"] == (
        "rename reports with prefix 2026_"
    )


def test_duplicate_finder_hashes_candidates_and_reports_savings(workspace):
    app = build_app(workspace, "Duplicates")

    click_button(app, "Compare suspected duplicates")

    assert not app.exception
    assert app.metric[0].label == "Exact duplicate groups"
    assert app.metric[0].value == "1"
    assert app.metric[1].value == "2"
    assert app.metric[2].value == "18 B"
    assert len(app.dataframe[0].value) == 2


def test_storage_page_filters_and_exports_reports(workspace):
    app = build_app(workspace, "Storage insights")

    assert len(app.dataframe) == 1
    assert [button.label for button in app.download_button] == [
        "Export CSV report",
        "Export JSON report",
    ]
    app.select_slider[0].set_value(1).run()
    assert not app.exception
    assert app.dataframe[0].value.empty


def test_activity_page_undoes_completed_changes(workspace):
    service, root = workspace
    report = next(record for record in service.scan() if record.name == "report.md")
    result = service.apply(
        service.preview_rename([report], prefix="renamed-"), confirmed=True
    )
    app = build_app(workspace, "Activity")

    assert len(app.dataframe) == 1
    click_button(app, "Undo completed changes")

    assert not app.exception
    assert (root / "report.md").exists()
    assert not (root / "renamed-report.md").exists()
    assert len(service.history()) == 2
    assert result["event"]["id"] == service.history()[1]["id"]


def test_display_mode_and_workspace_metrics_are_only_in_settings(workspace):
    app = build_app(workspace, "Overview")

    assert not app.sidebar.segmented_control
    assert not app.sidebar.metric

    app.radio[0].set_value("Settings").run()

    assert not app.exception
    assert not app.sidebar.segmented_control
    assert not app.sidebar.metric
    assert any(widget.label == "Display mode" for widget in app.main.segmented_control)
    assert {metric.label for metric in app.main.metric} >= {"Approved", "Indexed"}


def test_settings_updates_theme_and_removes_folder_approval(workspace):
    service, _ = workspace
    app = build_app(workspace, "Settings")

    app.segmented_control(key="settings_theme_mode").set_value("Dark").run()
    assert app.session_state["theme_mode"] == "Dark"
    click_button(app, "Remove approval")

    assert not app.exception
    assert service.approved == []


def test_settings_shows_oauth_presence_without_rendering_secrets(workspace, monkeypatch):
    secret = "test-oauth-secret-do-not-render"
    monkeypatch.setenv("OAUTH_CLIENT_ID", "test-client")
    monkeypatch.setenv("OAUTH_CLIENT_SECRET", secret)
    monkeypatch.setenv("OAUTH_REDIRECT_URI", "http://localhost/callback")
    monkeypatch.setenv("OAUTH_COOKIE_SECRET", "c" * 40)
    monkeypatch.setenv(
        "OAUTH_SERVER_METADATA_URL",
        "https://accounts.google.com/.well-known/openid-configuration",
    )
    monkeypatch.setenv("OAUTH_ENABLED", "false")

    app = build_app(
        workspace, "Settings", preserve_oauth_environment=True
    )

    assert any("Required OAuth settings are present" in item.value for item in app.success)
    rendered_elements = (
        *app.title,
        *app.header,
        *app.subheader,
        *app.markdown,
        *app.caption,
        *app.text,
        *app.code,
        *app.json,
        *app.success,
        *app.info,
        *app.warning,
        *app.error,
    )
    sensitive_values = (secret, "test-client", "c" * 40)
    assert all(
        value not in str(element.value)
        for value in sensitive_values
        for element in rendered_elements
    )


def test_enabled_oidc_stops_before_rendering_workspace_when_settings_are_incomplete(
    workspace, monkeypatch
):
    for name in OAUTH_ENV_FIELDS:
        monkeypatch.setenv(name, "")
    monkeypatch.setenv("OAUTH_ENABLED", "true")

    app = build_app(
        workspace, "Overview", preserve_oauth_environment=True
    )

    assert any("Google sign-in is enabled" in item.value for item in app.error)
    assert any("Sign-in needs attention" in item.value for item in app.subheader)
    assert not app.radio


def test_enabled_oidc_shows_google_login_when_settings_are_valid(workspace, monkeypatch):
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
    monkeypatch.setenv("OAUTH_ADMIN_EMAILS", "admin@example.com")

    app = build_app(
        workspace, "Overview", preserve_oauth_environment=True
    )

    assert not app.exception
    assert any(
        "Sign in to TidyLocal" in item.value for item in app.title
    )
    assert any(
        "A calmer way to organize your files" in item.value for item in app.header
    )
    assert any(button.label == "Continue with Google" for button in app.button)
    assert any(
        "You will be redirected to Google" in item.value for item in app.caption
    )
    assert not app.json
    assert not app.radio


def test_web_admin_identity_sees_admin_navigation_and_can_approve_folder(
    workspace, monkeypatch, tmp_path
):
    claims = {
        "is_logged_in": True,
        "email": "ADMIN@example.com",
        "email_verified": True,
        "name": "Workspace Admin",
    }
    configure_web_identity(monkeypatch, tmp_path, claims)
    app = build_app(
        workspace,
        "Administration",
        preserve_oauth_environment=True,
    )
    assert "Administration" in app.radio[0].options
    assert any("Workspace administration" in item.value for item in app.title)

    new_root = tmp_path / "new-web-root"
    new_root.mkdir()
    app.text_input(key="admin_folder_path").set_value(str(new_root)).run()
    click_button(app, "Approve folder")

    service, _ = workspace
    assert new_root.resolve() in service.approved


def test_web_user_defaults_to_user_and_cannot_open_admin_page_or_approve(
    workspace, monkeypatch, tmp_path
):
    claims = {
        "is_logged_in": True,
        "email": "user@example.com",
        "email_verified": True,
        "name": "Workspace User",
    }
    configure_web_identity(monkeypatch, tmp_path, claims)
    monkeypatch.setenv("OAUTH_ALLOWED_EMAILS", "admin@example.com, USER@example.com")
    app = build_app(
        workspace,
        "Administration",
        preserve_oauth_environment=True,
    )
    assert "Administration" not in app.radio[0].options
    assert app.session_state["page"] == "Overview"
    assert any("Role: User" in item.value for item in app.caption)

    service, root = workspace
    with pytest.raises(PermissionError, match="administrator"):
        service.approve_folder(root)


def test_web_identity_outside_allowlist_is_denied_before_workspace_access(
    workspace, monkeypatch, tmp_path
):
    claims = {
        "is_logged_in": True,
        "email": "visitor@example.com",
        "email_verified": True,
        "name": "Unlisted Visitor",
    }
    configure_web_identity(monkeypatch, tmp_path, claims)
    monkeypatch.setenv("OAUTH_ALLOWED_EMAILS", "admin@example.com, user@example.com")

    app = build_app(
        workspace,
        "Overview",
        preserve_oauth_environment=True,
    )

    assert any("not on the TidyLocal sign-in allowlist" in item.value for item in app.error)
    assert not app.radio
