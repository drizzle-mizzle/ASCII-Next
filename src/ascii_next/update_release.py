"""Trusted repository, stable release policy and Windows installer handoff."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

REPOSITORY = "drizzle-mizzle/ASCII-Next"
LATEST = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
INSTALLER = "ASCII-Next-Setup-x64.exe"
MAX_INSTALLER_BYTES = 256 * 1024 * 1024
UNINSTALL_KEY = (
    r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
    r"\{FB4B444A-F747-47A6-B35F-2A845A9B78F7}_is1"
)


@dataclass(frozen=True)
class Release:
    version: str
    size: int
    sha256: str

    @property
    def url(self) -> str:
        return f"https://github.com/{REPOSITORY}/releases/download/v{self.version}/{INSTALLER}"

    def verify(self, path: Path) -> bool:
        with path.open("rb") as file:
            return (
                os.fstat(file.fileno()).st_size == self.size
                and hashlib.file_digest(file, "sha256").hexdigest() == self.sha256
            )


def newer_release(data: bytes, current: str) -> Release | None:
    release = json.loads(data)
    if not isinstance(release, dict):
        raise ValueError("Invalid response")
    if release.get("draft") is not False or release.get("prerelease") is not False:
        raise ValueError("Expected a published stable release")
    tag = release.get("tag_name")
    if not isinstance(tag, str) or not re.fullmatch(r"v[0-9]{1,6}(?:\.[0-9]{1,6}){2}", tag):
        raise ValueError("Invalid release tag")
    version = tag[1:]
    if tuple(map(int, version.split("."))) <= tuple(map(int, current.split("."))):
        return None

    assets = release.get("assets")
    if not isinstance(assets, list):
        raise ValueError("Invalid asset list")
    matches = [a for a in assets if isinstance(a, dict) and a.get("name") == INSTALLER]
    if len(matches) != 1:
        raise ValueError("Expected one installer")
    asset = matches[0]
    size, digest = asset.get("size"), asset.get("digest")
    if (
        asset.get("state") != "uploaded"
        or type(size) is not int
        or not 0 < size <= MAX_INSTALLER_BYTES
        or not isinstance(digest, str)
        or not re.fullmatch("sha256:[0-9a-f]{64}", digest)
    ):
        raise ValueError("Missing or invalid installer metadata")
    result = Release(version, size, digest.removeprefix("sha256:"))
    if asset.get("browser_download_url") != result.url:
        raise ValueError("Unexpected installer URL")
    return result


def registered_install() -> bool:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as key:
            location, _ = winreg.QueryValueEx(key, "InstallLocation")
            return bool(location) and (Path(location) / "ASCII-Next.exe").samefile(sys.executable)
    except (OSError, TypeError, ValueError):
        return False


def launch_installer(path: Path, installed: bool) -> None:
    import ctypes

    args = [str(path), "/NORESTART", "/NOCLOSEAPPLICATIONS", "/NORESTARTAPPLICATIONS"]
    if installed:
        if not registered_install():
            raise OSError("Installation has moved")
        args.extend(["/SILENT", "/SP-", f"/DIR={Path(sys.executable).parent}"])

    # Do not let the external installer inherit PyInstaller's private DLL directory.
    kernel = ctypes.windll.kernel32
    if not kernel.SetDllDirectoryW(None):
        raise ctypes.WinError()
    try:
        subprocess.Popen(
            args, cwd=path.parent, env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}
        )
    finally:
        kernel.SetDllDirectoryW(sys._MEIPASS)
