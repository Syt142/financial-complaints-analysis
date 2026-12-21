"""Optional browser audit. Requires Node.js, Playwright and Microsoft Edge."""
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from scripts.evaluate_phase4 import local_service


def main():
    node = shutil.which("node")
    if not node:
        raise SystemExit("Node.js is required for the optional Edge walkthrough.")
    with local_service() as (_, port):
        subprocess.run([node, "scripts/check_phase4_ui.cjs", str(port)], cwd=ROOT, check=True)


if __name__ == "__main__":
    main()
