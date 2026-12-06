from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pandas as pd
import streamlit as st

from file_service import CATEGORIES, FileRecord, FileService


st.set_page_config(page_title="TidyLocal", page_icon=":material/folder_managed:", layout="wide")
st.session_state.setdefault("service", FileService())
st.session_state.setdefault("records", [])
st.session_state.setdefault("page", "Overview")
service: FileService = st.session_state.service

with st.sidebar:
    st.title("TidyLocal")
    st.caption("Local-first file organization")
    st.session_state.page = st.radio("Navigate", ["Overview", "File browser", "Organize", "Duplicates", "Storage insights", "Activity", "Settings"], label_visibility="collapsed")
    st.divider()
    st.badge("Dry-run ready", icon=":material/shield:", color="green")
    st.caption("Your files stay on this computer. Nothing is uploaded.")


def records_df(records: list[FileRecord]) -> pd.DataFrame:
    return pd.DataFrame([r.__dict__ for r in records]) if records else pd.DataFrame(columns=["name", "path", "extension", "category", "size", "created", "modified", "accessed", "hidden", "status", "hash"])


def scan_panel() -> None:
    st.subheader("Approved folders")
    with st.container(border=True):
        st.write("Add a folder to the scan boundary. TidyLocal will not inspect anything until you approve it.")
        folder = st.text_input("Folder path", placeholder="C:\\Users\\you\\Documents or /Users/you/Documents", key="folder_path")
        c1, c2 = st.columns(2)
        with c1:
            if st.button("Approve folder", type="primary", icon=":material/add:"):
                try:
                    approved = service.approve_folder(folder)
                    st.success(f"Approved {approved}")
                except (ValueError, OSError) as exc:
                    st.error(str(exc))
        with c2:
            if st.button("Scan approved folders", icon=":material/search:", disabled=not service.approved):
                with st.spinner("Scanning approved folders…"):
                    st.session_state.records = service.scan()
                st.toast(f"Scanned {len(st.session_state.records)} files")
        if service.approved:
            st.caption("Approved roots: " + ", ".join(str(path) for path in service.approved))
        else:
            st.info("No approved folders yet. Start with a safe test folder.", icon=":material/info:")


def overview() -> None:
    st.title("A calmer way to organize files")
    st.write("Understand what is taking space, preview every change, then decide what happens. TidyLocal uses a local companion service so the browser can work safely with approved folders.")
    scan_panel()
    df = records_df(st.session_state.records)
    with st.container(horizontal=True):
        st.metric("Files scanned", f"{len(df):,}", border=True)
        st.metric("Storage reviewed", f"{df['size'].sum() / (1024**3):.2f} GB" if not df.empty else "0 GB", border=True)
        st.metric("Folders approved", len(service.approved), border=True)
        st.metric("Needs attention", int((df.status != "Ready").sum()) if not df.empty else 0, border=True)
    if not df.empty:
        c1, c2 = st.columns(2)
        with c1:
            with st.container(border=True):
                st.subheader("Files by category")
                st.bar_chart(df.groupby("category", as_index=False).size().rename(columns={"size": "files"}), x="category", y="files")
        with c2:
            with st.container(border=True):
                st.subheader("Largest files")
                st.dataframe(df.nlargest(8, "size")[['name', 'category', 'size', 'path']], hide_index=True, column_config={"size": st.column_config.NumberColumn("Size (bytes)", format="%d")})


def browser() -> None:
    st.title("File browser")
    scan_panel()
    df = records_df(st.session_state.records)
    if df.empty:
        st.info("Scan an approved folder to see files here.")
        return
    c1, c2, c3 = st.columns(3)
    with c1: query = st.text_input("Search name, folder, or extension", key="query")
    with c2: category = st.multiselect("Categories", sorted(df.category.unique()))
    with c3: sort_by = st.selectbox("Sort by", ["name", "size", "modified", "category"])
    filtered = df[df.astype(str).apply(lambda row: row.str.contains(query, case=False, na=False).any(), axis=1)] if query else df
    if category: filtered = filtered[filtered.category.isin(category)]
    filtered = filtered.sort_values(sort_by, ascending=(sort_by in {"name", "category"}))
    st.caption(f"Showing {len(filtered):,} of {len(df):,} files")
    st.dataframe(filtered.drop(columns=["hash"]), hide_index=True, width="stretch", column_config={"size": st.column_config.NumberColumn("Size (bytes)", format="%d")})


