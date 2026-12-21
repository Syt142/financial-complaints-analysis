"""Independent reference arithmetic and a paired audit of the two CSV handoffs.

Only the HTTP service factory is imported from the application. Neither frozen
scores nor application parameters are used to construct expected results.
"""
import argparse
from collections import defaultdict
from contextlib import closing, contextmanager
import csv
from fractions import Fraction
from hashlib import sha256
from http.client import HTTPConnection
from io import StringIO
import json
from math import isclose
from pathlib import Path
import sys
import threading
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
VALIDATION = ("2023-01", "2024-12", 20)
TEST = ("2025-01", "2025-12", 10)
EXAMPLE = ("Vehicle loan or lease", "2022-02")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def frozen(name):
    folder = ROOT / "evidence_phase2"
    expected = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))[name]
    data = (folder / name).read_bytes()
    require(sha256(data).hexdigest() == expected, f"Changed input: {name}")
    return data


def parse(data):
    return list(csv.DictReader(StringIO(data.decode("utf-8-sig"), newline="")))


def encode(rows):
    buf = StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8")


def key(row):
    return row["product"], row["month"]


def serial(month):
    year, number = map(int, month.split("-"))
    return 12 * year + number - 1


def stamp(number):
    year, offset = divmod(number, 12)
    return f"{year:04}-{offset + 1:02}"


def exact_point(history, count):
    """The middle pair sums represent 2*median and 4*MAD for 12 counts."""
    require(len(history) == 12, "Expected 12 observations")
    a = sorted(history)
    center2 = a[5] + a[6]
    doubled = sorted(abs(2 * value - center2) for value in a)
    mad4 = doubled[5] + doubled[6]
    # 1.4826 = 7413 / 5000, so the denominator is on a 1/20000 grid.
    score = Fraction(10000 * max(0, 2 * count - center2), max(20000, 7413 * mad4))
    return Fraction(center2, 2), Fraction(mad4, 4), score


def reference(records, period):
    """Oracle for the frozen complete panel and single missing/zero history cells."""
    start, end, budget = period
    counts = {key(row): int(row["count"]) for row in records}
    require(len(records) == len(counts), "Duplicate reference input")
    scores, skipped = {}, set()
    for product in sorted({p for p, _ in counts}):
        for t in range(serial(start), serial(end) + 1):
            k = product, stamp(t)
            past = [counts.get((product, stamp(t - lag))) for lag in range(1, 13)]
            if None in past:
                skipped.add(k)
                continue
            center, mad, score = exact_point(past, counts[k])
            scores[k] = dict(count=counts[k], baseline=center, mad=mad, score=score,
                             history_start=stamp(t - 12), history_end=stamp(t - 1), group_id=None)
    # Ascending month and product are the tie breakers, including at zero.
    order = sorted(scores, key=lambda k: (-scores[k]["score"], k[1], k[0]))
    chosen = defaultdict(list)
    for rank, k in enumerate(order, 1):
        positive_pick = rank <= budget and scores[k]["score"] > 0
        scores[k].update(rank=rank, selected=positive_pick)
        if positive_pick:
            chosen[k[0]].append(k[1])
    # Within a product, adjacent months have equal (month ordinal - position).
    groups = {}
    for product in sorted(chosen):
        for offset, month in enumerate(sorted(chosen[product])):
            run = (product, serial(month) - offset)
            scores[product, month]["group_id"] = groups.setdefault(run, len(groups) + 1)
    return {k: scores[k] for k in order}, skipped


def selected(scores):
    return [k for k in scores if scores[k]["selected"]]


def close(a, b):
    return isclose(float(a), float(b), rel_tol=1e-12, abs_tol=1e-12)


def verify(oracle, body):
    scores, skipped = oracle
    require([key(r) for r in body["rows"]] == list(scores), "Order or coverage differs")
    require(len(body["skipped"]) == len(skipped) and {key(r) for r in body["skipped"]} == skipped,
            "Pending month differs")
    for row in body["rows"]:
        other = scores[key(row)]
        for name in ("rank", "count", "selected", "group_id"):
            require(row[name] == other[name], f"{name} differs for {key(row)}")
        for name in ("baseline", "mad", "score"):
            require(close(row[name], other[name]), f"{name} differs for {key(row)}")


