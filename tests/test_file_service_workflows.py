import hashlib
import json
from pathlib import Path

import pytest

from file_service import Change, FileService


def test_approval_is_idempotent_and_can_be_removed(workspace):
    service, root = workspace

    assert service.approve_folder(root) == root.resolve()
    assert service.approved == [root.resolve()]

    service.remove_approval(root)

    assert service.approved == []
    assert service.scan() == []


def test_approval_rejects_files_missing_paths_and_protected_folder_names(tmp_path):
    service = FileService(tmp_path / "state")
    file_path = tmp_path / "document.txt"
    file_path.write_text("not a folder", encoding="utf-8")
    protected = tmp_path / "Windows"
    protected.mkdir()

    with pytest.raises(ValueError, match="Choose a folder"):
        service.approve_folder(file_path)
    with pytest.raises(FileNotFoundError):
        service.approve_folder(tmp_path / "missing")
    with pytest.raises(ValueError, match="system roots"):
        service.approve_folder(protected)


@pytest.mark.parametrize("folder", ["", " \t"])
def test_approval_rejects_blank_folder_path_without_approving_current_directory(
    tmp_path, folder
):
    service = FileService(tmp_path / "state")

    with pytest.raises(ValueError, match="Enter a folder path"):
        service.approve_folder(folder)

    assert Path.cwd() not in service.approved


def test_scan_returns_metadata_categories_hidden_files_and_nested_files(workspace):
    service, root = workspace

    records = service.scan()
    by_name = {record.name: record for record in records}

    assert set(by_name) == {
        "same-a.txt",
        "same-b.txt",
        "report.md",
        "photo.png",
        ".hidden.txt",
        "notes.log",
    }
    assert by_name["photo.png"].category == "Images"
    assert by_name["report.md"].category == "Text files"
    assert by_name[".hidden.txt"].hidden is True
    assert by_name["same-a.txt"].size == len("duplicate contents")
    assert by_name["notes.log"].path == str(root / "nested" / "notes.log")
    assert by_name["same-a.txt"].status == "Ready"
    assert by_name["same-a.txt"].modified is not None


def test_scan_respects_excluded_directories_and_cancellation(workspace):
    service, root = workspace
    excluded = root / "nested"
    service.excluded.add(excluded.resolve())

    records = service.scan()

    assert "notes.log" not in {record.name for record in records}
    assert service.scan(cancel_check=lambda: True) == []


def test_scan_skips_symlink_files_instead_of_emitting_duplicate_records(workspace):
    service, root = workspace
    alias = root / "alias.txt"
    try:
        alias.symlink_to(root / "same-a.txt")
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"Symlinks are unavailable: {exc}")

    records = service.scan()

    assert "alias.txt" not in {record.name for record in records}
    assert len([record for record in records if record.path.endswith("same-a.txt")]) == 1


def test_safe_path_rejects_paths_outside_root_and_missing_files(workspace, tmp_path):
    service, root = workspace

    with pytest.raises(PermissionError, match="outside"):
        service.hash_file(tmp_path / "outside.txt")
    with pytest.raises(FileNotFoundError):
        service.hash_file(root / "missing.txt")


def test_hash_file_returns_full_and_first_megabyte_sha256(workspace):
    service, root = workspace
    content = b"a" * (1024 * 1024) + b"tail"
    path = root / "large.bin"
    path.write_bytes(content)

    assert service.hash_file(path) == hashlib.sha256(content).hexdigest()
    assert service.hash_file(path, partial=True) == hashlib.sha256(
        content[: 1024 * 1024]
    ).hexdigest()


def test_text_preview_is_limited_and_rejects_unsupported_or_unapproved_files(
    workspace, tmp_path
):
    service, root = workspace
    outside = tmp_path / "outside.txt"
    outside.write_text("outside secret", encoding="utf-8")
    linked_file = root / "linked.txt"
    try:
        linked_file.symlink_to(outside)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"Symlinks are unavailable: {exc}")

    assert service.read_text_preview(root / "same-a.txt", max_bytes=4) == "dupl"
    unicode_file = root / "unicode.txt"
    unicode_file.write_text("éé", encoding="utf-8")
    assert service.read_text_preview(unicode_file, max_bytes=3) == "é�"
    assert service.read_text_preview(root / "photo.png") is None
    with pytest.raises(PermissionError, match="Symbolic links"):
        service.read_text_preview(linked_file)
    with pytest.raises(PermissionError, match="outside"):
        service.read_text_preview(outside)
    with pytest.raises(ValueError, match="cannot be negative"):
        service.read_text_preview(root / "same-a.txt", max_bytes=-1)


def test_move_preview_is_dry_run_and_builds_category_destinations(workspace):
    service, root = workspace
    records = [record for record in service.scan() if record.name == "photo.png"]
    destination = root / "organized"

    changes = service.preview_move_by_category(records, destination)

    assert len(changes) == 1
    assert changes[0] == Change(
        source=str(root / "photo.png"),
        destination=str(destination / "Images" / "photo.png"),
        action="Move",
    )
    assert (root / "photo.png").exists()
    assert not destination.exists()


def test_move_preview_rejects_unapproved_destination(workspace, tmp_path):
    service, root = workspace
    record = next(record for record in service.scan() if record.name == "photo.png")

    with pytest.raises(PermissionError, match="outside"):
        service.preview_move_by_category([record], tmp_path / "outside")


def test_rename_preview_applies_prefix_suffix_and_replacement(workspace):
    service, root = workspace
    record = next(record for record in service.scan() if record.name == "report.md")

    changes = service.preview_rename(
        [record], prefix="2026_", suffix="_final", find="report", replace="summary"
    )

    assert changes[0].destination == str(root / "2026_summary_final.md")
    assert changes[0].status == "Planned"
    assert (root / "report.md").exists()


