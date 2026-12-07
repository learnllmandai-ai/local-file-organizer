# PyInstaller one-folder build for the local desktop app.
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

project = Path.cwd().resolve()

a = Analysis(
    [str(project / "desktop_launcher.py")],
    pathex=[str(project)],
    binaries=[],
    datas=[
        (str(project / "streamlit_app.py"), "."),
        (str(project / "file_service.py"), "."),
        (str(project / ".env.example"), "."),
        (str(project / ".streamlit"), ".streamlit"),
    ]
    + collect_data_files("streamlit")
    + copy_metadata("streamlit")
    + copy_metadata("Authlib"),
    hiddenimports=(
        collect_submodules("streamlit")
        + collect_submodules("authlib")
        + ["streamlit.web.bootstrap"]
    ),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="TidyLocal", console=False)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="TidyLocal")
