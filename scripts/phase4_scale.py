"""Measure the review service on one frozen panel and four controlled file sizes."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
import time
import tracemalloc

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from complaints_analyzer.phase2 import digest, write_csv
from complaints_analyzer.phase3 import save_json
from complaints_analyzer.phase4 import CONFIG
from scripts.evaluate_phase4 import (
    PERIODS, check, check_export, compare, frozen_file, local_service, post, workflow,
)


PLAN = ROOT / "configs/phase4_scale.json"
SPEC = json.loads(PLAN.read_text(encoding="utf-8"))
PERIOD = tuple(SPEC["period"])
PRODUCTS = SPEC["synthetic_products"]


def synthetic_panel(size):
    """Every larger input prepends older rows to identical recent observations."""
    # Counting backwards makes the extra row at 50,001 a new valid key.
    end = 2024 * 12 + 11
    output = bytearray(b"month,product,count\n")
    for offset in reversed(range(size)):
        months_back, product = divmod(offset, PRODUCTS)
        year, month_index = divmod(end - months_back, 12)
        base = 1000 + 10 * product
        count = base + (100 + product if not months_back else month_index)
        output.extend(f"{year:04d}-{month_index+1:02d},S{product:03d},{count}\n".encode("ascii"))
    return bytes(output)


def check_synthetic(result, exported):
    selected = check_export(result, exported)
    expected = [(f"S{i:03d}", "2024-12") for i in range(PRODUCTS - 1, PRODUCTS - 21, -1)]
    check([(r["product"], r["month"]) for r in selected] == expected, "Unexpected synthetic top 20")
    check(result["summary"]["products"] == PRODUCTS and not result["skipped"]
          and len(result["rows"]) == result["summary"]["scored"] == PRODUCTS * 24
          and result["summary"]["groups"] == 20, "Synthetic coverage differs")
    # Every 12-month history is a permutation of base + 0, ..., base + 11.
    # This closed-form check does not invoke the model or use its median helper.
    for r in result["rows"]:
        index = int(r["product"][1:])
        base = 1000 + 10 * index
        offset = 100 + index if r["month"] == "2024-12" else int(r["month"][-2:]) - 1
        expected_score = max(0, offset - 5.5) / (1.4826 * 3)
        check(r["count"] == base + offset and r["baseline"] == base + 5.5 and r["mad"] == 3
              and math.isclose(r["score"], expected_score, rel_tol=1e-12), "Synthetic score differs")


def rejected_statuses(address, data):
    check(len(data) <= CONFIG["max_bytes"], "Byte limit would confound the row-limit test")
    statuses = []
    for route in ("analyze", "export", "pending"):
        status, body = post(address, route, data, PERIOD)
        check(status == 400 and str(CONFIG["max_records"]) in json.loads(body).get("error", ""),
              f"{route} did not reject specifically for excess rows")
        statuses.append(status)
    return statuses


def timed_rounds(address, panels, references, repeats):
    # Each size occupies each order position equally often, limiting drift.
    sizes = list(panels)
    check(repeats > 0 and repeats % len(sizes) == 0, "Unbalanced timing schedule")
    timings = []
    for repeat in range(1, repeats + 1):
        for order, size in enumerate(sizes, 1):
            panel = panels[size]
            start = time.perf_counter_ns()
            observed = workflow(address, panel, PERIOD)
            elapsed = (time.perf_counter_ns() - start) / 1e6
            check(observed == references[size], f"Repeated response changed: {size} run {repeat}")
            timings.append(dict(rows=size, repeat=repeat, order=order, elapsed_ms=elapsed))
        sizes = sizes[1:] + sizes[:1]
    return timings


def allocation_probe(address, panel, reference):
    tracemalloc.start()
    try:
        measured = workflow(address, panel, PERIOD)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    check(measured == reference, "Memory probe response changed")
    return peak / 1024


def summary_row(size, data, statuses, reference=None, elapsed=(), peak=""):
    real = size == SPEC["real_rows"]
    result = reference[0] if reference else None
    ordered = sorted(elapsed)
    p50 = ordered[math.ceil(len(ordered) * .50) - 1] if ordered else ""
    p95 = ordered[math.ceil(len(ordered) * .95) - 1] if ordered else ""
    return dict(source="real" if real else "synthetic", rows=size, bytes=len(data),
                products=result["summary"]["products"] if result else PRODUCTS,
                scored=len(result["rows"]) if result else "", exported=len(reference[1]) if result else "",
                repeats=len(ordered), p50_ms=p50, p95_ms=p95, peak_kib=peak,
                target_met=p95 <= SPEC["p95_target_ms"] if ordered else "",
                analyze_status=statuses[0], export_status=statuses[1],
                pending_status=statuses[2] if len(statuses) == 3 else "",
                input_sha256=hashlib.sha256(data).hexdigest())


def run_scale(outdir):
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    names = ("scale.csv", "scale_latency.csv", "scale_protocol.json")
    check(not any((outdir / name).exists() for name in names), "Use a directory without prior scale results")
    check(PERIOD == PERIODS["validation"] == ("2023-01", "2024-12", 20) and CONFIG["window"] == 12
          and SPEC["warmups_per_size"] == 1 and PRODUCTS == CONFIG["max_products"]
          and max(SPEC["synthetic_rows"]) == CONFIG["max_records"] == SPEC["rejection_rows"] - 1,
          "Scale design differs from the reference period or system limits")
    real = SPEC["real_rows"]
    panels = {real: frozen_file(2, "panel.csv").read_bytes()}
    panels.update((n, synthetic_panel(n)) for n in SPEC["synthetic_rows"])
    oversized = SPEC["rejection_rows"]
    over_data = synthetic_panel(oversized)
    references, summary = {}, []
    with local_service() as address:
        first_synthetic = SPEC["synthetic_rows"][0]
        for size, data in panels.items():
            check(len(data.splitlines()) == size + 1, "Unexpected fixture size")
            references[size] = workflow(address, data, PERIOD)
            if size == real:
                compare("validation", *references[size])
            else:
                check_synthetic(*references[size])
                check(references[size][0]["rows"] == references[first_synthetic][0]["rows"],
                      "Appending older history changed the scored rows")

        timings = timed_rounds(address, panels, references, SPEC["repeats"])
        for size, data in panels.items():
            peak = allocation_probe(address, data, references[size])
            elapsed = [t["elapsed_ms"] for t in timings if t["rows"] == size]
            # workflow() requires HTTP 200 on both routes for every completed trial.
            summary.append(summary_row(size, data, (200, 200), references[size], elapsed, peak))
        statuses = rejected_statuses(address, over_data)
        summary.append(summary_row(oversized, over_data, statuses))
        check(workflow(address, panels[real], PERIOD) == references[real],
              "Service did not recover after oversized panel")

    write_csv(outdir / "scale_latency.csv", timings)
    write_csv(outdir / "scale.csv", summary)
    save_json(outdir / "scale_protocol.json", dict(
        plan=SPEC, plan_sha256=digest(PLAN), config_sha256=digest(ROOT / "configs/phase4.json"),
        valid_sizes_within_target=[r["rows"] for r in summary if r["target_met"] is True],
        valid_sizes_over_target=[r["rows"] for r in summary if r["target_met"] is False],
        recovery_after_rejection=True,
    ))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--outdir", type=Path, required=True)
    for row in run_scale(parser.parse_args().outdir):
        print(f"Scale {row['rows']}: {row['analyze_status']}/{row['export_status']}"
              f" P95_ms={row['p95_ms']} target_met={row['target_met']}")
