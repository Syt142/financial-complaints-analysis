"""Check the report's counting argument without running the scoring implementation.

H is the number of targets from January, never the length of the 12-month history.
Only H=1,3,6,12 have recorded system runs. Other H are mathematics checks only.
"""
import argparse
import csv
import hashlib
import io
import json
from collections import Counter
from itertools import combinations, product
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PAIRS = tuple(combinations(range(1, 13), 2))


def check(ok, detail):
    if not ok:
        raise ValueError(f"Window proof failed: {detail}")


def predicted(h):
    """Number of pairs for which the first missing source per target suffices."""
    if not 1 <= h <= 12:
        raise ValueError("H must be in 1..12")
    return 66 - (13 - h) * (12 - h) // 2


def calendar(h, i, j):
    """Build the previous twelve calendar months explicitly, including year rollover."""
    # Index 1..12 denotes the previous year, 13..24 the target year.
    windows = [range(target - 12, target) for target in range(13, 13 + h)]
    missing = [[m for m in window if m in (i, j)] for window in windows]
    first = {row[0] for row in missing if row}
    after_late = [t for t, row in enumerate(missing, 1) if row == [j]]
    check([i] not in missing, ("isolated earlier gap", h, i, j))
    check((len(first) == 2) == (i < h), ("visibility", h, i, j))
    check(len(after_late) == max(0, min(h, j) - i), ("single repair", h, i, j))
    return first, after_late, sum(map(bool, missing)), sum(map(len, missing))


def read_csv(data):
    return list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))


def calculate(cases, repairs, summary, products):
    for h in range(1, 13):
        count = sum(len(calendar(h, i, j)[0]) == 2 for i, j in PAIRS)
        check(count == predicted(h) == (h - 1) * (24 - h) // 2, ("identity", h))
    horizons = (1, 3, 6, 12)
    groups = set(product(("2023", "2025"), products))
    check(len(groups) == 12, "expected six products and two target years")
    expected = set(product(groups, horizons, PAIRS))
    repairs_by_key = {(r["year"], r["product"], r["earlier_gap"], r["later_gap"]): r
                      for r in repairs}
    check(len(repairs_by_key) == len(repairs) == 792, "quarterly repair keys")
    totals = {h: Counter() for h in horizons}
    recovered = Counter()
    for row in cases:
        if row["gaps"] == "1":
            continue
        check(row["gaps"] == "2", "unexpected experiment")
        year, label, h = row["year"], row["product"], int(row["horizon"])
        early, late = row["deleted"].split("|")
        i, j = int(early[-2:]), int(late[-2:])
        key = ((year, label), h, (i, j))
        check(key in expected, ("duplicate or unexpected key", key))
        expected.remove(key)
        source = {m: f"{int(year)-1}-{m:02}" for m in (i, j)}
        check((early, late) == (source[i], source[j]), key)
        first, restored, pending, links = calendar(h, i, j)
        check(row["disclosed"] == "|".join(source[m] for m in sorted(first)), key)
        exact = int(len(first) == 2)
        fields = dict(first_exact=exact, first_hits=len(first), first_extra=0,
                      map_exact=1, map_hits=2, map_extra=0, calendar_exact=1,
                      calendar_hits=2, calendar_extra=0, pending=pending, links=links,
                      same_output=1, scored=6*h-pending)
        for k, value in fields.items():
            check(int(row[k]) == value, (key, k))
        totals[h].update({k: int(row[k]) for k in fields})
        if h == 3:
            check(int(row["first_left"]) == (0 if exact else 3) and row["map_left"] == "0", key)
            r = repairs_by_key.pop((year, label, early, late))
            check(r["restored_targets"] == "|".join(f"{year}-{t:02}" for t in restored), key)
            check(int(r["restored_if_later"]) == len(restored) == 2*pending-links, key)
            check(r["restored_if_earlier"] == "0" and int(r["original_exact"]) == exact, key)
            check((r["pending"], r["links"]) == (row["pending"], row["links"]), key)
            check(bool(restored) == bool(exact), ("overlap", key))
            recovered[len(restored)] += 1
    check(not expected and not repairs_by_key, "missing cases")
    check(recovered == {0: 540, 1: 132, 2: 120}, recovered)
    check(sum(k*v for k, v in recovered.items()) == 372, "quarterly recovery")
    rows = []
    for h in horizons:
        counts = totals[h]
        observed, expanded = counts["first_exact"], counts["map_exact"]
        n = len(groups) * len(PAIRS)
        check(observed == predicted(h)*len(groups), ("prediction", h))
        record, = [r for r in summary if r["gaps"] == "2" and int(r["horizon"]) == h]
        check(int(record["trials"]) == n and all(int(record[k]) == v for k, v in counts.items()),
              ("summary", h))
        rows.append(dict(horizon=h, pairs_per_group=len(PAIRS), groups=len(groups), cases=n,
                         predicted_per_group=predicted(h), predicted_total=predicted(h)*len(groups),
                         observed_total=observed, expanded_total=expanded,
                         calendar_total=counts["calendar_exact"], additional=expanded-observed,
                         gain_pp=f"{100*(expanded-observed)/n:.2f}"))
    return rows


def export(path, repairs_path):
    folder = ROOT / "evidence_phase5"
    manifest = json.loads((folder / "manifest.json").read_bytes())
    plan = json.loads((ROOT / "configs/phase5.json").read_bytes())
    check((plan["history"], plan["windows"], plan["main_months"], plan["target_years"])
          == (12, [1, 3, 6, 12], 3, [2023, 2025]), "study design")

    def verified(file, digest):
        data = file.read_bytes()
        check(hashlib.sha256(data).hexdigest() == digest, file.name)
        return read_csv(data)

    labels = {r["product"] for r in verified(ROOT / "evidence_phase2/panel.csv", plan["panel_sha256"])}
    rows = calculate(verified(folder / "cases.csv", manifest["cases.csv"]),
                     read_csv(repairs_path.read_bytes()),
                     verified(folder / "comparison.csv", manifest["comparison.csv"]), labels)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "results/phase5_supplement/window_proof.csv")
    parser.add_argument("--repairs", type=Path, default=ROOT / "docs/phase5_report/single_repair.csv")
    args = parser.parse_args()
    for item in export(args.output, args.repairs):
        print(item["horizon"], item["predicted_total"], item["observed_total"], item["expanded_total"])
