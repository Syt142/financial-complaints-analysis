"""One-click phase-five experiment, with a fresh output directory on each run."""
from datetime import datetime, timezone
from pathlib import Path
from tempfile import mkdtemp
import os
import platform
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.run_phase3 import RESULTS, publish, record, run_command


def main():
    RESULTS.mkdir(exist_ok=True)
    job = Path(mkdtemp(prefix="phase5-run-", dir=RESULTS))
    temp = job / "artifacts"
    temp.mkdir()
    output = temp.relative_to(RESULTS.parent).as_posix()
    with (temp / "run_log.txt").open("w", encoding="utf-8", newline="\n") as log:
        record(log, f"PHASE 5 | {datetime.now(timezone.utc).isoformat()}")
        record(log, f"Python {platform.python_version()} | {platform.system()} | "
                    f"PYCHARM_HOSTED={os.getenv('PYCHARM_HOSTED', 'unset')}")
        for args in (["-m","unittest","discover","-s","tests","-v"],
                     ["scripts/verify_phase4.py"],
                     ["scripts/phase5_audit.py","--outdir",output],
                     ["scripts/phase5_study.py","--outdir",output],
                     ["scripts/verify_phase5.py",output,"--checking-run"]):
            code = run_command(args, log)
            if code:
                return code
        record(log, "PHASE 5 COMPLETE")
    publish(job, RESULTS / "phase5")
    if not any(job.iterdir()):
        job.rmdir()
    print("Published: results/phase5")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
