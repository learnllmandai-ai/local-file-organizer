from pathlib import Path

import pytest

from file_service import FileService


@pytest.fixture
def workspace(tmp_path: Path) -> tuple[FileService, Path]:
    root = tmp_path / "approved"
    root.mkdir()
    (root / "same-a.txt").write_text("duplicate contents", encoding="utf-8")
    (root / "same-b.txt").write_text("duplicate contents", encoding="utf-8")
    (root / "report.md").write_text("# Monthly report", encoding="utf-8")
    (root / "photo.png").write_bytes(b"image bytes")
    (root / ".hidden.txt").write_text("hidden content", encoding="utf-8")
    nested = root / "nested"
    nested.mkdir()
    (nested / "notes.log").write_text("nested notes", encoding="utf-8")

    service = FileService(tmp_path / "state")
    service.approve_folder(root)
    return service, root
