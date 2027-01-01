"""Recheck top-20 membership and order after each zero imputation (Table 3)."""
import argparse
import csv
from fractions import Fraction
from math import isclose
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
MONTHS = [f"{year}-{m:02d}" for year in (2022, 2023, 2024) for m in range(1, 13)]


def read(name):
    with (ROOT / name).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def evaluate(counts, products):
    # Fraction inputs keep even-length medians and the MAD multiplier exact.
    scores = {}
    for product in products:
        series = [counts[m, product] for m in MONTHS]
        for t in range(12, 36):
            history = series[t-12:t]
            center = median(history)
            mad = median(abs(x - center) for x in history)
            scale = max(Fraction(1), Fraction("1.4826") * mad)
            scores[MONTHS[t], product] = max(Fraction(0), series[t] - center) / scale
    # The tuple key breaks score ties by month, then product.
    top = sorted((k for k in scores if scores[k] > 0), key=lambda k: (-scores[k], k))[:20]
    if len(top) != 20:
        raise ValueError("Insufficient positive scores for a 20-place comparison")
    return scores, top


def export(path: Path):
    panel = read("evidence_phase2/panel.csv")
    counts = {(r["month"], r["product"]): Fraction(int(r["count"])) for r in panel}
    products = sorted({p for m, p in counts})
    if len(counts) != len(panel) or len(panel) != 624 or len(products) != 6:
        raise ValueError("Unexpected phase 2 panel")
    base, top = evaluate(counts, products)
    gaps = read("evidence_phase4/gaps.csv")
    expected = {(m, p) for m in MONTHS[:12] for p in products}
    if len(gaps) != 72 or {(r["gap"], r["product"]) for r in gaps} != expected:
        raise ValueError("Expected one 2022 gap per month and product")

    rows = []
    for r in gaps:
        key = r["gap"], r["product"]
        scores, order = evaluate({**counts, key: Fraction(0)}, products)
        changes = [abs(scores[k] - base[k]) for k in base]
        changed = sum(x > 0 for x in changes)
        replacements = len(set(top) - set(order))
        if (counts[key] != int(r["original"]) or changed != int(r["zero_changed_scores"])
                or replacements != int(r["zero_replacements"])
                or not isclose(max(changes), float(r["max_abs_score_change"]),
                               abs_tol=1e-12, rel_tol=1e-12)):
            raise ValueError(f"Mismatch with phase 4 for {key}")
        # A changed order is counted separately only if both sets are identical.
        moved = [k for k in top if k in order and top.index(k) != order.index(k)]
        rows.append(dict(product=key[1], gap=key[0], zero_changed_scores=changed,
                         zero_replacements=replacements,
                         reordered_only=int(not replacements and bool(moved)),
                         rank_changes="|".join(f"{k[0]} {k[1]}: {top.index(k)+1}->{order.index(k)+1}"
                                               for k in moved)))
    same = [r for r in rows if not r["zero_replacements"] and r["zero_changed_scores"]]
    if (len(same), sum(r["reordered_only"] for r in same),
            sum(r["zero_changed_scores"] for r in same)) != (40, 19, 150):
        raise ValueError("Unexpected same-membership totals")
    example = next(r for r in same if r["product"] == "Checking or savings account"
                   and r["gap"] == "2022-01")
    if "2023-01 Checking or savings account: 2->4" not in example["rank_changes"].split("|"):
        raise ValueError("Checking account example failed")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=ROOT / "results/phase5_supplement/rank_check.csv")
    export(parser.parse_args().output)
    print("72 runs checked. Same top-20 members but changed scores: 40 runs "
          "(19 reordered, 21 in the original order).")