@contextmanager
def live_server():
    if __package__ in (None, ""):
        sys.path.insert(0, str(ROOT))
    from complaints_analyzer.phase4_server import make_server

    with make_server() as server:
        worker = threading.Thread(target=server.serve_forever, args=(0.05,))
        worker.start()
        try:
            yield server.server_address
        finally:
            server.shutdown()
            worker.join()


def post(address, data, period, endpoint):
    params = urlencode(dict(zip(("start", "end", "budget"), period)))
    with closing(HTTPConnection(*address, timeout=20)) as client:
        client.request("POST", f"/api/{endpoint}?{params}", data, {"Content-Type": "text/csv"})
        response = client.getresponse()
        require(response.status == 200, f"HTTP {response.status} for {endpoint}")
        return response.read()


def compare(address, data, period):
    oracle = reference(parse(data), period)
    observed = json.loads(post(address, data, period, "analyze"))
    verify(oracle, observed)
    return oracle, observed


def downloads(address, data, period, oracle):
    scores, skipped = oracle
    chosen = selected(scores)
    rows = parse(post(address, data, period, "export"))
    pending = parse(post(address, data, period, "pending"))
    require([key(r) for r in rows] == chosen, "Exported shortlist differs")
    require(len(pending) == len(skipped) and {key(r) for r in pending} == skipped,
            "Pending download differs")
    for row in pending:
        require(row["code"] == "missing_history" and EXAMPLE[1] in row["reason"], "Gap not localized")
    metadata = dict(review_start=period[0], review_end=period[1], budget=period[2],
                    scored=len(scores), skipped=len(skipped), selected=len(chosen),
                    model_version="mad12-v1", input_sha256=sha256(data).hexdigest())
    for row in rows + pending:
        for name, value in metadata.items():
            require(row[name] == str(value), f"Exported {name} differs")
    for row in rows:
        known = scores[key(row)]
        for name in ("rank", "count", "group_id", "history_start", "history_end"):
            require(row[name] == str(known[name]), f"Exported {name} differs")
        for name in ("score", "baseline", "mad"):
            require(close(row[name], known[name]), f"Exported {name} differs")
    return rows


def handoff_tasks(old, new, scores, digest):
    """Per-record exact lookup on matched CSVs only. No inferred fields or user timings."""
    order = selected(scores)
    require([key(r) for r in old] == [key(r) for r in new] == order, "Different comparison cohorts")
    tasks = []
    for fields in (("count",), ("score",), ("history_start", "history_end"),
                   ("group_id",), ("skipped",), ("input_sha256",)):
        def matches(row):
            expected = dict(scores[key(row)], skipped=0, input_sha256=digest)
            if any(name not in row for name in fields):
                return False
            return all(close(row[f], expected[f]) if f == "score" else row[f] == str(expected[f])
                       for f in fields)
        tasks.append(dict(task="+".join(fields), records=len(order),
                          phase2_direct=sum(map(matches, old)), phase4_direct=sum(map(matches, new))))
    return tasks


def cross_table(trials):
    cells = []
    for changed in (0, 1):
        for different in (0, 1):
            rows = [r for r in trials if bool(r["zero_changed_scores"]) == changed
                    and bool(r["zero_replacements"]) == different]
            cells.append(dict(score_changed=changed, membership_changed=different, trials=len(rows),
                              changed_scores=sum(r["zero_changed_scores"] for r in rows)))
    return cells


