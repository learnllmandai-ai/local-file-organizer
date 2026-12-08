from __future__ import annotations

import hashlib
import json
import os
import shutil
import threading
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable


CATEGORIES = {
    "Images": {".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".heic"},
    "Videos": {".mp4", ".mov", ".mkv", ".avi", ".webm"},
    "Audio": {".mp3", ".wav", ".flac", ".m4a", ".ogg"},
    "Documents": {".doc", ".docx", ".odt", ".rtf"},
    "PDFs": {".pdf"},
    "Spreadsheets": {".xls", ".xlsx", ".csv", ".ods"},
    "Presentations": {".ppt", ".pptx", ".odp"},
    "Archives": {".zip", ".7z", ".rar", ".tar", ".gz"},
    "Applications": {".exe", ".msi", ".app", ".dmg", ".deb", ".rpm"},
    "Code": {".py", ".js", ".ts", ".tsx", ".java", ".go", ".rs", ".html", ".css"},
    "Text files": {".txt", ".md", ".log", ".json", ".yaml", ".yml"},
    "Temporary files": {".tmp", ".temp", ".bak", ".crdownload", ".part"},
}
PROTECTED_NAMES = {"Windows", "Program Files", "Program Files (x86)", "System32", "/", "Library", "System"}
TEXT_PREVIEW_EXTENSIONS = {
    ".txt",
    ".md",
    ".json",
    ".csv",
    ".py",
    ".log",
    ".yaml",
    ".yml",
    ".toml",
    ".ini",
    ".html",
    ".css",
    ".js",
}
_STATE_LOCK = threading.RLock()


@dataclass
class FileRecord:
    name: str
    path: str
    extension: str
    category: str
    size: int
    created: str | None
    modified: str | None
    accessed: str | None
    hidden: bool
    status: str = "Ready"
    hash: str | None = None


@dataclass
class Change:
    source: str
    destination: str
    action: str
    status: str = "Planned"
    error: str | None = None


def _iso(timestamp: float | None) -> str | None:
    if timestamp is None:
        return None
    return datetime.fromtimestamp(timestamp, tz=timezone.utc).astimezone().isoformat(timespec="seconds")


def category_for(path: Path) -> str:
    suffix = path.suffix.lower()
    for category, extensions in CATEGORIES.items():
        if suffix in extensions:
            return category
    return "Other"


class FileService:
    """Local filesystem service. Every operation requires an approved root."""

    def __init__(
        self,
        state_dir: str | Path | None = None,
        *,
        persist_approvals: bool = False,
        can_manage_roots: bool = True,
        actor_email: str | None = None,
    ):
        self.state_dir = (
            Path(state_dir).expanduser()
            if state_dir
            else Path.home() / ".secure-organizer"
        )
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.history_path = self.state_dir / "activity.json"
        self.settings_path = self.state_dir / "settings.json"
        self.approved: list[Path] = []
        self.excluded: set[Path] = set()
        self.persist_approvals = persist_approvals
        self.can_manage_roots = can_manage_roots
        self.actor_email = actor_email
        self._settings_mtime: int | None = -1
        self.refresh_approved()

    def refresh_approved(self) -> None:
        if not self.persist_approvals:
            return
        with _STATE_LOCK:
            try:
                modified = self.settings_path.stat().st_mtime_ns
            except FileNotFoundError:
                modified = None
            if modified == self._settings_mtime:
                return
            self.approved = self._load_approved()
            self._settings_mtime = modified

    def _load_approved(self) -> list[Path]:
        if not self.settings_path.exists():
            return []
        try:
            settings = json.loads(self.settings_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"Could not parse {self.settings_path}.") from exc
        if not isinstance(settings, dict):
            raise ValueError(f"Invalid settings format in {self.settings_path}.")
        roots = settings.get("approved_roots", [])
        if not isinstance(roots, list) or not all(isinstance(root, str) for root in roots):
            raise ValueError(f"Invalid approved_roots setting in {self.settings_path}.")
        approved: list[Path] = []
        for root in roots:
            path = Path(root).expanduser().resolve(strict=False)
            if path.name in PROTECTED_NAMES or path == Path(path.anchor):
                raise ValueError(f"Protected folder found in {self.settings_path}.")
            if path not in approved:
                approved.append(path)
        return approved

    def _save_approved(self, approved: list[Path]) -> None:
        payload = {"approved_roots": [str(path) for path in approved]}
        temporary_path = self.settings_path.with_name(
            f"{self.settings_path.name}.{uuid.uuid4().hex}.tmp"
        )
        temporary_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        temporary_path.replace(self.settings_path)
        self._settings_mtime = self.settings_path.stat().st_mtime_ns

    def _require_root_admin(self) -> None:
        if not self.can_manage_roots:
            raise PermissionError("Only an administrator can manage approved folders.")

    def approve_folder(self, folder: str | Path) -> Path:
        self._require_root_admin()
        folder_path = str(folder).strip()
        if not folder_path:
            raise ValueError("Enter a folder path before approving.")
        path = Path(folder_path).expanduser().resolve(strict=True)
        if not path.is_dir():
            raise ValueError("Choose a folder, not a file.")
        if path.name in PROTECTED_NAMES or path == Path(path.anchor):
            raise ValueError("For safety, system roots and protected folders cannot be approved.")
        with _STATE_LOCK:
            self.refresh_approved()
            if path not in self.approved:
                updated = [*self.approved, path]
                if self.persist_approvals:
                    self._save_approved(updated)
                self.approved = updated
        return path

    def remove_approval(self, folder: str | Path) -> None:
        self._require_root_admin()
        path = Path(folder).expanduser().resolve()
        with _STATE_LOCK:
            self.refresh_approved()
            updated = [item for item in self.approved if item != path]
            if updated != self.approved and self.persist_approvals:
                self._save_approved(updated)
            self.approved = updated

    def _approved_root(self, candidate: str | Path) -> Path:
        self.refresh_approved()
        path = Path(candidate).expanduser().resolve(strict=False)
        for root in self.approved:
            try:
                path.relative_to(root)
                return root
            except ValueError:
                continue
        raise PermissionError("This path is outside the folders you approved.")

    def _safe_path(self, candidate: str | Path, *, must_exist: bool = False) -> Path:
        candidate_path = Path(candidate).expanduser()
        if must_exist and candidate_path.is_symlink():
            raise PermissionError("Symbolic links are skipped by default.")
        path = candidate_path.resolve(strict=False)
        self._approved_root(path)
        if must_exist and not path.exists():
            raise FileNotFoundError(str(path))
        return path

    def scan(self, *, cancel_check=None) -> list[FileRecord]:
        self.refresh_approved()
        records: list[FileRecord] = []
        for root in self.approved:
            for current, dirs, files in os.walk(root, followlinks=False):
                current_path = Path(current)
                dirs[:] = [d for d in dirs if (current_path / d).resolve() not in self.excluded and not (current_path / d).is_symlink()]
                if cancel_check and cancel_check():
                    break
                for name in files:
                    path = current_path / name
                    if path.is_symlink():
                        continue
                    try:
                        safe = self._safe_path(path, must_exist=True)
                        stat = safe.stat()
                        records.append(FileRecord(
                            name=safe.name, path=str(safe), extension=safe.suffix.lower() or "(none)",
                            category=category_for(safe), size=stat.st_size, created=_iso(getattr(stat, "st_birthtime", None) or getattr(stat, "st_ctime", None)),
                            modified=_iso(stat.st_mtime), accessed=_iso(stat.st_atime), hidden=safe.name.startswith("."),
                        ))
                    except (OSError, PermissionError):
                        records.append(FileRecord(name=name, path=str(path), extension=path.suffix.lower() or "(none)", category="Unknown or other files", size=0, created=None, modified=None, accessed=None, hidden=name.startswith("."), status="Could not access"))
        return records

    def hash_file(self, path: str | Path, partial: bool = False) -> str:
        safe = self._safe_path(path, must_exist=True)
        digest = hashlib.sha256()
        with safe.open("rb") as handle:
            if partial:
                digest.update(handle.read(1024 * 1024))
            else:
                for block in iter(lambda: handle.read(1024 * 1024), b""):
                    digest.update(block)
        return digest.hexdigest()

    def read_text_preview(self, path: str | Path, max_bytes: int = 4096) -> str | None:
        candidate = Path(path)
        if candidate.suffix.lower() not in TEXT_PREVIEW_EXTENSIONS:
            return None
        if max_bytes < 0:
            raise ValueError("Preview size cannot be negative.")
        safe = self._safe_path(candidate, must_exist=True)
        if not safe.is_file():
            return None
        try:
            with safe.open("rb") as handle:
                return handle.read(max_bytes).decode("utf-8", errors="replace")
        except OSError:
            return None

    def preview_move_by_category(self, records: Iterable[FileRecord], destination: str | Path) -> list[Change]:
        dest = self._safe_path(destination)
        changes: list[Change] = []
        for record in records:
            source = self._safe_path(record.path, must_exist=True)
            target = dest / record.category / source.name
            if source == target:
                continue
            changes.append(Change(str(source), str(target), "Move"))
        return changes

    def preview_rename(self, records: Iterable[FileRecord], prefix: str = "", suffix: str = "", find: str = "", replace: str = "") -> list[Change]:
        changes: list[Change] = []
        for record in records:
            source = self._safe_path(record.path, must_exist=True)
            stem = source.stem.replace(find, replace)
            new_name = f"{prefix}{stem}{suffix}{source.suffix}"
            invalid_name = (
                new_name in {"", ".", ".."}
                or any(char in new_name for char in '<>:/\\|?*"')
            )
            target = source if invalid_name else source.with_name(new_name)
            if invalid_name:
                error = "Invalid filename"
            elif target == source:
                error = "Name is unchanged"
            elif target.exists():
                error = "Conflict: destination already exists"
            else:
                error = None
            status = "Skipped" if error else "Planned"
            changes.append(
                Change(str(source), str(target), "Rename", status=status, error=error)
            )
        return changes

    def apply(self, changes: Iterable[Change], *, confirmed: bool = False, allow_overwrite: bool = False) -> dict:
        if not confirmed:
            raise PermissionError("Explicit confirmation is required before changing files.")
        applied: list[Change] = []
        for change in changes:
            try:
                source = self._safe_path(change.source, must_exist=True)
                dest = self._safe_path(change.destination)
                self._approved_root(dest)
                if change.error:
                    if allow_overwrite and change.error == "Conflict: destination already exists":
                        change.error = None
                        change.status = "Planned"
                    else:
                        change.status, change.error = "Skipped", change.error
                        continue
                if dest.exists() and not allow_overwrite:
                    change.status, change.error = "Skipped", "Destination exists; overwrite is disabled"
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                if source.is_dir():
                    raise IsADirectoryError("Folders are not moved by this operation")
                shutil.move(str(source), str(dest))
                change.status = "Completed"
                applied.append(change)
            except (OSError, PermissionError, ValueError) as exc:
                change.status, change.error = "Failed", str(exc)
        event = {"id": str(uuid.uuid4()), "time": datetime.now().astimezone().isoformat(timespec="seconds"), "operation": "file changes", "changes": [asdict(c) for c in changes], "confirmed": True}
        if self.actor_email:
            event["actor"] = self.actor_email
        with _STATE_LOCK:
            history = self._load_history()
            history.insert(0, event)
            temporary_path = self.history_path.with_name(
                f"{self.history_path.name}.{uuid.uuid4().hex}.tmp"
            )
            temporary_path.write_text(json.dumps(history, indent=2), encoding="utf-8")
            temporary_path.replace(self.history_path)
        return {"event": event, "completed": len(applied), "failed": sum(c.status == "Failed" for c in changes), "skipped": sum(c.status == "Skipped" for c in changes)}

    def undo(self, event_id: str) -> dict:
        self.refresh_approved()
        event = next((item for item in self._load_history() if item["id"] == event_id), None)
        if not event:
            raise KeyError("Activity entry not found.")
        reversals = [Change(item["destination"], item["source"], "Undo") for item in event["changes"] if item["status"] == "Completed"]
        return self.apply(reversals, confirmed=True)

    def _load_history(self) -> list[dict]:
        if not self.history_path.exists():
            return []
        try:
            return json.loads(self.history_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return []

    def history(self) -> list[dict]:
        return self._load_history()
