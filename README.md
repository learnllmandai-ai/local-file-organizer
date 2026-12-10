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

Sign-in is optional. Leave `OAUTH_ENABLED=false` to run the local app without authentication; this preserves the single-user local behavior. When OAuth is enabled, set at least one verified administrator address in `OAUTH_ADMIN_EMAILS`. Matching addresses receive the admin role; other signed-in Google accounts receive the user role. For a public web deployment, optionally set `OAUTH_ALLOWED_EMAILS` to a comma-separated, case-insensitive list of accounts permitted to sign in. Admin addresses are implicitly allowed; listed non-admins remain users. Leave it empty to preserve the default where any Google account may sign in as a user.

You can use either `python desktop_launcher.py` (which selects the callback port) or `streamlit run streamlit_app.py --server.port 8501`; if you choose a different port, update `OAUTH_REDIRECT_URI` and the Google client's authorized redirect URI to match.

## Self-hosted web deployment with a custom domain

The desktop bundle and web runtime use the same dashboard but have different launch configurations. The desktop launcher remains bound to `127.0.0.1`. The web launcher also binds Streamlit to `127.0.0.1`; put a TLS reverse proxy or secure tunnel on the same host in front of it. Do not expose port `8501` directly to the internet.

The web runtime organizes files available to the always-on host computer or NAS. It cannot access files on a visitor's computer through the browser. Users share the host's approved folders; an architecture for per-device local agents or cloud uploads would be a separate feature.

1. Copy `.env.example` to `.env` on the host. Configure the Google client credentials, set `OAUTH_ENABLED=true`, and set `OAUTH_ADMIN_EMAILS` to one or more comma-separated administrator email addresses. Matching is case-insensitive. An address receives the admin role only when Google's `email_verified` claim is true; every other allowed signed-in Google account receives the user role. To restrict public sign-in, set `OAUTH_ALLOWED_EMAILS`; configured admin addresses are implicitly allowed.
2. Set `TIDYLOCAL_WEB_REDIRECT_URI` to the public HTTPS callback, for example `https://files.example.com/oauth2callback`. Keep `OAUTH_REDIRECT_URI` as the local desktop callback. Add **both** callback URLs to the authorized redirect URIs in Google Cloud.
3. Set `TIDYLOCAL_STATE_DIR` to a persistent, writable directory on the host (for example `/var/lib/tidylocal`). It stores approved folders and activity history; include it in the host's backup plan. Set `TIDYLOCAL_WEB_PORT` if the default local port `8501` is unavailable.
4. Point a DNS name you own to the host or tunnel, configure HTTPS, then run `python web_launcher.py`. The launcher requires a valid admin address and persistent state directory and only listens on loopback.

For a host reachable on ports 80 and 443, a minimal Caddy site can proxy the custom hostname and automatically manage TLS:

```caddyfile
files.example.com {
    reverse_proxy 127.0.0.1:8501
}
```

Replace `files.example.com` with your own hostname. If the host is behind a home router or NAT, use a properly secured tunnel or configure networking with care. Keep the web process running for the URL to remain available.

**Access warning:** when `OAUTH_ALLOWED_EMAILS` is empty, any Google account that can reach the sign-in page can use TidyLocal as a user; `OAUTH_ADMIN_EMAILS` grants admin privileges but does not restrict sign-in. When the allowlist is configured, only listed accounts and configured admins can sign in. Users can organize files in the host's approved folders. Use the allowlist together with HTTPS and a secured reverse proxy or tunnel before exposing the site publicly.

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

This is a local-first prototype, not an installed or signed desktop product. It does not provide a native OS folder picker, background scheduling, notifications, or automatic updates. Web mode runs with the host's filesystem permissions and shares host-approved roots across signed-in accounts; app roles do not isolate OS users. Review every dry-run preview before applying changes.

## License

MIT. See [LICENSE](LICENSE).
