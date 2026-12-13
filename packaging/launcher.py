import sys
from pathlib import Path

from ascii_next.app import main

if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--bundle-smoke":
        from ascii_next.bundle_smoke import verify_bundle

        raise SystemExit(verify_bundle(Path(sys.argv[2]).resolve()))
    raise SystemExit(main())
