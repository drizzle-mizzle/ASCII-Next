import sys
from pathlib import Path
from time import perf_counter_ns

if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--benchmark-startup":
        entered = perf_counter_ns()
        from startup_probe import measure

        raise SystemExit(measure(Path(sys.argv[2]), entered))

    from ascii_next.app import main

    if len(sys.argv) == 3 and sys.argv[1] == "--bundle-smoke":
        from ascii_next.bundle_smoke import verify_bundle

        raise SystemExit(verify_bundle(Path(sys.argv[2]).resolve()))
    raise SystemExit(main())