def organize() -> None:
    st.title("Preview changes")
    st.warning("Every operation starts as a dry run. Nothing changes until you review the preview and confirm.", icon=":material/warning:")
    df = records_df(st.session_state.records)
    if df.empty:
        st.info("Scan an approved folder first.")
        return
    mode = st.segmented_control("Operation", ["Move by category", "Bulk rename"], default="Move by category")
    selected = st.multiselect("Files to include", df.path.tolist(), default=df.path.tolist()[:20], format_func=lambda p: Path(p).name)
    selected_records = [r for r in st.session_state.records if r.path in selected]
    if mode == "Move by category":
        destination = st.text_input("Approved destination folder", placeholder="Choose a destination inside an approved root")
        if st.button("Build dry-run preview", type="primary", disabled=not selected or not destination):
            try: st.session_state.preview = service.preview_move_by_category(selected_records, destination)
            except (ValueError, PermissionError, OSError) as exc: st.error(str(exc))
    else:
        c1, c2, c3 = st.columns(3)
        with c1: prefix = st.text_input("Prefix")
        with c2: suffix = st.text_input("Suffix")
        with c3: find = st.text_input("Find")
        replace = st.text_input("Replace", key="replace_text")
        if st.button("Build rename preview", type="primary", disabled=not selected):
            try: st.session_state.preview = service.preview_rename(selected_records, prefix, suffix, find, replace)
            except (ValueError, PermissionError, OSError) as exc: st.error(str(exc))
    preview = st.session_state.get("preview", [])
    if preview:
        pdf = pd.DataFrame([c.__dict__ for c in preview])
        st.subheader("Dry-run preview")
        st.dataframe(pdf, hide_index=True, width="stretch")
        confirm = st.checkbox("I reviewed these destinations and want to apply only safe, non-overwriting changes.")
        if st.button("Apply selected preview", type="primary", disabled=not confirm):
            result = service.apply(preview, confirmed=True)
            st.success(f"Completed {result['completed']} changes; skipped {result['skipped']}; failed {result['failed']}.")
            st.session_state.records = service.scan()
            st.session_state.preview = []


def duplicates() -> None:
    st.title("Duplicate finder")
    df = records_df(st.session_state.records)
    if df.empty: st.info("Scan an approved folder first."); return
    suspects = df[df.duplicated(["size", "extension"], keep=False)].copy()
    if suspects.empty: st.success("No likely duplicates found by size and extension."); return
    if st.button("Compare suspected duplicates", type="primary"):
        with st.spinner("Hashing only suspected files…"):
            suspects["hash"] = suspects.path.map(lambda p: service.hash_file(p, partial=False))
        st.session_state.duplicates = suspects
    dup = st.session_state.get("duplicates", suspects)
    groups = dup[dup.duplicated("hash", keep=False)] if "hash" in dup else dup
    st.dataframe(groups[["name", "path", "size", "modified", "hash"]] if "hash" in groups else groups[["name", "path", "size", "modified"]], hide_index=True, width="stretch")
    st.caption("TidyLocal never deletes duplicates automatically. Choose a file to keep, or move others to a review folder through Organize.")


def storage() -> None:
    st.title("Storage insights")
    df = records_df(st.session_state.records)
    if df.empty: st.info("Scan an approved folder first."); return
    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Usage by category")
        st.bar_chart(df.groupby("category", as_index=False)["size"].sum(), x="category", y="size")
    with c2:
        st.subheader("Largest files")
        st.dataframe(df.nlargest(15, "size")[["name", "path", "size", "modified"]], hide_index=True)
    st.download_button("Export CSV report", df.to_csv(index=False), "tidylocal-storage.csv", "text/csv")
    st.download_button("Export JSON report", df.to_json(orient="records", indent=2), "tidylocal-storage.json", "application/json")


def activity() -> None:
    st.title("Activity history")
    history = service.history()
    if not history: st.info("Completed operations will appear here."); return
    for event in history:
        with st.expander(f"{event['operation'].title()} · {event['time']}"):
            st.dataframe(pd.DataFrame(event["changes"]), hide_index=True, width="stretch")
            if st.button("Undo completed changes", key=f"undo-{event['id']}"):
                result = service.undo(event["id"])
                st.success(f"Undid {result['completed']} changes.")


def settings() -> None:
    st.title("Settings and privacy")
    st.subheader("Permission model")
    st.write("TidyLocal only accesses folders listed below. It skips symbolic links, refuses system roots, prevents path traversal, and never executes discovered files.")
    for root in service.approved:
        st.code(str(root))
        if st.button("Remove approval", key=f"remove-{root}"):
            service.remove_approval(root); st.rerun()
    st.subheader("Privacy")
    st.checkbox("Keep local activity history", value=True, disabled=True)
    st.caption("Settings and activity are stored locally in ~/.secure-organizer. File contents are never uploaded or sent to an AI service.")
    st.subheader("Architecture")
    st.write("The Streamlit dashboard is the web UI. file_service.py is the local companion service, with an explicit approval boundary around every scan and change. JSON activity logs keep the prototype portable; a production build can replace this with SQLite without changing the service interface.")


page = st.session_state.page
{"Overview": overview, "File browser": browser, "Organize": organize, "Duplicates": duplicates, "Storage insights": storage, "Activity": activity, "Settings": settings}[page]()
