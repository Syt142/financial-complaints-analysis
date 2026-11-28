"""Run the complete test suite and the phase-three experiment from PyCharm."""
from datetime import datetime, timezone
import os
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import mkdtemp


ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"


def record(log, line):
    print(line, flush=True)
    print(line, file=log, flush=True)


def run_command(arguments, log):
    record(log, "python " + " ".join(arguments))
    with subprocess.Popen(
        [sys.executable, "-u", *arguments], cwd=ROOT,
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        encoding="utf-8", errors="replace",
    ) as process:
        for line in process.stdout:
            record(log, line.rstrip("\r\n"))
        code = process.wait()
    record(log, f"Exit code: {code}")
    return code


def publish(run_dir, destination):
    # Concurrent IDE/terminal runs prepare independently. Only one swaps results.
    with (destination.parent / ".phase3-publish.lock").open("a+b") as lock:
        lock.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        archived = run_dir / "previous_success"
        if destination.exists():
            destination.rename(archived)
        try:
            (run_dir / "artifacts").rename(destination)
        except OSError:
            if archived.exists():
                archived.rename(destination)
            raise


def main():
    RESULTS.mkdir(exist_ok=True)
    run_dir = Path(mkdtemp(prefix="phase3-run-", dir=RESULTS))
    stage = run_dir / "artifacts"
    log_path = run_dir / "run_log.txt"
    print(f"Run log: {log_path.relative_to(ROOT)}", flush=True)
    with log_path.open("w", encoding="utf-8", newline="\n") as log:
        record(log, f"PHASE 3 | {datetime.now(timezone.utc).isoformat()}")
        record(log, f"Python {platform.python_version()} | {platform.system()} | "
               f"PYCHARM_HOSTED={os.getenv('PYCHARM_HOSTED', 'unset')}")
        code = run_command(["-m", "unittest", "discover", "-s", "tests", "-v"], log)
        if code:
            return code
        code = run_command(["-m", "complaints_analyzer.phase3",
                            "--outdir", stage.relative_to(ROOT).as_posix()], log)
        if code:
            return code
        record(log, "PHASE 3 COMPLETE | tests and experiment exited successfully")
    log_path.rename(stage / "run_log.txt")
    destination = RESULTS / "phase3"
    publish(run_dir, destination)
    if not any(run_dir.iterdir()):
        run_dir.rmdir()
    print(f"Published: {destination.relative_to(ROOT)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
