from __future__ import annotations

import os
import subprocess
import sys


def main() -> int:
    if not os.environ.get("PFL_DATABASE_URL"):
        print("PFL_DATABASE_URL must be set", file=sys.stderr)
        return 2

    cmd = [sys.executable, "-m", "pfl.cli", "run", "--source", "trustpilot", "--target", "smoke", "--item-limit", "2"]
    print("Running:", " ".join(cmd))
    p = subprocess.run(cmd, check=False)
    return p.returncode


if __name__ == "__main__":
    raise SystemExit(main())
