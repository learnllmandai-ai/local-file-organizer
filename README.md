# TidyLocal — secure local file organizer

TidyLocal is a cross-platform Streamlit dashboard paired with a local Python file service. The browser is only the interface; `file_service.py` owns all filesystem access and requires explicit approved roots before scanning or changing anything.

The desktop launcher bundles the dashboard and local file service into one app process. It binds only to `127.0.0.1`, opens a browser window automatically, and does not expose files to the internet.

## What is implemented

- Explicit folder approval and approval-boundary path validation.
- Local scanning with metadata, categories, search, filters, sorting, and summaries.
- Categories for common media, documents, code, archives, applications, temporary files, and unknown files.
- Dry-run previews for category moves and bulk renames.
- Safe move/rename application with confirmation, no overwrite by default, and partial-failure reporting.
- Duplicate detection using full SHA-256 hashes only after size/extension pre-filtering.
- Storage insights with CSV/JSON export.
- Local activity history and undo for completed moves/renames.
- Privacy/settings view documenting the local-only model.

## Architecture and safety

The Streamlit UI is the web dashboard. `FileService` is the local companion service. Each filesystem path is resolved and checked against an approved root; symlinks are skipped; system roots are refused; discovered files are never executed; and file contents never leave the machine. JSON is used for the portable prototype activity log.

This is a safe working prototype, not an installed desktop product. Native OS folder pickers, background scheduling, OS notifications, SQLite durability, and OS-specific permission prompts are future production work.

## Run

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run streamlit_app.py
```

Open the local URL shown by Streamlit. Start with a disposable test folder. Type its path, click **Approve folder**, then scan.

## Build the one-app desktop bundle

The repository includes a PyInstaller one-folder build. On Windows:

```powershell
.\build_windows.ps1
```

Then launch `dist\TidyLocal\TidyLocal.exe`. The launcher starts the embedded local dashboard and opens it in your browser. Build the same source separately on macOS or Linux using the included `TidyLocal.spec` and that platform's Python environment; PyInstaller builds are platform-specific.

For all three operating systems, push a version tag such as `v0.1.0` to GitHub. The workflow in `.github/workflows/build-bundles.yml` builds Windows, macOS, and Linux artifacts in parallel and stores them as downloadable workflow artifacts.

## Test

```bash
pytest -q
```

Tests create temporary sample folders only. They do not touch system folders or real user files.

## Known limitations

- Folder selection currently uses a path field because Streamlit has no portable native directory picker.
- The packaged desktop bundle is currently built with PyInstaller; signed installers and automatic updates are future work.
- GitHub Actions artifacts are unsigned; users may see an operating-system warning until signed installers are added.
- Scheduling, file watchers, desktop notifications, content previews, OS-specific permission dialogs, and database-backed multi-user persistence are not included.
- Creation time uses the best available platform metadata; last-access time can be disabled or coarse-grained by the operating system.
- The prototype is intentionally conservative: it does not delete files and does not overwrite existing destinations.
