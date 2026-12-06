from __future__ import annotations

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
st.session_state.setdefault(
    "page",
    "Onboarding" if not st.session_state["onboarding_done"] else "Overview",
)
service: FileService = st.session_state.service


# ---------------------------------------------------------------------------
# Visual styling (adaptive for dark & light themes)
# ---------------------------------------------------------------------------
st.markdown(
    """
    <style>
    .block-container {
        padding-top: 1.6rem;
        padding-bottom: 2.5rem;
        max-width: 1280px;
    }
    .tl-hero {
        padding: 1.5rem 1.75rem;
        border-radius: 16px;
        border: 1px solid rgba(128, 128, 128, 0.22);
        background: linear-gradient(135deg, rgba(16, 185, 129, 0.10), rgba(59, 130, 246, 0.08));
        margin-bottom: 1.25rem;
    }
    .tl-hero h1 {
        margin: 0 0 0.35rem 0;
        font-size: 1.85rem;
        font-weight: 700;
        letter-spacing: -0.02em;
    }
    .tl-hero p {
        margin: 0;
        opacity: 0.85;
        font-size: 0.98rem;
        line-height: 1.5;
    }
    .tl-pill {
        display: inline-block;
        padding: 0.2rem 0.65rem;
        border-radius: 999px;
        font-size: 0.76rem;
        font-weight: 600;
        border: 1px solid rgba(16, 185, 129, 0.35);
        background: rgba(16, 185, 129, 0.12);
        color: #10b981;
        margin-bottom: 0.6rem;
    }
    .tl-card {
        padding: 1rem 1.1rem;
        border-radius: 12px;
        border: 1px solid rgba(128, 128, 128, 0.20);
        background: rgba(128, 128, 128, 0.05);
        margin-bottom: 0.75rem;
    }
    .tl-file-card {
        padding: 0.9rem 1rem;
        border-radius: 12px;
        border: 1px solid rgba(128, 128, 128, 0.20);
        background: rgba(128, 128, 128, 0.04);
        margin-bottom: 0.75rem;
        min-height: 118px;
    }
    .tl-file-name {
        font-weight: 600;
        font-size: 0.95rem;
        word-break: break-word;
        margin-bottom: 0.25rem;
    }
    .tl-file-meta {
        font-size: 0.8rem;
        opacity: 0.75;
        line-height: 1.4;
    }
    .tl-step-bar {
        display: flex;
        gap: 0.5rem;
        margin-bottom: 1.25rem;
    }
    .tl-step-chip {
        flex: 1;
        text-align: center;
        padding: 0.5rem 0.75rem;
        border-radius: 10px;
        font-size: 0.84rem;
        font-weight: 600;
        border: 1px solid rgba(128, 128, 128, 0.22);
        background: rgba(128, 128, 128, 0.05);
        opacity: 0.65;
    }
    .tl-step-chip.active {
        border-color: rgba(16, 185, 129, 0.55);
        background: rgba(16, 185, 129, 0.14);
        opacity: 1;
    }
    .tl-step-chip.done {
        border-color: rgba(59, 130, 246, 0.45);
        background: rgba(59, 130, 246, 0.10);
        opacity: 0.9;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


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
        st.write("Choose a common folder below or paste a custom path (starting with a small test folder is recommended).")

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

    c1, c2, c3, c4 = st.columns([2, 2, 1.2, 1.2])
    with c1:
        query = st.text_input("Search name, folder, or extension", key="query")
    with c2:
        category = st.multiselect("Categories", sorted(df.category.unique()))
    with c3:
        sort_by = st.selectbox("Sort by", ["name", "size", "modified", "category"])
    with c4:
        view_mode = st.segmented_control("View", ["Cards", "Table"], default="Cards")

    filtered = (
        df[df.astype(str).apply(lambda row: row.str.contains(query, case=False, na=False).any(), axis=1)]
        if query
        else df
    )
    if category:
        filtered = filtered[filtered.category.isin(category)]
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

    mode = st.segmented_control("Operation", ["Move by category", "Bulk rename"], default="Move by category")
    selected = st.multiselect(
        "Files to include",
        df.path.tolist(),
        default=df.path.tolist()[:20],
        format_func=lambda p: Path(p).name,
    )
    selected_records = [r for r in st.session_state.records if r.path in selected]

    if mode == "Move by category":
        destination = st.text_input(
            "Approved destination folder",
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
            prefix = st.text_input("Prefix")
        with c2:
            suffix = st.text_input("Suffix")
        with c3:
            find = st.text_input("Find")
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
            def hash_path(path: object) -> str:
                if not isinstance(path, (str, Path)):
                    raise TypeError(f"Expected a file path, got {type(path).__name__}")
                return service.hash_file(path, partial=False)

            suspects["hash"] = suspects.path.map(hash_path)
        st.session_state.duplicates = suspects

    dup = st.session_state.get("duplicates", suspects)
    groups = dup[dup.duplicated("hash", keep=False)] if "hash" in dup else dup
    cols = ["name", "path", "size", "modified", "hash"] if "hash" in groups else ["name", "path", "size", "modified"]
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
    cat_df = df.groupby("category", as_index=False).agg(
        size=("size", "sum")
    ).sort_values(by="size", ascending=False)

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Usage by category")
        st.bar_chart(cat_df, x="category", y="size")
        for _, row in cat_df.iterrows():
            pct = row["size"] / total_bytes
            st.progress(min(max(pct, 0.0), 1.0), text=f"{category_icon(row['category'])} {row['category']} — {format_size(row['size'])} ({pct * 100:.1f}%)")
    with c2:
        st.subheader("Largest files")
        top = df.nlargest(15, "size")[["name", "path", "size", "modified"]].copy()
        top["readable_size"] = top["size"].map(format_size)
        st.dataframe(top[["name", "readable_size", "path", "modified"]], hide_index=True, use_container_width=True, column_config={"readable_size": "Size"})

    d1, d2 = st.columns(2)
    with d1:
        st.download_button("Export CSV report", df.to_csv(index=False), "tidylocal-storage.csv", "text/csv", use_container_width=True)
    with d2:
        st.download_button("Export JSON report", df.to_json(orient="records", indent=2), "tidylocal-storage.json", "application/json", use_container_width=True)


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