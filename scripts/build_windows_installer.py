"""Build and smoke-test a fresh x64 bundle, then wrap it in a per-user installer."""

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import sysconfig
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def find_compiler() -> Path | None:
    if path := shutil.which("ISCC.exe"):
        return Path(path)
    for folder in ("LOCALAPPDATA", "ProgramFiles(x86)", "ProgramFiles"):
        if location := os.environ.get(folder):
            root = Path(location)
            if folder == "LOCALAPPDATA":
                root /= "Programs"
            compiler = root / "Inno Setup 6" / "ISCC.exe"
            if compiler.is_file():
                return compiler
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iscc", type=Path, default=find_compiler(), help="Path to ISCC.exe")
    args = parser.parse_args()
    if sysconfig.get_platform() != "win-amd64":
        parser.error("Use Windows x64 Python to build this installer")
    if not args.iscc or not args.iscc.is_file():
        parser.error("Install Inno Setup 6 or pass --iscc PATH_TO_ISCC.EXE")

    artifacts = ROOT / "artifacts"
    artifacts.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="setup-", dir=artifacts) as directory:
        stage = Path(directory)
        bundle = stage / "ASCII-Next"
        subprocess.run(
            [
                sys.executable,
                "-m",
                "PyInstaller",
                "--distpath",
                stage,
                "--workpath",
                stage / "build",
                "ascii_next.spec",
                "--",
                "--onedir",
            ],
            cwd=ROOT,
            check=True,
        )
        subprocess.run(
            [sys.executable, ROOT / "scripts/verify_windows_bundle.py", bundle / "ASCII-Next.exe"],
            check=True,
        )
        subprocess.run(
            [
                args.iscc.resolve(),
                "/Q",
                f"/DBundleDir={bundle}",
                f"/O{stage}",
                ROOT / "packaging/windows.iss",
            ],
            check=True,
        )
        installer = stage / "ASCII-Next-Setup-x64.exe"
        with installer.open("rb") as file:
            digest = hashlib.file_digest(file, "sha256").hexdigest()
        dist = ROOT / "dist"
        dist.mkdir(exist_ok=True)
        output = installer.replace(dist / installer.name)
        output.with_suffix(".exe.sha256").write_text(
            f"{digest}  {output.name}\n", encoding="ascii", newline="\n"
        )
        print(f"{output}  SHA-256 {digest}")


if __name__ == "__main__":
    main()
