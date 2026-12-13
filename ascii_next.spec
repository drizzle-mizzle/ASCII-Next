import runpy
import sys
from pathlib import Path

ROOT = Path(SPECPATH).resolve()
VERSION = runpy.run_path(str(ROOT / "src" / "ascii_next" / "__init__.py"))["__version__"]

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

if sys.platform == "darwin":
    exe = EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        name="ASCII-Next",
        debug=False,
        strip=False,
        upx=False,
        console=False,
        icon=str(ROOT / "packaging" / "ascii-next.icns"),
    )
    coll = COLLECT(
        exe,
        a.binaries,
        a.datas,
        strip=False,
        upx=False,
        name="ASCII-Next",
    )
    app = BUNDLE(
        coll,
        name="ASCII-Next.app",
        bundle_identifier="com.asciinext.app",
        icon=str(ROOT / "packaging" / "ascii-next.icns"),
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
        name="ASCII-Next",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=False,
        disable_windowed_traceback=False,
        icon=str(ROOT / "packaging" / "ascii-next.ico"),
        version=windows_version,
    )
