"""Additional boundary and regression tests for TidyLocal.

These tests intentionally focus on small, deterministic units and safety
boundaries so they run quickly without touching a user's real folders.
"""

from pathlib import Path
import os

import pandas as pd
import pytest

import desktop_launcher
from file_service import CATEGORIES, Change, FileRecord, category_for
from oauth_config import (
    missing_oauth_fields,
    oauth_configuration,
    oauth_enabled,
    oauth_redirect_target,
)

# Importing the Streamlit module outside AppTest must not attempt OIDC login.
os.environ["OAUTH_ENABLED"] = ""
from streamlit_app import (
    build_markdown_summary,
    category_icon,
    format_size,
    format_timestamp,
    interpret_human_suggestion,
    records_df,
)


def test_category_for_is_case_insensitive_and_handles_unknown_extensions():
    assert category_for(Path("PHOTO.JpG")) == "Images"
    assert category_for(Path("data.CSV")) == "Spreadsheets"
    assert category_for(Path("README")) == "Other"


@pytest.mark.parametrize(
    ("extension", "expected"),
    [(extension, category) for category, extensions in CATEGORIES.items() for extension in sorted(extensions)],
)
def test_every_declared_extension_maps_to_its_category(extension, expected):
    assert category_for(Path("sample" + extension)) == expected


def test_file_service_apply_skips_previously_skipped_change(workspace):
    service, root = workspace
    record = next(item for item in service.scan() if item.name == "report.md")
    change = service.preview_rename([record])[0]

    result = service.apply([change], confirmed=True)

    assert result["completed"] == 0
    assert result["skipped"] == 1
    assert (root / "report.md").exists()


def test_file_service_undo_does_not_overwrite_existing_original(workspace):
    service, root = workspace
    record = next(item for item in service.scan() if item.name == "report.md")
    result = service.apply(
        service.preview_rename([record], prefix="renamed-"), confirmed=True
    )
    (root / "report.md").write_text("newer content", encoding="utf-8")

    undo = service.undo(result["event"]["id"])

    assert undo["completed"] == 0
    assert (root / "report.md").read_text(encoding="utf-8") == "newer content"
    assert (root / "renamed-report.md").exists()


def test_file_service_scan_reports_inaccessible_file_without_crashing(workspace, monkeypatch):
    service, root = workspace
    original = service._safe_path

    def fail_for_one(path, *, must_exist=False):
        if Path(path).name == "report.md":
            raise OSError("simulated access error")
        return original(path, must_exist=must_exist)

    monkeypatch.setattr(service, "_safe_path", fail_for_one)
    record = next(item for item in service.scan() if item.name == "report.md")

    assert record.status == "Could not access"
    assert record.size == 0


@pytest.mark.parametrize(
    ("value", "expected"),
    [("1", True), ("true", True), ("YES", True), ("on", True), ("0", False), ("", False)],
)
def test_oauth_enabled_accepts_supported_boolean_values(value, expected):
    assert oauth_enabled({"OAUTH_ENABLED": value}) is expected


def test_missing_oauth_fields_preserves_required_order():
    assert missing_oauth_fields({}) == [
        "OAUTH_CLIENT_ID",
        "OAUTH_CLIENT_SECRET",
        "OAUTH_REDIRECT_URI",
        "OAUTH_COOKIE_SECRET",
        "OAUTH_SERVER_METADATA_URL",
    ]


def test_oauth_redirect_target_returns_none_when_disabled():
    assert oauth_redirect_target({"OAUTH_ENABLED": "false"}) is None


@pytest.mark.parametrize(
    "redirect_uri",
    [
        "https://localhost:8501/oauth2callback",
        "http://example.com:8501/oauth2callback",
        "http://localhost/oauth2callback",
        "http://localhost:8501/oauth2callback?code=bad",
        "http://user:pass@localhost:8501/oauth2callback",
    ],
)
def test_oauth_rejects_non_local_or_ambiguous_redirects(redirect_uri):
    environment = {
        "OAUTH_ENABLED": "true",
        "OAUTH_CLIENT_ID": "client",
        "OAUTH_CLIENT_SECRET": "secret",
        "OAUTH_REDIRECT_URI": redirect_uri,
        "OAUTH_COOKIE_SECRET": "x" * 32,
        "OAUTH_SERVER_METADATA_URL": "https://accounts.google.com/config",
    }

    with pytest.raises(ValueError):
        oauth_configuration(environment)


