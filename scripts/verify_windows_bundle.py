from __future__ import annotations

import argparse
import json
import runpy
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_EXE = ROOT / "dist" / "ASCII-Next.exe"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("executable", type=Path, nargs="?", default=DEFAULT_EXE)
    executable = parser.parse_args().executable.resolve()
    if not executable.is_file():
        raise FileNotFoundError(executable)
    expected_version = runpy.run_path(str(ROOT / "src/ascii_next/__init__.py"))["__version__"]
    artifacts = ROOT / "artifacts"
    artifacts.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="bundle-smoke-", dir=artifacts) as directory:
        report = Path(directory) / "report.json"
        process = subprocess.Popen([str(executable), "--bundle-smoke", str(report)], cwd=directory)
        try:
            exit_code = process.wait(timeout=90)
        except subprocess.TimeoutExpired:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(process.pid)],
                check=False,
                capture_output=True,
            )
            process.wait(timeout=15)
            raise
        if not report.is_file():
            raise RuntimeError(f"The bundled app exited with code {exit_code} and no smoke report")
        result = json.loads(report.read_text(encoding="utf-8"))
        if (
            exit_code
            or result.get("status") != "passed"
            or result.get("version") != expected_version
        ):
            raise RuntimeError(f"Bundle smoke failed (exit {exit_code}): {result}")
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
