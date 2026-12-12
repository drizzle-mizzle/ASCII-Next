from __future__ import annotations

import ctypes
import subprocess
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EXECUTABLE = ROOT / "dist" / "ASCII-Live.exe"
EXPECTED_TITLE = "Пейзаж с луной — ASCII Live"
WM_CLOSE = 0x0010


def ascii_live_window() -> int | None:
    user32 = ctypes.windll.user32
    callback_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    found: list[int] = []

    def visit(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length:
            buffer = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buffer, length + 1)
            if buffer.value == EXPECTED_TITLE:
                found.append(int(hwnd))
                return False
        return True

    callback = callback_type(visit)
    user32.EnumWindows(callback, 0)
    return found[0] if found else None


def main() -> None:
    if not EXECUTABLE.is_file():
        raise FileNotFoundError(EXECUTABLE)

    working_directory = ROOT / "artifacts" / "bundle-smoke"
    working_directory.mkdir(parents=True, exist_ok=True)
    process = subprocess.Popen([str(EXECUTABLE)], cwd=working_directory)
    hwnd: int | None = None
    try:
        deadline = time.monotonic() + 60.0
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError(f"Bundle exited early with code {process.returncode}")
            hwnd = ascii_live_window()
            if hwnd is not None:
                break
            time.sleep(0.25)
        if hwnd is None:
            raise RuntimeError(f"Did not find window titled {EXPECTED_TITLE!r}")
        print(f"Bundle smoke test OK: {EXPECTED_TITLE}")
    finally:
        if hwnd is not None:
            ctypes.windll.user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(process.pid)],
                check=False,
                capture_output=True,
            )


if __name__ == "__main__":
    main()