def example_rows(full, zero, guarded, restored):
    changed = set(selected(full)) | set(selected(zero)) | set(selected(guarded))
    results = []
    for k in sorted(changed):
        row = dict(product=k[0], month=k[1])
        for name, scores in [("full", full), ("zero", zero), ("guarded", guarded), ("restored", restored)]:
            item = scores.get(k)
            row[name + "_score"] = float(item["score"]) if item else ""
            row[name + "_rank"] = item["rank"] if item else ""
            row[name + "_status"] = ("selected" if item["selected"] else "outside") if item else "pending"
        results.append(row)
    return results


def perturbations(address, panel, full, original_download):
    records = parse(panel)
    top = set(selected(full))
    trials, example = [], []
    for index, row in enumerate(records):
        if not row["month"].startswith("2022-"):
            continue
        gap = encode(records[:index] + records[index + 1:])
        zero_data = encode(records[:index] + [dict(row, count="0")] + records[index + 1:])
        (zero, zero_skips), _ = compare(address, zero_data, VALIDATION)
        (guarded, skipped), _ = compare(address, gap, VALIDATION)
        require(not zero_skips and len(selected(zero)) == len(selected(guarded)) == len(top),
                "Invalid perturbation coverage")
        require(all(full[k]["score"] == guarded[k]["score"] == zero[k]["score"] for k in guarded),
                "Unaffected reference score changed")
        trials.append(dict(product=row["product"], gap=row["month"], original=row["count"],
                           abstained=len(skipped), guarded_replacements=len(top - set(selected(guarded))),
                           zero_replacements=len(top - set(selected(zero))),
                           zero_changed_scores=sum(full[k]["score"] != zero[k]["score"] for k in full)))
        if key(row) == EXAMPLE:
            downloads(address, gap, VALIDATION, (guarded, skipped))
            recovery, _ = compare(address, panel, VALIDATION)
            require(downloads(address, panel, VALIDATION, recovery) == original_download,
                    "Corrected download differs from initial output")
            example = example_rows(full, zero, guarded, recovery[0])
    require(len(trials) == 72 and example, "Incomplete gap grid")
    return trials, example


def run(address):
    panel = frozen("panel.csv")
    checks, summary = [], {}
    for split, period, size in [("validation", VALIDATION, 144), ("test", TEST, 72)]:
        (scores, skipped), observed = compare(address, panel, period)
        require(len(scores) == size and not skipped, "Unexpected panel coverage")
        rows = downloads(address, panel, period, (scores, skipped))
        summary[split] = dict(matches=size, selected=len(rows), groups=len({r["group_id"] for r in rows}))
        for r in observed["rows"]:
            ref = scores[key(r)]
            checks.append(dict(split=split, product=r["product"], month=r["month"], count=r["count"],
                               baseline=r["baseline"], reference_baseline=float(ref["baseline"]),
                               score=r["score"], reference_score=float(ref["score"]),
                               exact_score=str(ref["score"]), rank=r["rank"], selected=r["selected"],
                               group_id=r["group_id"], matched=True))
        if split == "validation":
            full, initial = scores, rows
    tasks = handoff_tasks(parse(frozen("top20.csv")), initial, full, sha256(panel).hexdigest())
    trials, example = perturbations(address, panel, full, initial)
    cross = cross_table(trials)
    summary["gaps"] = dict(trials=len(trials), verified_perturbed_rankings=len(trials) * 2,
                           abstained=sum(t["abstained"] for t in trials),
                           zero_changed_scores=sum(t["zero_changed_scores"] for t in trials))
    summary["mixed"] = next(t for t in trials if (t["product"], t["gap"]) == EXAMPLE)
    return summary, {"independent_scores": checks, "independent_gaps": trials, "mixed_case": example,
                     "gap_cross": cross, "artifact_tasks": tasks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--outdir", type=Path, required=True)
    out = parser.parse_args().outdir
    with live_server() as address:
        summary, tables = run(address)
    out.mkdir(parents=True, exist_ok=True)
    for name, table in tables.items():
        (out / f"{name}.csv").write_bytes(encode(table))
    report = json.dumps(summary, indent=2)
    (out / "independent.json").write_text(report + "\n", encoding="utf-8", newline="\n")
    print(report)


if __name__ == "__main__":
    main()