def test_find_port_only_checks_localhost(monkeypatch):
    addresses = []

    class Socket:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def bind(self, address):
            addresses.append(address)

    monkeypatch.setattr(desktop_launcher.socket, "socket", Socket)
    assert desktop_launcher.find_port(9123) == 9123
    assert addresses == [("127.0.0.1", 9123)]


def test_require_port_available_raises_actionable_error(monkeypatch):
    class BusySocket:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def bind(self, _address):
            raise OSError("busy")

    monkeypatch.setattr(desktop_launcher.socket, "socket", BusySocket)
    with pytest.raises(RuntimeError, match="OAuth redirect port 8501"):
        desktop_launcher.require_port_available(8501)


@pytest.mark.parametrize(
    ("number", "expected"),
    [(0, "0 B"), (1023, "1023 B"), (1024, "1.0 KB"), (1024**2, "1.0 MB"), (1024**3, "1.0 GB")],
)
def test_format_size_uses_human_readable_units(number, expected):
    assert format_size(number) == expected


def test_format_size_handles_none_and_fractional_bytes():
    assert format_size(None) == "0 B"
    assert format_size(1024 * 1.5) == "1.5 KB"


def test_format_timestamp_handles_empty_numeric_and_text_values():
    assert format_timestamp(None) == "—"
    assert format_timestamp("") == "—"
    assert format_timestamp("2026-12-07T12:34:56") == "2026-12-07 12:34"
    assert format_timestamp("plain text") == "plain text"


def test_category_icon_falls_back_for_unknown_category():
    assert category_icon("Unknown") == category_icon("Other")


def test_records_df_returns_stable_empty_schema():
    frame = records_df([])
    assert list(frame.columns) == [
        "name", "path", "extension", "category", "size", "created",
        "modified", "accessed", "hidden", "status", "hash",
    ]
    assert frame.empty


def test_records_df_preserves_file_record_values():
    record = FileRecord("a.txt", "/tmp/a.txt", ".txt", "Text files", 3, None, None, None, False)
    frame = records_df([record])
    assert frame.iloc[0]["name"] == "a.txt"
    assert frame.iloc[0]["size"] == 3


def test_markdown_summary_describes_empty_workspace():
    summary = build_markdown_summary(pd.DataFrame(), [])
    assert "Approved folders:** 0" in summary
    assert "No files scanned yet." in summary
    assert "0 B" in summary


def test_markdown_summary_sorts_categories_by_storage():
    frame = pd.DataFrame(
        [{"name": "small", "category": "Text files", "size": 1},
         {"name": "large", "category": "Images", "size": 10}]
    )
    summary = build_markdown_summary(frame, ["/approved"])
    assert summary.index("Images") < summary.index("Text files")


def test_interpret_suggestion_defaults_to_manual_review_for_blank_input():
    result = interpret_human_suggestion("  ", pd.DataFrame(), [])
    assert result["mode"] == "Move by category"
    assert result["summary"] == []
    assert result["destination"] == ""


def test_interpret_suggestion_extracts_rename_controls_and_categories():
    frame = pd.DataFrame([{"category": "Documents"}, {"category": "Images"}])
    result = interpret_human_suggestion(
        'Rename reports with prefix 2026_ and suffix _final; replace "draft" with "ready" in documents',
        frame,
        [],
    )
    assert result["mode"] == "Bulk rename"
    assert result["prefix"] == "2026_"
    assert result["suffix"] == "_final"
    assert result["find"] == "draft"
    assert result["replace"] == "ready"
    assert result["categories"] == ["Documents"]


def test_interpret_suggestion_resolves_safe_destination_under_first_root():
    frame = pd.DataFrame([{"category": "Images"}])
    result = interpret_human_suggestion("move photos into Organized/2026", frame, [Path("/approved")])
    assert result["destination"] == str(Path("/approved") / "Organized/2026")


def test_change_dataclass_defaults_to_planned_status():
    change = Change("a", "b", "Move")
    assert change.status == "Planned"
    assert change.error is None
