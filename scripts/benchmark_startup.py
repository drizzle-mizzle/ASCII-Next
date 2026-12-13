"""Compare fresh processes from creation to the first paint and the default preview."""

import argparse
import json
import os
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]


def launch(executable: Path | None, disable_native: bool) -> tuple[dict[str, float], str, str]:
    command = (
        [executable.resolve()]
        if executable
        else [sys.executable, ROOT / "packaging" / "launcher.py"]
    )
    env = os.environ.copy()
    env["ASCII_NEXT_DISABLE_NATIVE"] = "1" if disable_native else "0"
    with tempfile.TemporaryDirectory() as directory:
        report = Path(directory) / "startup.json"
        command.extend(["--benchmark-startup", report])
        started = perf_counter_ns()
        subprocess.run(command, cwd=directory, env=env, check=True, timeout=60)
        data = json.loads(report.read_text(encoding="utf-8"))
    times = {key: (value - started) / 1e6 for key, value in data["times"].items()}
    times["render"] = data["render_ms"]
    backend = "Rust" if data["native"] else "Python"
    return times, backend, data["sha256"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "executables", nargs="*", type=Path, help="New builds with --benchmark-startup support"
    )
    parser.add_argument("--repeats", type=int, default=7)
    parser.add_argument("--compare-python", action="store_true", help="Also disable Rust")
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    cases = [
        (path, disable)
        for path in (args.executables or [None])
        for disable in ([False, True] if args.compare_python else [False])
    ]
    samples = {case: [] for case in cases}
    labels = {}
    expected = None
    print("Cumulative ms from process creation, except render (worker duration)")
    for iteration in range(args.repeats + 1):
        shift = iteration % len(cases)
        for case in cases[shift:] + cases[:shift]:
            times, backend, digest = launch(*case)
            if expected is not None and digest != expected:
                raise RuntimeError(f"Different startup preview for {case}")
            expected = digest
            if not iteration:
                labels[case] = f"{case[0] or 'source'} ({backend})"
                print(f"{labels[case]}, warm-up {times['preview']:.1f} ms")
                if args.compare_python and (backend == "Python") != case[1]:
                    raise RuntimeError("Expected both Python and Rust backends")
            else:
                samples[case].append(times)
    print(f"Median of {args.repeats} runs per variant")
    fields = ("launcher", "imports", "paint", "preview", "render")
    print("".join(f"{key:>10}" for key in fields))
    for case, runs in samples.items():
        row = "".join(f"{statistics.median(r[key] for r in runs):10.1f}" for key in fields)
        print(row, labels[case])
    print(f"Matching ASCII and preview SHA-256 {expected}")


if __name__ == "__main__":
    main()
