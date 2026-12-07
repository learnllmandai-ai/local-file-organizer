from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

from file_service import CATEGORIES, FileRecord, FileService


st.set_page_config(
    page_title="TidyLocal",
    page_icon=":material/folder_managed:",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Session state initialization
# ---------------------------------------------------------------------------
st.session_state.setdefault("service", FileService())
st.session_state.setdefault("records", [])
st.session_state.setdefault("onboarding_done", False)
st.session_state.setdefault("onboarding_step", 1)
st.session_state.setdefault("theme_mode", "Auto")
st.session_state.setdefault("human_suggestions", [])
st.session_state.setdefault(
    "page",
    "Onboarding" if not st.session_state["onboarding_done"] else "Overview",
)
service: FileService = st.session_state.service


# ---------------------------------------------------------------------------
# Feature 1: Display mode (Auto / Dark / Light) + adaptive styling
# ---------------------------------------------------------------------------
def apply_theme_css(mode: str) -> None:
    if mode == "Dark":
        theme_vars = """
        --tl-bg: #0e1117;
        --tl-surface: rgba(255, 255, 255, 0.04);
        --tl-border: rgba(255, 255, 255, 0.14);
        --tl-text: #f3f4f6;
        --tl-muted: rgba(243, 244, 246, 0.72);
        --tl-hero-bg: linear-gradient(135deg, rgba(16, 185, 129, 0.14), rgba(59, 130, 246, 0.12));
        """
        app_bg = ".stApp { background-color: #0e1117; color: #f3f4f6; }"
    elif mode == "Light":
        theme_vars = """
        --tl-bg: #f8fafc;
        --tl-surface: rgba(15, 23, 42, 0.03);
        --tl-border: rgba(15, 23, 42, 0.14);
        --tl-text: #0f172a;
        --tl-muted: rgba(15, 23, 42, 0.70);
        --tl-hero-bg: linear-gradient(135deg, rgba(16, 185, 129, 0.12), rgba(59, 130, 246, 0.10));
        """
        app_bg = ".stApp { background-color: #f8fafc; color: #0f172a; }"
    else:
        theme_vars = """
        --tl-surface: rgba(128, 128, 128, 0.05);
        --tl-border: rgba(128, 128, 128, 0.22);
        --tl-text: inherit;
        --tl-muted: inherit;
        --tl-hero-bg: linear-gradient(135deg, rgba(16, 185, 129, 0.10), rgba(59, 130, 246, 0.08));
        """
        app_bg = ""

    st.markdown(
        f"""
        <style>
        :root {{
            {theme_vars}
        }}
        {app_bg}
        .block-container {{
            padding-top: 1.6rem;
            padding-bottom: 2.5rem;
            max-width: 1280px;
        }}
        .tl-hero {{
            padding: 1.5rem 1.75rem;
            border-radius: 16px;
            border: 1px solid var(--tl-border);
            background: var(--tl-hero-bg);
            margin-bottom: 1.25rem;
        }}
        .tl-hero h1 {{
            margin: 0 0 0.35rem 0;
            font-size: 1.85rem;
            font-weight: 700;
            letter-spacing: -0.02em;
        }}
        .tl-hero p {{
            margin: 0;
            opacity: 0.85;
            font-size: 0.98rem;
            line-height: 1.5;
        }}
        .tl-pill {{
            display: inline-block;
            padding: 0.2rem 0.65rem;
            border-radius: 999px;
            font-size: 0.76rem;
            font-weight: 600;
            border: 1px solid rgba(16, 185, 129, 0.35);
            background: rgba(16, 185, 129, 0.12);
            color: #10b981;
            margin-bottom: 0.6rem;
        }}
        .tl-card {{
            padding: 1rem 1.1rem;
            border-radius: 12px;
            border: 1px solid var(--tl-border);
            background: var(--tl-surface);
            margin-bottom: 0.75rem;
        }}
        .tl-file-card {{
            padding: 0.9rem 1rem;
            border-radius: 12px;
            border: 1px solid var(--tl-border);
            background: var(--tl-surface);
            margin-bottom: 0.75rem;
            min-height: 118px;
        }}
        .tl-file-name {{
            font-weight: 600;
            font-size: 0.95rem;
            word-break: break-word;
            margin-bottom: 0.25rem;
        }}
        .tl-file-meta {{
            font-size: 0.8rem;
            opacity: 0.78;
            line-height: 1.45;
        }}
        .tl-step-bar {{
            display: flex;
            gap: 0.5rem;
            margin-bottom: 1.25rem;
        }}
        .tl-step-chip {{
            flex: 1;
            text-align: center;
            padding: 0.5rem 0.75rem;
            border-radius: 10px;
            font-size: 0.84rem;
            font-weight: 600;
            border: 1px solid var(--tl-border);
            background: var(--tl-surface);
            opacity: 0.65;
        }}
        .tl-step-chip.active {{
            border-color: rgba(16, 185, 129, 0.55);
            background: rgba(16, 185, 129, 0.14);
            opacity: 1;
        }}
        .tl-step-chip.done {{
            border-color: rgba(59, 130, 246, 0.45);
            background: rgba(59, 130, 246, 0.10);
            opacity: 0.9;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


apply_theme_css(st.session_state.theme_mode)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
CATEGORY_ICONS = {
    "Documents": "📄",
    "Images": "🖼️",
    "Audio": "🎵",
    "Video": "🎬",
    "Archives": "🗜️",
    "Code": "💻",
    "Spreadsheets": "📊",
    "Presentations": "📽️",
    "Installers": "📦",
    "Other": "📁",
}

TEXT_PREVIEW_EXTS = {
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


def format_size(num_bytes: int | float) -> str:
    size = float(num_bytes or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024.0 or unit == "TB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024.0
    return f"{size:.1f} TB"


def format_timestamp(value: object) -> str:
    if value is None or value == "":
        return "—"
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(value).strftime("%Y-%m-%d %H:%M")
        except (OSError, ValueError):
            return str(value)
    return str(value)[:16].replace("T", " ")


def category_icon(category: str) -> str:
    return CATEGORY_ICONS.get(category, "📁")


def records_df(records: list[FileRecord]) -> pd.DataFrame:
    if not records:
        return pd.DataFrame(
            columns=[
                "name",
                "path",
                "extension",
                "category",
                "size",
                "created",
                "modified",
                "accessed",
                "hidden",
                "status",
                "hash",
            ]
        )
    return pd.DataFrame([r.__dict__ for r in records])


def read_safe_preview(file_path: str, max_bytes: int = 4096) -> str | None:
    p = Path(file_path)
    if p.suffix.lower() not in TEXT_PREVIEW_EXTS or not p.is_file():
        return None
    try:
        with p.open("r", encoding="utf-8", errors="replace") as fh:
            return fh.read(max_bytes)
    except OSError:
        return None


def build_markdown_summary(df: pd.DataFrame, approved_roots: list) -> str:
    lines = [
        "# TidyLocal Workspace Summary",
        f"- **Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"- **Approved folders:** {len(approved_roots)}",
        f"- **Total files scanned:** {len(df):,}",
        f"- **Total storage reviewed:** {format_size(df['size'].sum()) if not df.empty else '0 B'}",
        "",
        "## Category Breakdown",
    ]
    if df.empty:
        lines.append("- No files scanned yet.")
    else:
        grouped = df.groupby("category", as_index=False).agg(files=("name", "count"), bytes=("size", "sum"))
        for _, row in grouped.sort_values("bytes", ascending=False).iterrows():
            lines.append(f"- **{row['category']}**: {row['files']} files ({format_size(row['bytes'])})")
    return "\n".join(lines)



def interpret_human_suggestion(
    suggestion: str, df: pd.DataFrame, approved_roots: list
) -> dict:
    """Parse a natural-language human organization suggestion into safe Organize defaults."""
    raw = (suggestion or "").strip()
    lower = raw.lower()
    result = {
        "mode": "Move by category",
        "categories": [],
        "destination": "",
        "prefix": "",
        "suffix": "",
        "find": "",
        "replace": "",
        "summary": [],
    }
    if not raw:
        return result

    # Detect operation mode
    if any(kw in lower for kw in ("rename", "prefix", "suffix", "replace")):
        result["mode"] = "Bulk rename"
        m_pre = re.search(r'prefix(?:\s+with)?\s+["\']?([\w.-]+)["\']?', raw, re.I)
        if m_pre:
            result["prefix"] = m_pre.group(1)
        m_suf = re.search(r'suffix(?:\s+with)?\s+["\']?([\w.-]+)["\']?', raw, re.I)
        if m_suf:
            result["suffix"] = m_suf.group(1)
        m_rep = re.search(r'replace\s+["\']?([^"\']+?)["\']?\s+with\s+["\']?([^"\']*?)["\']?(?:$|\s+in\b|,)', raw, re.I)
        if m_rep:
            result["find"] = m_rep.group(1).strip()
            result["replace"] = m_rep.group(2).strip()
        result["summary"].append("Mode: Bulk rename")

    # Detect target categories mentioned in the suggestion
    keyword_map = {
        "Documents": ("document", "doc", "pdf", "invoice", "receipt", "report", "notes"),
        "Images": ("image", "photo", "picture", "screenshot", "png", "jpg", "jpeg"),
        "Audio": ("audio", "music", "song", "mp3", "wav", "podcast"),
        "Video": ("video", "movie", "clip", "mp4", "mov"),
        "Archives": ("archive", "zip", "tar", "rar", "compressed"),
        "Code": ("code", "script", "python", "js", "source"),
        "Spreadsheets": ("spreadsheet", "excel", "csv", "sheet", "xlsx"),
        "Presentations": ("presentation", "slide", "ppt", "deck"),
        "Installers": ("installer", "setup", "exe", "dmg", "pkg"),
    }
    available_cats = set(df["category"].astype(str).unique()) if not df.empty else set()
    matched_cats = []
    for cat, kws in keyword_map.items():
        if cat in available_cats and any(kw in lower for kw in kws):
            matched_cats.append(cat)
    if matched_cats:
        result["categories"] = matched_cats
        result["summary"].append("Categories: " + ", ".join(matched_cats))

    # Detect destination subfolder (e.g. "to Finance" or "into Organized/2026")
    if result["mode"] == "Move by category" and approved_roots:
        m_dest = re.search(r'(?:into|to)\s+(?:folder\s+)?["\']?([A-Za-z0-9_./\\-]+)["\']?', raw, re.I)
        if m_dest:
            folder_name = m_dest.group(1).strip().strip("/\\")
            if folder_name.lower() not in {"category", "categories", "folder", "folders"}:
                result["destination"] = str(Path(approved_roots[0]) / folder_name)
                result["summary"].append(f"Destination: {result['destination']}")

    if not result["summary"]:
        result["summary"].append("Saved as human guidance note for manual review")
    return result


def go_to(page_name: str) -> None:
    st.session_state.page = page_name
    st.rerun()


# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------
NAV_PAGES = [
    "Onboarding",
    "Overview",
    "File browser",
    "Organize",
    "Duplicates",
    "Storage insights",
    "Activity",
    "Settings",
]

with st.sidebar:
    st.markdown("### :material/folder_managed: TidyLocal")
    st.caption("Local-first desktop file organizer")

    current_index = (
        NAV_PAGES.index(st.session_state.page)
        if st.session_state.page in NAV_PAGES
        else 0
    )
    selected_page = st.radio(
        "Navigate",
        NAV_PAGES,
        index=current_index,
        label_visibility="collapsed",
    )
    if selected_page != st.session_state.page:
        st.session_state.page = selected_page
        st.rerun()

    st.divider()
    theme_choice = st.segmented_control(
        "Display mode",
        ["Auto", "Light", "Dark"],
        default=st.session_state.theme_mode,
        key="sidebar_theme_mode",
    )
    if theme_choice and theme_choice != st.session_state.theme_mode:
        st.session_state.theme_mode = theme_choice
        st.rerun()

    c_a, c_b = st.columns(2)
    c_a.metric("Approved", len(service.approved))
    c_b.metric("Indexed", len(st.session_state.records))
    st.badge("Dry-run protected", icon=":material/shield:", color="green")
    st.caption("100% local. Files never leave your computer.")


# ---------------------------------------------------------------------------
# Shared scan panel
# ---------------------------------------------------------------------------
def scan_panel() -> None:
    st.subheader("Approved folders")
    with st.container(border=True):
        st.write(
            "Add a folder to the scan boundary. TidyLocal only inspects folders you explicitly approve."
        )
        folder = st.text_input(
            "Folder path",
            placeholder="C:\\Users\\you\\Documents or /Users/you/Documents",
            key="folder_path",
        )
        c1, c2 = st.columns(2)
        with c1:
            if st.button("Approve folder", type="primary", icon=":material/add:", use_container_width=True):
                try:
                    approved = service.approve_folder(folder)
                    st.success(f"Approved {approved}")
                except (ValueError, OSError) as exc:
                    st.error(str(exc))
        with c2:
            if st.button(
                "Scan approved folders",
                icon=":material/search:",
                disabled=not service.approved,
                use_container_width=True,
            ):
                with st.spinner("Scanning approved folders…"):
                    st.session_state.records = service.scan()
                st.toast(f"Scanned {len(st.session_state.records)} files")
        if service.approved:
            st.caption("Approved roots: " + "  ·  ".join(f"`{path}`" for path in service.approved))
        else:
            st.info("No approved folders yet. Start with a safe test folder.", icon=":material/info:")


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------
def onboarding() -> None:
    step = st.session_state.onboarding_step

    st.markdown(
        """
        <div class="tl-hero">
            <span class="tl-pill">LOCAL-FIRST WORKSPACE</span>
            <h1>Welcome to TidyLocal</h1>
            <p>Organize cluttered folders with full visibility, dry-run previews, and one-click undo—without uploading a single byte.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    steps_meta = [
        (1, "1. Privacy & Safety"),
        (2, "2. Approve a Folder"),
        (3, "3. Ready to Organize"),
    ]
    bar_html = ['<div class="tl-step-bar">']
    for idx, label in steps_meta:
        cls = "active" if idx == step else ("done" if idx < step else "")
        bar_html.append(f'<div class="tl-step-chip {cls}">{label}</div>')
    bar_html.append("</div>")
    st.markdown("".join(bar_html), unsafe_allow_html=True)

    if step == 1:
        c1, c2, c3 = st.columns(3)
        with c1:
            st.markdown(
                """
                <div class="tl-card">
                    <h4>🔒 Strict folder boundary</h4>
                    <p>TidyLocal only reads folders you approve. System directories and symlinks are blocked automatically.</p>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with c2:
            st.markdown(
                """
                <div class="tl-card">
                    <h4>🧪 Dry-run by default</h4>
                    <p>Every move or bulk rename generates a full before-and-after preview before touching your disk.</p>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with c3:
            st.markdown(
                """
                <div class="tl-card">
                    <h4>↩️ Reversible actions</h4>
                    <p>Completed batches are logged locally so you can undo changes from the Activity tab anytime.</p>
                </div>
                """,
                unsafe_allow_html=True,
            )

        b1, b2 = st.columns([1, 5])
        with b1:
            if st.button("Get started →", type="primary", use_container_width=True):
                st.session_state.onboarding_step = 2
                st.rerun()
        with b2:
            if st.button("Skip onboarding"):
                st.session_state.onboarding_done = True
                go_to("Overview")

    elif step == 2:
        st.subheader("Pick your first folder to inspect")
        st.write(
            "Choose a common folder below or paste a custom path (starting with a small test folder is recommended)."
        )

        home = Path.home()
        quick_candidates = [home / "Downloads", home / "Documents", home / "Desktop"]
        existing_quick = [p for p in quick_candidates if p.exists() and p.is_dir()]

        if existing_quick:
            qcols = st.columns(len(existing_quick))
            for col, candidate in zip(qcols, existing_quick):
                with col:
                    if st.button(f"📁 {candidate.name}", key=f"quick-{candidate}", use_container_width=True):
                        st.session_state.onboarding_folder = str(candidate)

        folder_input = st.text_input(
            "Folder path",
            key="onboarding_folder",
            placeholder="C:\\Users\\you\\Downloads or /Users/you/Downloads",
        )

        a1, a2 = st.columns(2)
        with a1:
            if st.button("Approve & Scan Folder", type="primary", icon=":material/search:", use_container_width=True):
                try:
                    approved = service.approve_folder(folder_input)
                    with st.spinner("Scanning folder…"):
                        st.session_state.records = service.scan()
                    st.success(f"Approved {approved} · Found {len(st.session_state.records)} files")
                except (ValueError, OSError) as exc:
                    st.error(str(exc))
        with a2:
            if service.approved:
                st.info(f"Approved: {', '.join(str(p) for p in service.approved)}")

        nav1, nav2, nav3 = st.columns([1, 1, 4])
        with nav1:
            if st.button("← Back", use_container_width=True):
                st.session_state.onboarding_step = 1
                st.rerun()
        with nav2:
            if st.button("Next →", type="primary", use_container_width=True):
                st.session_state.onboarding_step = 3
                st.rerun()
        with nav3:
            if st.button("Skip to Overview"):
                st.session_state.onboarding_done = True
                go_to("Overview")

    else:
        st.subheader("You're all set")
        df = records_df(st.session_state.records)
        m1, m2, m3 = st.columns(3)
        m1.metric("Approved folders", len(service.approved))
        m2.metric("Files ready to explore", f"{len(df):,}")
        m3.metric("Total size", format_size(df["size"].sum()) if not df.empty else "0 B")

        st.write(
            "From here, you can browse files visually in **File browser**, test safe folder sorting in **Organize**, or detect exact duplicates in **Duplicates**."
        )

        f1, f2, f3 = st.columns([1, 2, 3])
        with f1:
            if st.button("← Back", use_container_width=True):
                st.session_state.onboarding_step = 2
                st.rerun()
        with f2:
            if st.button("Open Overview Dashboard", type="primary", use_container_width=True):
                st.session_state.onboarding_done = True
                go_to("Overview")
        with f3:
            if st.button("Go straight to File browser", use_container_width=True):
                st.session_state.onboarding_done = True
                go_to("File browser")


def overview() -> None:
    st.markdown(
        """
        <div class="tl-hero">
            <span class="tl-pill">DASHBOARD</span>
            <h1>A calmer way to organize files</h1>
            <p>Understand what is taking space, preview every change in a dry run, and keep full control over approved folders.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    scan_panel()
    df = records_df(st.session_state.records)

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Files scanned", f"{len(df):,}", border=True)
    m2.metric("Storage reviewed", format_size(df["size"].sum()) if not df.empty else "0 B", border=True)
    m3.metric("Folders approved", len(service.approved), border=True)
    m4.metric("Needs attention", int((df.status != "Ready").sum()) if not df.empty else 0, border=True)

    if not df.empty:
        # Feature 3 & 10: Quick category summary + Markdown report export
        summary_md = build_markdown_summary(df, service.approved)
        st.download_button(
            "Export workspace summary (.md)",
            summary_md,
            "tidylocal-summary.md",
            "text/markdown",
            icon=":material/description:",
        )

        c1, c2 = st.columns(2)
        with c1:
            with st.container(border=True):
                st.subheader("Files by category")
                cat_counts = (
                    df.groupby("category", as_index=False)
                    .size()
                    .rename(columns={"size": "files"})
                )
                st.bar_chart(cat_counts, x="category", y="files")
        with c2:
            with st.container(border=True):
                st.subheader("Largest files")
                top = df.nlargest(8, "size")[["name", "category", "size", "path"]].copy()
                top["readable_size"] = top["size"].map(format_size)
                st.dataframe(
                    top[["name", "category", "readable_size", "path"]],
                    hide_index=True,
                    use_container_width=True,
                    column_config={"readable_size": "Size"},
                )


def browser() -> None:
    st.title("File browser")
    scan_panel()
    df = records_df(st.session_state.records)
    if df.empty:
        st.info("Scan an approved folder to see files here.")
        return

    # Feature 3: Quick Category Filter Pills
    cat_counts = df["category"].value_counts().to_dict()
    pill_options = ["All"] + [f"{c}" for c in sorted(cat_counts.keys())]
    selected_pill = st.segmented_control(
        "Quick category filter",
        pill_options,
        default="All",
        format_func=lambda c: f"All ({len(df)})" if c == "All" else f"{category_icon(c)} {c} ({cat_counts.get(c, 0)})",
    )

    c1, c2, c3, c4 = st.columns([2, 1.4, 1.2, 1.2])
    with c1:
        query = st.text_input("Search name, folder, or extension", key="query")
    with c2:
        status_filter = st.multiselect("Status", sorted(df["status"].astype(str).unique()))
    with c3:
        sort_by = st.selectbox("Sort by", ["name", "size", "modified", "category"])
    with c4:
        view_mode = st.segmented_control("View", ["Cards", "Table"], default="Cards")

    # Feature 4: Hidden files toggle
    show_hidden = st.checkbox("Show hidden files", value=True)

    filtered = (
        df[df.astype(str).apply(lambda row: row.str.contains(query, case=False, na=False).any(), axis=1)]
        if query
        else df
    )
    if selected_pill and selected_pill != "All":
        filtered = filtered[filtered["category"] == selected_pill]
    if status_filter:
        filtered = filtered[filtered["status"].astype(str).isin(status_filter)]
    if not show_hidden and "hidden" in filtered.columns:
        filtered = filtered[~filtered["hidden"].astype(bool)]

    filtered = filtered.sort_values(sort_by, ascending=(sort_by in {"name", "category"}))
    st.caption(f"Showing {len(filtered):,} of {len(df):,} files · Total {format_size(filtered['size'].sum())}")

    if view_mode == "Cards":
        display_df = filtered.head(60)
        cols = st.columns(3)
        for i, (_, row) in enumerate(display_df.iterrows()):
            icon = category_icon(str(row["category"]))
            ext = row["extension"] or "file"
            with cols[i % 3]:
                st.markdown(
                    f"""
                    <div class="tl-file-card">
                        <div class="tl-file-name">{icon} {row['name']}</div>
                        <div class="tl-file-meta">
                            <strong>{row['category']}</strong> · {ext} · {format_size(row['size'])}<br/>
                            Modified: {format_timestamp(row['modified'])}<br/>
                            Status: {row['status']}
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
        if len(filtered) > 60:
            st.caption("Showing first 60 cards. Use search/filters or switch to Table view to inspect all rows.")
    else:
        table_df = filtered.drop(columns=["hash"]).copy()
        table_df["size_label"] = table_df["size"].map(format_size)
        st.dataframe(
            table_df[["name", "category", "extension", "size_label", "status", "path"]],
            hide_index=True,
            use_container_width=True,
            column_config={"size_label": "Size"},
        )

    # Feature 2: File Quick-Preview / Inspector Drawer
    if not filtered.empty:
        with st.expander("File inspector & safe text preview", expanded=False):
            chosen_path = st.selectbox(
                "Inspect file",
                filtered["path"].tolist(),
                format_func=lambda p: f"{Path(p).name} ({p})",
            )
            chosen_row = filtered[filtered["path"] == chosen_path].iloc[0]
            ic1, ic2, ic3, ic4 = st.columns(4)
            ic1.metric("Category", str(chosen_row["category"]))
            ic2.metric("Size", format_size(chosen_row["size"]))
            ic3.metric("Modified", format_timestamp(chosen_row["modified"]))
            ic4.metric("Status", str(chosen_row["status"]))
            st.code(str(chosen_row["path"]), language=None)
            snippet = read_safe_preview(str(chosen_row["path"]))
            if snippet is not None:
                st.text_area("Read-only text preview (first 4 KB)", snippet, height=180, disabled=True)
            else:
                st.caption("Binary or unsupported extension for inline text preview.")


def organize() -> None:
    st.title("Preview & organize")
    st.warning(
        "Every operation starts as a dry run. Nothing changes until you review the preview and confirm.",
        icon=":material/warning:",
    )
    df = records_df(st.session_state.records)
    if df.empty:
        st.info("Scan an approved folder first.")
        return

    with st.container(border=True):
        st.subheader("Human organization suggestion")
        suggestion_text = st.text_area(
            "Tell TidyLocal how you'd like to organize this folder",
            key="human_suggestion_input",
            placeholder="Example: Move PDFs and invoices into Finance, or rename images with prefix 2026_",
            height=80,
        )
        sc1, sc2 = st.columns([1.5, 3.5])
        with sc1:
            if st.button("Apply suggestion to controls", icon=":material/auto_fix_high:", use_container_width=True, disabled=not suggestion_text.strip()):
                parsed = interpret_human_suggestion(suggestion_text, df, service.approved)
                st.session_state.org_mode = parsed["mode"]
                st.session_state.org_cat_filter = parsed["categories"]
                if parsed["destination"]:
                    st.session_state.org_dest = parsed["destination"]
                if parsed["prefix"]:
                    st.session_state.org_prefix = parsed["prefix"]
                if parsed["suffix"]:
                    st.session_state.org_suffix = parsed["suffix"]
                if parsed["find"]:
                    st.session_state.org_find = parsed["find"]
                    st.session_state.replace_text = parsed["replace"]
                st.session_state.human_suggestions.insert(0, {
                    "note": suggestion_text.strip(),
                    "interpreted": " · ".join(parsed["summary"]),
                })
                st.success("Applied suggestion: " + " · ".join(parsed["summary"]))
        with sc2:
            if st.session_state.human_suggestions:
                latest = st.session_state.human_suggestions[0]
                st.caption(f"Latest suggestion: {latest['note']} → {latest['interpreted']}")

    mode = st.segmented_control(
        "Operation",
        ["Move by category", "Bulk rename"],
        default=st.session_state.get("org_mode", "Move by category"),
    )

    # Feature 7: Bulk selection helpers
    sel_col1, sel_col2 = st.columns([1.5, 2.5])
    with sel_col1:
        cat_filter = st.multiselect("Filter selectable files by category", sorted(df["category"].unique()), default=st.session_state.get("org_cat_filter", []))
    pool_df = df[df["category"].isin(cat_filter)] if cat_filter else df
    with sel_col2:
        preset_mode = st.segmented_control("Quick select", ["First 20", "All matching"], default="First 20")

    default_paths = pool_df.path.tolist() if preset_mode == "All matching" else pool_df.path.tolist()[:20]
    selected = st.multiselect(
        "Files to include",
        pool_df.path.tolist(),
        default=default_paths,
        format_func=lambda p: Path(p).name,
    )
    selected_records = [r for r in st.session_state.records if r.path in selected]

    if mode == "Move by category":
        # Feature 6: Custom destination presets from approved roots
        if service.approved:
            pcols = st.columns(min(len(service.approved), 3))
            for idx, root in enumerate(service.approved[:3]):
                with pcols[idx]:
                    preset_dest = str(Path(root) / "Organized")
                    if st.button(f"Use {Path(root).name}/Organized", key=f"dest-{root}", use_container_width=True):
                        st.session_state.org_dest = preset_dest

        destination = st.text_input(
            "Approved destination folder",
            key="org_dest",
            placeholder="Choose a destination inside an approved root",
        )
        if st.button("Build dry-run preview", type="primary", disabled=not selected or not destination):
            try:
                st.session_state.preview = service.preview_move_by_category(selected_records, destination)
            except (ValueError, PermissionError, OSError) as exc:
                st.error(str(exc))
    else:
        c1, c2, c3 = st.columns(3)
        with c1:
            prefix = st.text_input("Prefix", key="org_prefix")
        with c2:
            suffix = st.text_input("Suffix", key="org_suffix")
        with c3:
            find = st.text_input("Find", key="org_find")
        replace = st.text_input("Replace", key="replace_text")
        if st.button("Build rename preview", type="primary", disabled=not selected):
            try:
                st.session_state.preview = service.preview_rename(selected_records, prefix, suffix, find, replace)
            except (ValueError, PermissionError, OSError) as exc:
                st.error(str(exc))

    preview = st.session_state.get("preview", [])
    if preview:
        pdf = pd.DataFrame([c.__dict__ for c in preview])
        st.subheader("Dry-run preview")

        # Feature 5: Dry-run preview summary metrics & conflict filter
        pm1, pm2, pm3 = st.columns(3)
        pm1.metric("Planned operations", len(pdf))
        if "status" in pdf.columns:
            safe_count = int(pdf["status"].astype(str).str.lower().isin({"ready", "safe", "planned", "ok"}).sum())
            conflict_count = len(pdf) - safe_count
        else:
            safe_count = len(pdf)
            conflict_count = 0
        pm2.metric("Ready / safe", safe_count)
        pm3.metric("Skipped / conflicts", conflict_count)

        if "status" in pdf.columns and conflict_count > 0:
            if st.checkbox("Show only skipped or conflicted items"):
                pdf = pdf[~pdf["status"].astype(str).str.lower().isin({"ready", "safe", "planned", "ok"})]

        st.dataframe(pdf, hide_index=True, use_container_width=True)
        confirm = st.checkbox(
            "I reviewed these destinations and want to apply only safe, non-overwriting changes."
        )
        if st.button("Apply selected preview", type="primary", disabled=not confirm):
            result = service.apply(preview, confirmed=True)
            if result.get("failed", 0) > 0:
                st.warning(
                    f"Completed {result['completed']} changes; skipped {result['skipped']}; failed {result['failed']}. Check if any file is open or locked by another app."
                )
            else:
                st.success(
                    f"Completed {result['completed']} changes; skipped {result['skipped']}; failed {result['failed']}."
                )
            st.session_state.records = service.scan()
            st.session_state.preview = []


def duplicates() -> None:
    st.title("Duplicate finder")
    df = records_df(st.session_state.records)
    if df.empty:
        st.info("Scan an approved folder first.")
        return

    suspects = df[df.duplicated(["size", "extension"], keep=False)].copy()
    if suspects.empty:
        st.success("No likely duplicates found by size and extension.")
        return

    if st.button("Compare suspected duplicates", type="primary"):
        with st.spinner("Hashing only suspected files…"):
            suspects["hash"] = suspects.path.map(lambda p: service.hash_file(p, partial=False))
        st.session_state.duplicates = suspects

    dup = st.session_state.get("duplicates", suspects)
    if "hash" in dup:
        groups = dup[dup.duplicated("hash", keep=False)].copy()
        # Feature 8: Duplicate space-savings estimator
        if not groups.empty:
            group_sizes = groups.groupby("hash")["size"].agg(["count", "first"])
            reclaimable = int(((group_sizes["count"] - 1) * group_sizes["first"]).sum())
            dm1, dm2, dm3 = st.columns(3)
            dm1.metric("Exact duplicate groups", len(group_sizes))
            dm2.metric("Duplicate files", len(groups))
            dm3.metric("Potential space savings", format_size(reclaimable))
        cols = ["name", "path", "size", "modified", "hash"]
    else:
        groups = dup
        cols = ["name", "path", "size", "modified"]

    st.dataframe(groups[cols], hide_index=True, use_container_width=True)
    st.caption(
        "TidyLocal never deletes duplicates automatically. Choose a file to keep, or move others to a review folder through Organize."
    )


def storage() -> None:
    st.title("Storage insights")
    df = records_df(st.session_state.records)
    if df.empty:
        st.info("Scan an approved folder first.")
        return

    total_bytes = max(int(df["size"].sum()), 1)
    cat_df = df.groupby("category", as_index=False)["size"].sum().sort_values("size", ascending=False)

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Usage by category")
        st.bar_chart(cat_df, x="category", y="size")
        for _, row in cat_df.iterrows():
            pct = row["size"] / total_bytes
            st.progress(
                min(max(pct, 0.0), 1.0),
                text=f"{category_icon(row['category'])} {row['category']} — {format_size(row['size'])} ({pct * 100:.1f}%)",
            )
    with c2:
        # Feature 9: Minimum size filter & large/stale file finder
        st.subheader("Largest files")
        min_mb = st.select_slider(
            "Minimum file size",
            options=[0, 1, 10, 50, 100],
            value=0,
            format_func=lambda v: "All sizes" if v == 0 else f"≥ {v} MB",
        )
        large_df = df[df["size"] >= min_mb * 1024 * 1024]
        top = large_df.nlargest(15, "size")[["name", "path", "size", "modified"]].copy()
        top["readable_size"] = top["size"].map(format_size)
        st.dataframe(
            top[["name", "readable_size", "path", "modified"]],
            hide_index=True,
            use_container_width=True,
            column_config={"readable_size": "Size"},
        )

    d1, d2 = st.columns(2)
    with d1:
        st.download_button(
            "Export CSV report",
            df.to_csv(index=False),
            "tidylocal-storage.csv",
            "text/csv",
            use_container_width=True,
        )
    with d2:
        st.download_button(
            "Export JSON report",
            df.to_json(orient="records", indent=2),
            "tidylocal-storage.json",
            "application/json",
            use_container_width=True,
        )


def activity() -> None:
    st.title("Activity history")
    history = service.history()
    if not history:
        st.info("Completed operations will appear here.")
        return
    for event in history:
        with st.expander(f"{event['operation'].title()} · {event['time']}"):
            st.dataframe(pd.DataFrame(event["changes"]), hide_index=True, use_container_width=True)
            if st.button("Undo completed changes", key=f"undo-{event['id']}"):
                result = service.undo(event["id"])
                st.success(f"Undid {result['completed']} changes.")


def settings() -> None:
    st.title("Settings and privacy")
    st.subheader("Appearance")
    new_theme = st.segmented_control(
        "Display mode",
        ["Auto", "Light", "Dark"],
        default=st.session_state.theme_mode,
        key="settings_theme_mode",
    )
    if new_theme and new_theme != st.session_state.theme_mode:
        st.session_state.theme_mode = new_theme
        st.rerun()

    st.subheader("Permission model")
    st.write(
        "TidyLocal only accesses folders listed below. It skips symbolic links, refuses system roots, prevents path traversal, and never executes discovered files."
    )
    for root in service.approved:
        st.code(str(root))
        if st.button("Remove approval", key=f"remove-{root}"):
            service.remove_approval(root)
            st.rerun()

    st.subheader("Onboarding")
    if st.button("Restart onboarding walkthrough", icon=":material/replay:"):
        st.session_state.onboarding_step = 1
        st.session_state.onboarding_done = False
        go_to("Onboarding")

    st.subheader("Privacy")
    st.checkbox("Keep local activity history", value=True, disabled=True)
    st.caption(
        "Settings and activity are stored locally in ~/.secure-organizer. File contents are never uploaded or sent to an AI service."
    )
    st.subheader("Architecture")
    st.write(
        "The Streamlit dashboard is the web UI. file_service.py is the local companion service, with an explicit approval boundary around every scan and change. JSON activity logs keep the prototype portable; a production build can replace this with SQLite without changing the service interface."
    )


PAGES = {
    "Onboarding": onboarding,
    "Overview": overview,
    "File browser": browser,
    "Organize": organize,
    "Duplicates": duplicates,
    "Storage insights": storage,
    "Activity": activity,
    "Settings": settings,
}

PAGES[st.session_state.page]()