def test_rename_preview_marks_conflicting_and_invalid_names(workspace):
    service, root = workspace
    record = next(record for record in service.scan() if record.name == "report.md")
    (root / "existing.md").write_text("existing", encoding="utf-8")

    conflict = service.preview_rename([record], find="report", replace="existing")[0]
    invalid = service.preview_rename([record], prefix="bad/name")[0]

    assert conflict.error == "Conflict: destination already exists"
    assert invalid.error == "Invalid filename"
    assert conflict.status == invalid.status == "Skipped"


def test_rename_preview_does_not_mark_unchanged_filename_as_planned(workspace):
    service, root = workspace
    record = next(record for record in service.scan() if record.name == "report.md")

    change = service.preview_rename([record])[0]

    assert change.status == "Skipped"
    assert change.error == "Name is unchanged"


def test_apply_requires_explicit_confirmation(workspace):
    service, root = workspace
    change = service.preview_rename(
        [next(record for record in service.scan() if record.name == "report.md")],
        prefix="new-",
    )

    with pytest.raises(PermissionError, match="confirmation"):
        service.apply(change)

    assert (root / "report.md").exists()
    assert not (root / "new-report.md").exists()


def test_apply_moves_files_and_persists_activity_history(workspace):
    service, root = workspace
    records = [record for record in service.scan() if record.name == "photo.png"]
    changes = service.preview_move_by_category(records, root / "organized")

    result = service.apply(changes, confirmed=True)
    reloaded_service = FileService(service.state_dir)

    assert result["completed"] == 1
    assert result["failed"] == result["skipped"] == 0
    assert (root / "organized" / "Images" / "photo.png").read_bytes() == b"image bytes"
    assert reloaded_service.history()[0]["id"] == result["event"]["id"]


def test_apply_skips_existing_destination_without_overwriting(workspace):
    service, root = workspace
    source = root / "report.md"
    destination = root / "already-there.md"
    destination.write_text("keep this", encoding="utf-8")
    changes = service.preview_rename(
        [next(record for record in service.scan() if record.name == source.name)],
        find="report",
        replace="already-there",
    )

    result = service.apply(changes, confirmed=True)

    assert result["completed"] == 0
    assert result["skipped"] == 1
    assert source.exists()
    assert destination.read_text(encoding="utf-8") == "keep this"


def test_apply_can_overwrite_when_explicitly_enabled(workspace):
    service, root = workspace
    source = root / "report.md"
    destination = root / "already-there.md"
    destination.write_text("old content", encoding="utf-8")
    change = Change(str(source), str(destination), "Rename")

    result = service.apply([change], confirmed=True, allow_overwrite=True)

    assert result["completed"] == 1
    assert destination.read_text(encoding="utf-8") == "# Monthly report"
    assert not source.exists()


def test_apply_records_failed_paths_and_does_not_move_unapproved_source(
    workspace, tmp_path
):
    service, root = workspace
    outside = tmp_path / "outside.txt"
    outside.write_text("outside", encoding="utf-8")
    change = Change(str(outside), str(root / "renamed.txt"), "Rename")

    result = service.apply([change], confirmed=True)

    assert result["failed"] == 1
    assert result["completed"] == 0
    assert outside.read_text(encoding="utf-8") == "outside"
    assert service.history()[0]["changes"][0]["status"] == "Failed"


def test_undo_reverses_completed_changes_and_rejects_unknown_event(workspace):
    service, root = workspace
    record = next(record for record in service.scan() if record.name == "report.md")
    result = service.apply(service.preview_rename([record], prefix="new-"), confirmed=True)

    undo_result = service.undo(result["event"]["id"])

    assert undo_result["completed"] == 1
    assert (root / "report.md").exists()
    assert not (root / "new-report.md").exists()
    assert len(service.history()) == 2
    with pytest.raises(KeyError, match="not found"):
        service.undo("missing-event")


def test_history_returns_empty_for_invalid_json(workspace):
    service, _ = workspace
    service.history_path.write_text("{", encoding="utf-8")

    assert service.history() == []


def test_approval_boundary_handles_nested_and_sibling_paths(tmp_path):
    service = FileService(tmp_path / "state")
    root = tmp_path / "approved"
    sibling = tmp_path / "approved-sibling"
    root.mkdir()
    sibling.mkdir()
    (root / "file.txt").write_text("inside", encoding="utf-8")
    (sibling / "file.txt").write_text("outside", encoding="utf-8")
    service.approve_folder(root)

    assert service.hash_file(root / "file.txt") == hashlib.sha256(b"inside").hexdigest()
    with pytest.raises(PermissionError):
        service.hash_file(sibling / "file.txt")


def test_apply_can_override_only_destination_conflicts(workspace):
    service, root = workspace
    record = next(record for record in service.scan() if record.name == "report.md")
    invalid_record = next(record for record in service.scan() if record.name == "photo.png")
    (root / "already.md").write_text("keep", encoding="utf-8")
    conflicts = service.preview_rename(
        [record], find="report", replace="already"
    )
    invalid = service.preview_rename([invalid_record], prefix="bad/name")

    result = service.apply(conflicts + invalid, confirmed=True, allow_overwrite=True)

    assert result["completed"] == 1
    assert result["skipped"] == 1
    assert (root / "already.md").read_text(encoding="utf-8") == "# Monthly report"
    assert not (root / "report.md").exists()
    assert (root / "photo.png").exists()


def test_scan_excludes_symlink_directories(workspace):
    service, root = workspace
    alias = root / "linked-nested"
    try:
        alias.symlink_to(root / "nested", target_is_directory=True)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"Directory symlinks are unavailable: {exc}")

    paths = [record.path for record in service.scan()]

    assert str(alias) not in paths
