"""Run the phase-four checks, independent reference and size study in PyCharm."""
from datetime import datetime, timezone
import os
from pathlib import Path
import platform
import sys
from tempfile import mkdtemp

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.run_phase3 import RESULTS, publish, record, run_command


def main():
    RESULTS.mkdir(exist_ok=True)
    run_dir = Path(mkdtemp(prefix="phase4-run-", dir=RESULTS))
    stage = run_dir / "artifacts"
    log_path = run_dir / "run_log.txt"
    relative = Path("results") / run_dir.name / stage.name
    with log_path.open("w", encoding="utf-8", newline="\n") as log:
        record(log, f"PHASE 4 | {datetime.now(timezone.utc).isoformat()}")
        record(log, f"Python {platform.python_version()} | {platform.system()} | "
                    f"PYCHARM_HOSTED={os.getenv('PYCHARM_HOSTED', 'unset')}")
        for arguments in (
            ["-m", "unittest", "discover", "-s", "tests", "-v"],
            ["scripts/evaluate_phase4.py", "--outdir", relative.as_posix()],
            ["scripts/phase4_gap_study.py", (relative / "gaps.csv").as_posix()],
            ["scripts/phase4_independent.py", "--outdir", relative.as_posix()],
            ["scripts/phase4_coverage.py", "--outdir", relative.as_posix()],
            ["scripts/phase4_scale.py", "--outdir", relative.as_posix()],
        ):
            code = run_command(arguments, log)
            if code:
                return code
        record(log, "PHASE 4 COMPLETE | tests, HTTP, gaps, independent audit, coverage and size study completed")
    log_path.rename(stage / "run_log.txt")
    publish(run_dir, RESULTS / "phase4")
    if not any(run_dir.iterdir()):
        run_dir.rmdir()
    print("Published: results/phase4")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
