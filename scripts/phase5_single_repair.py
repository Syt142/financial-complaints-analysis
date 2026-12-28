"""Reconstruct single repairs from the frozen 792 cases and check against actual scoring.

This is a supplementary analysis. It does not modify the original study or timing data.
"""
from collections import Counter
from functools import lru_cache
from hashlib import sha256
from itertools import combinations
from pathlib import Path
import argparse
import csv
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from complaints_analyzer.phase4 import analyze_csv
from complaints_analyzer.phase5 import analyze_with_impact
from scripts.phase4_independent import frozen, key, parse, require
from scripts.phase5_study import trial_input


def calculate():
    folder = ROOT / "evidence_phase5"
    digest = json.loads((folder / "manifest.json").read_bytes())["cases.csv"]
    data = (folder / "cases.csv").read_bytes()
    require(sha256(data).hexdigest() == digest, "cases.csv changed")
    cases = [r for r in parse(data) if r["gaps"] == "2" and r["horizon"] == "3"]
    panel = parse(frozen("panel.csv"))
    roster = sorted({r["product"] for r in panel})
    plan = json.loads((ROOT / "configs/phase5.json").read_bytes())
    require(plan["main_months"] == 3 and plan["history"] == 12, "Study windows changed")
    domain = {(year, product, i, j) for year in plan["target_years"] for product in roster
              for i, j in combinations(range(1, 13), 2)}
    require(len(domain) == len(cases) == 792, "Unexpected coverage")

    def scope(year):
        return f"{year}-01", f"{year}-03", plan["budget"], roster

    @lru_cache(maxsize=None)
    def still_pending(year, product, remaining):
        # Restoring either of two original rows leaves just one missing source.
        raw = trial_input(panel, {(product, remaining)})
        result = analyze_csv(raw, *scope(year))
        return frozenset(map(key, result["skipped"]))

    items = []
    for r in cases:
        year, product = int(r["year"]), r["product"]
        early, late = r["deleted"].split("|")
        i, j = int(early[-2:]), int(late[-2:])
        require([early, late] == [f"{year-1}-{m:02}" for m in (i, j)], "Wrong source period")
        domain.remove((year, product, i, j))
        raw = trial_input(panel, {(product, early), (product, late)})
        result = analyze_with_impact(raw, *scope(year))
        pending = set(map(key, result["skipped"]))
        impact = result["impact"]
        require(len(pending) == int(r["pending"]) and impact["links"] == int(r["links"]),
                "Pending or link total changed")
        expected = {(product, f"{year}-{t:02}") for t in (1, 2, 3) if i < t <= j}
        sole = 2 * int(r["pending"]) - int(r["links"])
        require(sole == len(expected), "Calendar and dependency totals disagree")
        reported = {s["month"]: {(s["product"], t) for t in s["alone"]} for s in impact["sources"]}
        require(set(reported) == {early, late} and not impact["unresolved"], "Unknown source")
        for repaired, remaining in ((early, late), (late, early)):
            after = still_pending(year, product, remaining)
            require(after <= pending, "A repair created a new missing target")
            restored = pending - after
            require(restored == reported[repaired] == (expected if repaired == late else set()),
                    "Mismatch between the display, scoring and calendar")
        require(int(bool(expected)) == int(r["first_exact"]), "Recheck overlap with baseline")
        items.append(dict(year=year, product=product, earlier_gap=early, later_gap=late,
                          pending=r["pending"], links=r["links"], original_exact=r["first_exact"],
                          restored_if_earlier=0, restored_if_later=sole,
                          restored_targets="|".join(sorted(m for _, m in expected))))
    require(not domain and still_pending.cache_info().misses == 144, "Incomplete paired checks")
    totals = Counter(r["restored_if_later"] for r in items)
    require(totals == {0: 540, 1: 132, 2: 120}, "Unexpected repair distribution")
    return items


def export(path):
    items = calculate()
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("w", newline="", encoding="utf-8") as fp:
        writer = csv.DictWriter(fp, fieldnames=items[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(items)
    counts = Counter(r["restored_if_later"] for r in items)
    print(f"Cases: {len(items)}, two possible repairs per case, 144 distinct one-gap inputs.")
    print(f"0/1/2 targets restored: {counts[0]}/{counts[1]}/{counts[2]}. "
          f"Positive cases: {counts[1]+counts[2]}. Restored targets: {counts[1]+2*counts[2]}.")
    return items


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "results/phase5_supplement/single_repair.csv")
    export(parser.parse_args().output)
