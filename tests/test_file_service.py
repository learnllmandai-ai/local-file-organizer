from pathlib import Path

import pytest

from file_service import FileService


def build_service(tmp_path: Path) -> tuple[FileService, Path]:
    root = tmp_path / "approved"
    root.mkdir()
    (root / "photo.jpg").write_bytes(b"image")
    (root / "notes.txt").write_text("hello", encoding="utf-8")
    return FileService(tmp_path / "state"), root


def test_scan_only_approved_folder(tmp_path):
    service, root = build_service(tmp_path)
    service.approve_folder(root)
    records = service.scan()
    assert {record.name for record in records} == {"photo.jpg", "notes.txt"}


def test_rejects_unapproved_paths(tmp_path):
    service, root = build_service(tmp_path)
    service.approve_folder(root)
    with pytest.raises(PermissionError):
        service.preview_rename([type("R", (), {"path": str(tmp_path / "outside.txt")})()], prefix="x-")


def test_dry_run_does_not_change_files(tmp_path):
    service, root = build_service(tmp_path)
    service.approve_folder(root)
    records = service.scan()
    changes = service.preview_rename(records, prefix="new-")
    assert changes and all(change.status == "Planned" for change in changes)
    assert (root / "photo.jpg").exists()


def test_apply_requires_confirmation_and_supports_undo(tmp_path):
    service, root = build_service(tmp_path)
    service.approve_folder(root)
    destination = root / "organized"
    changes = service.preview_move_by_category(service.scan(), destination)
    with pytest.raises(PermissionError):
        service.apply(changes)
    result = service.apply(changes, confirmed=True)
    assert result["completed"] == 2
    assert (destination / "Images" / "photo.jpg").exists()
    undo = service.undo(result["event"]["id"])
    assert undo["completed"] == 2
    assert (root / "photo.jpg").exists()


def test_persistent_approvals_are_shared_but_users_cannot_manage_roots(tmp_path):
    _, root = build_service(tmp_path)
    state_dir = tmp_path / "web-state"
    admin = FileService(state_dir, persist_approvals=True)
    admin.approve_folder(root)

    user = FileService(
        state_dir,
        persist_approvals=True,
        can_manage_roots=False,
    )
    assert user.approved == [root.resolve()]
    assert {record.name for record in user.scan()} == {"photo.jpg", "notes.txt"}
    with pytest.raises(PermissionError, match="administrator"):
        user.approve_folder(root)
    with pytest.raises(PermissionError, match="administrator"):
        user.remove_approval(root)

    admin.remove_approval(root)
    assert user.scan() == []
    assert user.approved == []
