"""Check the real local HTTP workflow against frozen records and controlled examples."""
import argparse
import csv
from contextlib import closing, contextmanager
import hashlib
from http.client import HTTPConnection
from io import StringIO
import json
import math
from pathlib import Path
import platform
import sys
import threading
import time
import tracemalloc
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from complaints_analyzer.phase2 import digest, months, write_csv
from complaints_analyzer.phase3 import save_json
from complaints_analyzer.phase4_server import make_server

SAMPLES = ROOT / "data/phase4"
SINGLE = ("2024-01", "2024-01", 1)
PERIODS = {"validation": ("2023-01", "2024-12", 20), "test": ("2025-01", "2025-12", 10)}
REPEATS = 30


def check(condition, message):
    if not condition:
        raise ValueError(message)


def frozen_file(phase, filename):
    folder = ROOT / f"evidence_phase{phase}"
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    path = folder / filename
    check(digest(path) == manifest[filename], f"Evidence changed: {filename}")
    return path


def frozen_rows(phase, filename):
    with frozen_file(phase, filename).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


@contextmanager
def local_service():
    with make_server(host="127.0.0.1", port=0) as server:
        worker = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
        worker.start()
        try:
            yield server.server_address
        finally:
            server.shutdown()
            worker.join()


def post(address, route, data, period, expected=None):
    start, end, budget = period
    options = dict(start=start, end=end, budget=budget)
    if expected is not None:
        options["expected"] = json.dumps(expected, ensure_ascii=False)
    query = urlencode(options)
    with closing(HTTPConnection(*address, timeout=10)) as client:
        client.request("POST", f"/api/{route}?{query}", data, {"Content-Type": "text/csv"})
        response = client.getresponse()
        expected_type = "text/csv" if route in {"export", "pending"} and response.status == 200 else "application/json"
        check(response.headers.get_content_type() == expected_type, f"Incorrect response type: {route}")
        return response.status, response.read()


def workflow(address, data, period, expected=None):
    status, body = post(address, "analyze", data, period, expected)
    check(status == 200, f"Analysis failed with HTTP {status}")
    result = json.loads(body)
    check(result["input_sha256"] == hashlib.sha256(data).hexdigest(), "Input digest differs")
    status, body = post(address, "export", data, period, expected)
    check(status == 200, f"Export failed with HTTP {status}")
    reader = csv.DictReader(StringIO(body.decode("utf-8-sig"), newline=""))
    check({"month", "product", "rank", "score", "count", "group_id", "input_sha256"} <= set(reader.fieldnames or ()),
          "Missing CSV export fields")
    return result, list(reader)


def check_context(result, row):
    expected = dict(input_sha256=result["input_sha256"], model_version=result["model_version"],
                    review_start=result["start"], review_end=result["end"], budget=result["budget"],
                    scope_sha256=result["scope_sha256"], completeness=result["completeness"],
                    coverage_status=result["coverage"]["status"])
    expected.update({k: result["summary"][k] for k in ("scored", "selected", "skipped")})
    check(all(str(value) == row.get(k) for k, value in expected.items()), "Download scope differs")
    for key in ("missing", "unexpected"):
        check(json.loads(row[key + "_products"]) == result["coverage"][key], "Coverage list differs")


def check_export(result, exported):
    selected = [r for r in result["rows"] if r["selected"]]
    check(len(exported) == len(selected) == result["summary"]["selected"], "Export size differs")
    for candidate, row in zip(selected, exported):
        check(all(str(candidate[k]) == row[k] for k in ("month", "product", "rank", "count", "group_id",
                                                        "history_start", "history_end")),
              "Exported row differs from analysis")
        check(float(row["score"]) == candidate["score"], "Exported score differs")
        check_context(result, row)
    return selected


def pending_rows(address, data, period, result, expected=None):
    status, body = post(address, "pending", data, period, expected)
    check(status == 200, "Pending download failed")
    rows = list(csv.DictReader(StringIO(body.decode("utf-8-sig"), newline="")))
    check(len(rows) == len(result["skipped"]) == result["summary"]["skipped"], "Missing pending rows")
    for item, row in zip(result["skipped"], rows):
        check(all(item[k] == row[k] for k in ("product", "month", "code", "reason")), "Pending detail differs")
        check_context(result, row)
    return rows


