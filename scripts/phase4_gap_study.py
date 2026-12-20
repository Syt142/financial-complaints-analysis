"""Remove one pre-validation observation at a time. Never edit the source panel."""
from io import StringIO
import csv
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from complaints_analyzer.phase2 import write_csv
from complaints_analyzer.phase4 import analyze_csv
from scripts.evaluate_phase4 import PERIODS, check, frozen_rows


def run_panel(records):
    buffer = StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=records[0].keys())
    writer.writeheader()
    writer.writerows(records)
    result = analyze_csv(buffer.getvalue().encode("utf-8"), *PERIODS["validation"])
    scores = {(r["product"], r["month"]): r["score"] for r in result["rows"]}
    selected = {(r["product"], r["month"]) for r in result["rows"] if r["selected"]}
    return scores, selected


def study(destination):
    records = frozen_rows(2, "panel.csv")
    full, top = run_panel(records)
    trials = []
    for index, row in enumerate(records):
        if not row["month"].startswith("2022-"):
            continue
        missing = records[:index] + records[index + 1:]
        zero = records.copy()
        zero[index] = dict(row, count="0")
        guarded, guarded_top = run_panel(missing)
        imputed, zero_top = run_panel(zero)
        month = int(row["month"][-2:])
        affected = {(row["product"], f"2023-{i:02d}") for i in range(1, month + 1)}
        check(full.keys() - guarded.keys() == affected, "Gap leaked outside its history window")
        check(all(full[k] == guarded[k] == imputed[k] for k in guarded), "Unexpected score change")
        check(len(top) == len(zero_top) == len(guarded_top) == 20, "Budget mismatch")
        trials.append(dict(
            product=row["product"], gap=row["month"], original=int(row["count"]),
            abstained=len(affected), original_top_affected=len(affected & top),
            guarded_replacements=len(top - guarded_top), zero_replacements=len(top - zero_top),
            zero_changed_scores=sum(imputed[k] != full[k] for k in affected),
            max_abs_score_change=max(abs(imputed[k] - full[k]) for k in affected),
        ))
    check(len(trials) == 72 and sum(t["abstained"] for t in trials) == 468, "Incomplete gap grid")
    write_csv(destination, trials)
    print("Gap study: 72 removals, 468 affected windows.")
    for field in ("guarded_replacements", "zero_replacements", "zero_changed_scores"):
        print(field, "total", sum(t[field] for t in trials), "runs affected",
              sum(t[field] > 0 for t in trials))


if __name__ == "__main__":
    study(Path(sys.argv[1]))
