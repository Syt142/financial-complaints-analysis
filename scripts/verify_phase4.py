"""Read-only reconciliation for the revised phase-four submission or a rerun."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]


def require(ok, what):
    if not ok:
        raise ValueError(what)


def verify(folder):
    def read(name):
        with (folder / (name + ".csv")).open(encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))

    def load(name):
        return json.loads((folder / (name + ".json")).read_bytes())

    def quantiles(times, summary):
        values = sorted(float(r["elapsed_ms"]) for r in times)
        require(len(values) == 30 and {int(r["repeat"]) for r in times} == set(range(1, 31)),
                "Missing repeat")
        require(values[0] > 0 and values[14] == float(summary["p50_ms"])
                and values[28] == float(summary["p95_ms"]), "Quantile mismatch")

    log = (folder / "run_log.txt").read_text(encoding="utf-8")
    count = re.search(r"Ran (\d+) tests in ", log)
    passed = re.findall(r"^test_.*? \.\.\. ok$", log, flags=re.M)
    require(count and int(count[1]) == len(passed) >= 83 and len(set(passed)) == len(passed)
            and "PHASE 4 COMPLETE" in log and log.count("Exit code: 0") == 6, "Incomplete run")
    baseline = ROOT / "evidence_phase4/baseline"
    for name in ("independent_scores", "groups", "tasks", "gaps", "comparison"):
        f = name + ".csv"
        require((folder / f).read_bytes() == (baseline / f).read_bytes(), f"Frozen result changed: {f}")
    tasks, metrics = read("tasks"), load("metrics")
    require(len({r["case"] for r in tasks}) == len(tasks) == 18 and
            all(r["expected"] == r["observed"] and r["passed"] == "True" for r in tasks), "Task failure")
    for k, n in Counter(r["category"] for r in tasks).items():
        require(metrics["checks"][k] == {"passed": n, "total": n}, "Task summary differs")
    for split, size in [("validation", 144), ("test", 72)]:
        rows = [r for r in read("independent_scores") if r["split"] == split]
        require(len(rows) == size == metrics["comparison"][split]["score_matches"]
                and all(r["matched"] == "True" for r in rows), "Independent reference mismatch")
        quantiles([r for r in read("latency") if r["split"] == split], metrics["latency"][split])
    gaps, reference = read("gaps"), read("independent_gaps")
    require(len(gaps) == len(reference) == 72 and
            all(all(a[k] == v for k, v in b.items()) for a, b in zip(gaps, reference)), "Gap mismatch")
    for cell in read("gap_cross"):
        chosen = [r for r in gaps if (int(r["zero_changed_scores"]) > 0) == int(cell["score_changed"])
                  and (int(r["zero_replacements"]) > 0) == int(cell["membership_changed"])]
        require(len(chosen) == int(cell["trials"]) and
                sum(int(r["zero_changed_scores"]) for r in chosen) == int(cell["changed_scores"]), "Cross-tab")
    require(len(read("gap_cross")) == 4 and sum(int(r["trials"]) for r in read("gap_cross")) == 72, "Cells")
    selected, pending, fixed = [read(n) for n in ("mixed_selected", "mixed_pending", "corrected_selected")]
    require([len(selected), len(pending), len(fixed)] == [20, 2, 20], "Handoff counts")
    require(all(r["input_sha256"] == sha256((ROOT / "data/phase4/mixed.csv").read_bytes()).hexdigest()
                and r["skipped"] == "2" for r in selected + pending), "Mixed input")
    require(all(r["input_sha256"] == metrics["panel_sha256"] and r["skipped"] == "0" for r in fixed),
            "Missing recovery")
    for batch in (selected + pending, fixed):
        require(len({r["scope_sha256"] for r in batch}) == 1 and
                all(r["coverage_status"] == "matched" and r["completeness"] == "undeclared"
                    and r["completeness_note"] == "完整性未声明" for r in batch), "Handoff status")
    require(selected[0]["scope_sha256"] != fixed[0]["scope_sha256"], "Stale scope")
    trials, summary = read("coverage"), load("coverage")
    original = Counter(r["product"] for r in read("independent_scores")
                       if r["split"] == "validation" and r["selected"] == "True")
    require(len(trials) == len(original) == 6 and {r["omitted_product"] for r in trials} == set(original),
            "Missing product trials")
    require(summary["baseline_sha256"] == sha256((baseline / "independent_scores.csv").read_bytes()).hexdigest()
            and [summary[k] for k in ("trials", "unchecked_detected", "checked_detected", "declared_ones_detected",
                 "pending_product_months", "rankings_preserved", "shortlists_preserved", "matched_scored", "matched_selected")]
            == [6, 0, 6, 6, 144, 6, 6, 216, 30], "Coverage summary")
    for r in trials:
        require([int(r[k]) for k in ("removed_rows", "remaining_rows", "scored", "selected",
                 "unchecked_missing", "checked_missing", "unchecked_pending", "checked_pending",
                 "original_top20_exits")] == [104, 520, 120, 20, 0, 1, 0, 24, original[r["omitted_product"]]]
                and all(r[k] == "True" for k in ("same_rankings", "same_selected", "declared_ones_detected")),
                "Coverage trial")
    flags = read("completeness")
    require([[r[k] for k in ("case", "http_status", "scored", "selected", "pending", "matches_frozen",
                               "same_main", "error_line")] for r in flags] == [
        ["validation", "200", "144", "20", "0", "144", "20", ""],
        ["test", "200", "72", "10", "0", "72", "10", ""],
        ["explicit_zero", "200", "132", "20", "12", "", "", ""],
        ["blank", "400", "", "", "", "", "", "3"], ["illegal", "400", "", "", "", "", "", "3"]
    ], "Completeness cases")
    spec = load("scale_protocol")
    require(spec["recovery_after_rejection"] and
            spec["plan_sha256"] == sha256((ROOT / "configs/phase4_scale.json").read_bytes()).hexdigest()
            and metrics["config_sha256"] == spec["config_sha256"] ==
            sha256((ROOT / "configs/phase4.json").read_bytes()).hexdigest(), "Protocol mismatch")
    scale, times = read("scale"), read("scale_latency")
    require([int(r["rows"]) for r in scale] == [624, 5000, 10000, 30000, 50000, 50001]
            and len(times) == 150, "Scale design")
    for s in scale[:-1]:
        runs = [r for r in times if r["rows"] == s["rows"]]
        quantiles(runs, s)
        require(Counter(int(r["order"]) for r in runs) == {i: 6 for i in range(1, 6)}, "Unbalanced order")
        require(str(float(s["p95_ms"]) <= spec["plan"]["p95_target_ms"]) == s["target_met"], "Target")
    require(all(scale[-1][route+"_status"] == "400" for route in ("analyze", "export", "pending"))
            and int(scale[-1]["bytes"]) < 2**21, "Boundary rejection")
    if (folder / "browser.json").is_file():
        browser = load("browser")
        require(not browser["faults"] and len(set(browser["cases"])) == len(browser["cases"]) == 18, "Browser walkthrough")
        print("Edge: 18 recorded checks, no reported faults")
    print(f"Verified: {len(passed)} tests, 18 scenarios, 216 comparisons, 72 paired gaps, 6 product omissions, 5 declaration checks, 20+2 handoff, 150 timings.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", type=Path, default=ROOT / "evidence_phase4")
    verify(parser.parse_args().path)