def handoff(address, panel, tasks, outdir):
    """Reconcile an incomplete handoff, then restore the exact missing input record."""
    period = PERIODS["validation"]
    mixed = (SAMPLES / "mixed.csv").read_bytes()
    original = panel.splitlines(keepends=True)
    reduced = b"".join(r for r in original if not r.startswith(b"2022-02,Vehicle loan or lease,741,"))
    check(mixed == reduced and reduced != panel, "Mixed input is not the intended one-row removal")
    roster = sorted({row["product"] for row in frozen_rows(2, "panel.csv")})
    result, main = workflow(address, mixed, period, roster)
    check_export(result, main)
    pending = pending_rows(address, mixed, period, result, roster)
    check(result["summary"]["scored"] == 142 and len(main) == 20 and len(pending) == 2, "Wrong mixed counts")
    check(all(r["product"] == "Vehicle loan or lease" and r["code"] == "missing_history"
              and "2022-02" in r["reason"] for r in pending), "Missing source not identified")
    def keys(rows):
        return {(r["product"], r["month"]) for r in rows}
    check({r["month"] for r in pending} == {"2023-01", "2023-02"}, "Wrong months awaiting review")
    check(not keys(main) & keys(pending), "Pending cells included in ranking")
    tasks.append(task("mixed_handoff", "mixed", "142/20/2", f'{len(result["rows"])}/{len(main)}/{len(pending)}'))
    restored, revised = workflow(address, panel, period, roster)
    check_export(restored, revised)
    check(not pending_rows(address, panel, period, restored, roster), "Pending data survived correction")
    check(restored["input_sha256"] != result["input_sha256"], "Missing change of input")
    check(keys(revised) - keys(main) == keys(pending), "Correction did not restore missing entries")
    check(keys(main) - keys(revised) == {("Checking or savings account", "2023-03"),
                                         ("Money transfer, virtual currency, or money service", "2024-10")},
          "Unexpected promotions after the omission")
    check([(r["product"], r["month"]) for r in revised] ==
          [(r["product"], r["month"]) for r in frozen_rows(2, "top20.csv")], "Correction changed original order")
    tasks.append(task("corrected_handoff", "recovery", "144/20/0",
                      f'{len(restored["rows"])}/{len(revised)}/{len(restored["skipped"])}'))
    for stem, records in [("mixed_selected", main), ("mixed_pending", pending), ("corrected_selected", revised)]:
        write_csv(outdir / (stem + ".csv"), records)


def audit_groups(split, selected, group_count):
    # Rebuild contiguous runs from the original candidate months, ignoring supplied IDs.
    runs = []
    for row in sorted(selected, key=lambda item: (item["product"], item["month"])):
        current = row["month"]
        if (not runs or row["product"] != runs[-1]["product"]
                or len(months(runs[-1]["end"], current)) != 2):
            runs.append(dict(split=split, product=row["product"], start=current, end=current,
                             group_id=row["group_id"], months=0))
        run = runs[-1]
        check(run["group_id"] == row["group_id"], "Consecutive months split across groups")
        run["end"] = current
        run["months"] += 1
    check(len(runs) == group_count == len({r["group_id"] for r in runs}),
          "Unrelated months were grouped or the reported group count differs")
    return runs


def compare(split, result, exported):
    selected = check_export(result, exported)
    scores = [row for row in frozen_rows(3, "scores.csv")
              if row["split"] == split and row["model"] == "mad"]
    scores.sort(key=lambda row: int(row["rank"]))
    size = {"validation": 144, "test": 72}[split]
    check(len(scores) == len(result["rows"]) == result["summary"]["scored"] == size,
          "Score count differs from phase three")
    check(not result["skipped"] and len(selected) == PERIODS[split][2], "Frozen panel coverage differs")
    for current, prior in zip(result["rows"], scores):
        check(all(str(current[k]) == prior[k] for k in ("product", "month", "count", "rank", "selected"))
              and all(math.isclose(current[k], float(prior[k]), rel_tol=1e-12) for k in ("score", "baseline")),
              f"Frozen rank or score differs: {split}")
    phase2_matches = None
    if split == "validation":
        top20 = frozen_rows(2, "top20.csv")
        check(len(top20) == len(selected), "Phase-two budget differs")
        for old, new in zip(top20, selected):
            check((old["product"], old["month"]) == (new["product"], new["month"])
                  and math.isclose(float(old["score"]), new["score"], rel_tol=1e-12),
                  "Phase-two top 20 differs")
        phase2_matches = len(top20)
    runs = audit_groups(split, selected, result["summary"]["groups"])
    return dict(scored=size, selected=len(selected), groups=len(runs), reduction=len(selected)-len(runs),
                score_matches=len(scores), phase2_matches=phase2_matches, exported=len(exported)), runs


