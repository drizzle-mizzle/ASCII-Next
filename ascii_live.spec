import runpy
import sys
from pathlib import Path

ROOT = Path(SPECPATH).resolve()
VERSION = runpy.run_path(str(ROOT / "src" / "ascii_live" / "__init__.py"))["__version__"]

a = Analysis(
    [str(ROOT / "packaging" / "launcher.py")],
    pathex=[str(ROOT / "src")],
    binaries=[],
    datas=[
        (
            str(ROOT / "src" / "ascii_live" / "assets"),
            "ascii_live/assets",
        )
    ],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

if sys.platform == "darwin":
    exe = EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        name="ASCII-Live",
        debug=False,
        strip=False,
        upx=False,
        console=False,
        icon=str(ROOT / "packaging" / "ascii-live.icns"),
    )
    coll = COLLECT(
        exe,
        a.binaries,
        a.datas,
        strip=False,
        upx=False,
        name="ASCII-Live",
    )
    app = BUNDLE(
        coll,
        name="ASCII-Live.app",
        bundle_identifier="com.asciilive.app",
        icon=str(ROOT / "packaging" / "ascii-live.icns"),
        version=VERSION,
        info_plist={"NSHighResolutionCapable": True},
    )
else:
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.datas,
        [],
        name="ASCII-Live",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=False,
        disable_windowed_traceback=False,
        icon=str(ROOT / "packaging" / "ascii-live.ico"),
    )
