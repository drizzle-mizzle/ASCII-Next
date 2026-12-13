import argparse
import runpy
import sys
from pathlib import Path

ROOT = Path(SPECPATH).resolve()
VERSION = runpy.run_path(str(ROOT / "src" / "ascii_next" / "__init__.py"))["__version__"]
parser = argparse.ArgumentParser()
parser.add_argument("--onedir", action="store_true", help="Keep libraries next to the executable")
options = parser.parse_args()

windows_version = None
if sys.platform == "win32":
    from PyInstaller.utils.win32 import versioninfo

    version_parts = (*map(int, VERSION.split(".")), 0)
    windows_version = versioninfo.VSVersionInfo(
        ffi=versioninfo.FixedFileInfo(filevers=version_parts, prodvers=version_parts),
        kids=[
            versioninfo.StringFileInfo(
                [
                    versioninfo.StringTable(
                        "040904B0",
                        [
                            versioninfo.StringStruct("FileDescription", "ASCII Next"),
                            versioninfo.StringStruct("FileVersion", VERSION),
                            versioninfo.StringStruct("ProductName", "ASCII Next"),
                            versioninfo.StringStruct("ProductVersion", VERSION),
                        ],
                    )
                ]
            ),
            versioninfo.VarFileInfo([versioninfo.VarStruct("Translation", [1033, 1200])]),
        ],
    )

a = Analysis(
    [str(ROOT / "packaging" / "launcher.py")],
    pathex=[str(ROOT / "src")],
    binaries=[],
    datas=[
        (
            str(ROOT / "src" / "ascii_next" / "assets"),
            "ascii_next/assets",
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

onedir = sys.platform == "darwin" or options.onedir
icon = ROOT / "packaging" / ("ascii-next.icns" if sys.platform == "darwin" else "ascii-next.ico")
exe = EXE(
    pyz,
    a.scripts,
    *([] if onedir else [a.binaries, a.datas]),
    [],
    exclude_binaries=onedir,
    name="ASCII-Next",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=str(icon),
    version=windows_version,
)
if onedir:
    coll = COLLECT(
        exe,
        a.binaries,
        a.datas,
        strip=False,
        upx=False,
        name="ASCII-Next",
    )
    if sys.platform == "darwin":
        app = BUNDLE(
            coll,
            name="ASCII-Next.app",
            bundle_identifier="com.asciinext.app",
            icon=str(icon),
            version=VERSION,
            info_plist={"NSHighResolutionCapable": True},
        )