def sample_checks(address, tasks):
    normal = (SAMPLES / "normal.csv").read_bytes()
    header, *lines = normal.splitlines()
    reordered = b"\n".join([header, *reversed(lines)])
    valid = [
        ("zero_mad", normal, 30),
        ("changed_count", normal.replace(b",130", b",137"), 37),
        ("reordered", reordered, 30),
        ("no_increase", normal.replace(b",130", b",100"), 0),
    ]
    for name, data, expected in valid:
        result, exported = workflow(address, data, SINGLE)
        selected = check_export(result, exported)
        row, = result["rows"]
        check(row["zero_mad"] and row["scale"] == 1 and row["baseline"] == 100
              and row["score"] == expected and len(selected) == int(expected > 0), name)
        tasks.append(task(name, "valid", f"score={expected}", f"score={row['score']:g}"))

    for name, codes in [("missing", ["missing_history"]), ("incomplete", ["incomplete_month"]),
                        ("renamed", ["insufficient_history", "missing_month"])]:
        result, exported = workflow(address, (SAMPLES / f"{name}.csv").read_bytes(), SINGLE)
        check_export(result, exported)
        pending_rows(address, (SAMPLES / f"{name}.csv").read_bytes(), SINGLE, result)
        actual = sorted(r["code"] for r in result["skipped"])
        check(not result["rows"] and actual == codes and all(r["reason"] for r in result["skipped"]), name)
        tasks.append(task(name, "abstain", "|".join(codes), "|".join(actual)))

    invalid = [
        ("negative", normal.replace(b",130", b",-1"), SINGLE),
        ("month_13", normal.replace(b"2024-01", b"2024-13"), SINGLE),
        ("unexpected_column", normal.replace(b"count", b"count,narrative"), SINGLE),
        ("reversed_period", normal, ("2024-02", "2024-01", 1)),
        ("zero_budget", normal, ("2024-01", "2024-01", 0)),
        ("duplicate", (SAMPLES / "duplicate.csv").read_bytes(), SINGLE),
    ]
    for name, data, period in invalid:
        statuses = []
        for route in ("analyze", "export", "pending"):
            status, body = post(address, route, data, period)
            check(status == 400 and json.loads(body).get("error"), f"Missing rejection: {name}/{route}")
            statuses.append(str(status))
        tasks.append(task(name, "reject", "400/400/400", "/".join(statuses)))

    # Reuse the same server immediately after the duplicate rejection.
    result, exported = workflow(address, normal, SINGLE)
    selected = check_export(result, exported)
    check(len(selected) == 1 and selected[0]["score"] == 30, "Recovery failed")
    tasks.append(task("corrected_duplicate", "recovery", "score=30", f"score={selected[0]['score']:g}"))


def task(name, kind, expected, observed):
    return dict(case=name, category=kind, expected=expected, observed=observed, passed=expected == observed)


def benchmark(address, panel, split, reference, timings, roster):
    period = PERIODS[split]
    samples = []
    for repeat in range(1, REPEATS + 1):
        start = time.perf_counter_ns()
        result = workflow(address, panel, period, roster)
        elapsed = (time.perf_counter_ns() - start) / 1e6
        check(result == reference, f"Repeated response changed: {split} run {repeat}")
        samples.append(elapsed)
        timings.append(dict(split=split, repeat=repeat, elapsed_ms=elapsed))

    # A separate, untimed request pair avoids adding tracing overhead to latencies.
    tracemalloc.start()
    try:
        measured = workflow(address, panel, period, roster)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    check(measured == reference, f"Memory probe response changed: {split}")
    samples.sort()
    return dict(repeats=REPEATS, p50_ms=samples[math.ceil(REPEATS * 0.50) - 1],
                p95_ms=samples[math.ceil(REPEATS * 0.95) - 1], peak_kib=peak / 1024)


def run_evaluation(outdir: Path):
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    check(not any(outdir.iterdir()), "Use a new or empty evaluation directory")
    panel_path = frozen_file(2, "panel.csv")
    panel = panel_path.read_bytes()
    roster = sorted({row["product"] for row in frozen_rows(2, "panel.csv")})
    tasks, groups, timings = [], [], []
    comparison, latency = {}, {}
    with local_service() as address:
        for split, period in PERIODS.items():
            reference = workflow(address, panel, period, roster)
            comparison[split], runs = compare(split, *reference)
            groups.extend(runs)
            tasks.append(task(split, "valid", f"export={period[2]}", f"export={len(reference[1])}"))
            latency[split] = benchmark(address, panel, split, reference, timings, roster)
        sample_checks(address, tasks)
        handoff(address, panel, tasks, outdir)
    checks = {}
    for row in tasks:
        category = checks.setdefault(row["category"], {"passed": 0, "total": 0})
        category["total"] += 1
        category["passed"] += int(row["passed"])
    check(all(t["passed"] for t in tasks), "A workflow returned unexpected output")
    metrics = dict(
        python=platform.python_version(), platform=platform.platform(), panel_sha256=digest(panel_path),
        config_sha256=digest(ROOT / "configs/phase4.json"), checks=checks, comparison=comparison,
        latency=latency, timing_scope="Loopback HTTP analyze + export including JSON/CSV parsing, six expected labels, warm, validation then test, serial, nearest rank",
        memory_scope="One separate workflow per split, Python traced allocations in client + server, not process RSS",
    )
    write_csv(outdir / "tasks.csv", tasks)
    write_csv(outdir / "groups.csv", groups)
    write_csv(outdir / "latency.csv", timings)
    write_csv(outdir / "comparison.csv", [dict(split=s, **v) for s, v in comparison.items()])
    save_json(outdir / "metrics.json", metrics)
    return metrics


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--outdir", type=Path, default=ROOT / "results/phase4_eval")
    args = parser.parse_args()
    print(json.dumps(run_evaluation(args.outdir), indent=2))
