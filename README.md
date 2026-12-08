# TidyLocal

TidyLocal is a local-first file organizer with a Streamlit dashboard and a Python file service. It scans only folders you explicitly approve, previews changes before applying them, and keeps an activity log for undo. Files stay on your machine.

## Features

- Approve folders before scanning; path validation blocks access outside approved roots.
- Search, filter, sort, and browse files as cards or a table, with a read-only text preview for supported file types.
- Review storage by category, find large files, and export CSV, JSON, or Markdown summaries.
- Preview category moves and bulk renames before applying safe, non-overwriting changes.
- Find exact duplicates using SHA-256 after narrowing candidates by size and extension.
- Review local activity and undo completed moves or renames.
- Choose a light or dark appearance and use quick actions to move between common tasks.

## Run locally

Python 3.10 or newer is recommended.

```powershell
python -m venv .venv
# Windows:
.venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
python desktop_launcher.py
```

The launcher opens TidyLocal in your browser. Approve a small test folder before scanning it.

## Google sign-in (optional)

In Google Cloud Console, configure the OAuth consent screen and create a **Web application** OAuth client. For local sign-in, register this exact authorized redirect URI:

```text
http://localhost:8501/oauth2callback
```

Copy `.env.example` to `.env` beside the app and fill in `OAUTH_CLIENT_ID`, `OAUTH_CLIENT_SECRET`, and `OAUTH_COOKIE_SECRET`. Keep the Google metadata URL and `openid profile email` scopes, and set `OAUTH_ENABLED=true`. Generate a cookie secret locally with:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

When enabled, the app maps `.env` into a temporary Streamlit `[auth]` secrets file and removes it when the app process exits. It uses Streamlit's built-in `st.login`, `st.user`, and `st.logout`; OAuth authorization and token endpoints are discovered from `OAUTH_SERVER_METADATA_URL`. The older `OAUTH_AUTHORIZATION_URL` and `OAUTH_TOKEN_URL` entries, if present in an existing `.env`, are not used by Streamlit OIDC.

When sign-in is enabled, the launcher uses the port in `OAUTH_REDIRECT_URI` and will stop with an error if that port is busy. The callback URL in Google Cloud, `.env`, and the running app must match exactly. For a packaged build, copy `.env.example` beside `TidyLocal.exe` and fill it in there. `.env` and other `.env.*` files are ignored by Git; do not share or commit them.

If Google shows `Error 401: invalid_client`, confirm that `OAUTH_CLIENT_ID` and `OAUTH_CLIENT_SECRET` were copied from the same active **Web application** OAuth client in Google Cloud, and that its authorized redirect URI exactly matches `OAUTH_REDIRECT_URI`. Do not share the client secret when asking for help.

Sign-in is optional. Leave `OAUTH_ENABLED=false` to run the local app without authentication. You can use either `python desktop_launcher.py` (which selects the callback port) or `streamlit run streamlit_app.py --server.port 8501`; if you choose a different port, update `OAUTH_REDIRECT_URI` and the Google client's authorized redirect URI to match.

## Desktop bundle

Build a one-folder bundle on Windows:

```powershell
.\build_windows.ps1
```

The script checks dependency-install and PyInstaller exit codes, uses a fresh temporary work directory, and verifies that the executable was produced. Launch `dist\TidyLocal\TidyLocal.exe`. Close a running bundle before rebuilding; if Windows or OneDrive still locks the old output, remove the generated `dist\TidyLocal` folder and retry. PyInstaller builds are platform-specific. GitHub Actions can build Windows, macOS, and Linux artifacts when a `v*` version tag is pushed.

## Tests

```powershell
python -m pytest -q
```

The automated suite exercises folder approval and path boundaries, metadata scanning, symlink/exclusion behavior, hashing, move/rename previews and application, overwrite protection, history and undo, each dashboard page, onboarding and scanning flows, browser filters and previews, organizer actions, duplicate detection, storage exports, settings, OAuth secret masking, and the desktop launcher. Tests use temporary folders only; they do not scan or change personal files.

GitHub Actions runs the same suite on Windows and Ubuntu for pushes and pull requests.

## Safety and limitations

The UI delegates file access to `file_service.py`. The service checks paths against approved roots, skips symlinks, refuses protected system roots, does not execute discovered files, and does not overwrite existing destinations. File contents are not uploaded.

This is a local prototype, not an installed or signed desktop product. It does not provide a native OS folder picker, background scheduling, notifications, or automatic updates. Review every dry-run preview before applying changes.

## License

MIT. See [LICENSE](LICENSE).
