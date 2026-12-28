"""Prepare an optional offline crossover pilot or re-score one voluntarily saved response."""
import argparse
import hashlib
import json
from pathlib import Path
from statistics import median
import sys
import webbrowser

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from complaints_analyzer.phase4 import analyze_csv
from complaints_analyzer.phase5 import analyze_with_impact
from scripts.phase4_independent import encode, frozen, parse, require, serial, stamp

# The first 12 positions are history. Positions 12 to 14 are the three review months.
# Pair mates use different years and source positions but the same obstruction pattern.
PAIRS = (
    ("Mortgage", "房贷", ({5: "missing"}, {8: "missing"})),
    ("Debt collection", "债务催收", ({3: "missing", 7: "missing"}, {6: "missing", 10: "missing"})),
    ("Student loan", "学生贷款", ({9: "incomplete"}, {4: "incomplete"})),
    ("Vehicle loan or lease", "车辆贷款或租赁",
     ({4: "missing", 13: "incomplete"}, {8: "missing", 13: "incomplete"})),
)
ORDERS = {"A": "01101001", "B": "10010110"}
ASSETS = ROOT / "scripts/phase5_pilot_assets"
DESTINATION = ROOT / "results/phase5_pilot/index.html"


def build_cases():
    counts = {(row["product"], row["month"]): int(row["count"]) for row in parse(frozen("panel.csv"))}
    cases = []
    for variant, first in enumerate(("2022-01", "2024-01")):
        dates = [stamp(serial(first) + i) for i in range(15)]
        for product, label, pair in PAIRS:
            damaged = pair[variant]
            truth = {dates[i]: kind for i, kind in damaged.items()}
            raw, calendar = [], []
            for i, month in enumerate(dates):
                missing = damaged.get(i) == "missing"
                count = None if missing else counts[product, month]
                closed = damaged.get(i) != "incomplete"
                calendar.append(dict(month=month, count=count, complete=None if missing else int(closed)))
                if not missing:
                    raw.append(dict(month=month, product=product, count=count, complete=int(closed)))
            args = (encode(raw), dates[12], dates[14], 1, [product])
            before, after = analyze_csv(*args), analyze_with_impact(*args)
            impact = after.pop("impact")
            require(before == after and not impact["unresolved"], "Pilot conditions differ outside explanations")
            require({r["month"]: r["code"] for r in impact["sources"]} == truth, "Incorrect source mapping")
            require(len(before["skipped"]) == 3, "Each case must have the same three pending targets")
            cases.append(dict(label=label, calendar=calendar, pending=before["skipped"],
                              sources=impact["sources"], answer=sorted(truth)))
    return cases


def fingerprint(cases):
    data = json.dumps([cases, ORDERS], sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(data.encode()).hexdigest()


def render(cases):
    template = (ASSETS / "pilot.html").read_text(encoding="utf-8")
    # Reuse the existing workbench's type, buttons, colour palette and header, offline.
    styles = (ROOT / "complaints_analyzer/phase4_web/style.css").read_text(encoding="utf-8")
    bank = dict(cases=cases, orders=ORDERS, digest=fingerprint(cases))
    payload = json.dumps(bank, ensure_ascii=False).replace("<", "\\u003c")
    return template.replace("/* WORKBENCH */", styles).replace("/* CASES */", payload)


def summarize(cases, saved):
    """Rebuild the condition and answer key locally, without trusting client scores."""
    require(isinstance(saved, dict) and saved.get("digest") == fingerprint(cases), "Unknown question set")
    sequence = saved.get("sequence")
    require(isinstance(sequence, str) and sequence in ORDERS, "Unknown sequence")
    answers = saved.get("answers")
    require(isinstance(answers, list) and len(answers) == len(cases), "Incomplete session")
    groups = {"original": [], "impact": []}
    for i, (entry, case) in enumerate(zip(answers, cases)):
        require(isinstance(entry, dict) and entry.get("trial") == i + 1, "Incorrect question order")
        selected, elapsed, interrupted = (entry.get(k) for k in ("selected", "elapsed_ms", "interrupted"))
        require(type(elapsed) is int and elapsed >= 0 and type(interrupted) is bool, "Invalid timing")
        valid = {item["month"] for item in case["calendar"]}
        require(isinstance(selected, list) and all(isinstance(m, str) and m in valid for m in selected)
                and len(selected) == len(set(selected)), "Invalid month selection")
        expected, observed = set(case["answer"]), set(selected)
        arm = "impact" if ORDERS[sequence][i] == "1" else "original"
        groups[arm].append(dict(trial=i + 1, missed=sorted(expected-observed), extra=sorted(observed-expected),
                                correct=expected == observed, elapsed_ms=elapsed, interrupted=interrupted))
    report = {}
    for arm, rows in groups.items():
        times = [row["elapsed_ms"] for row in rows if not row["interrupted"]]
        report[arm] = dict(missed=sum(len(r["missed"]) for r in rows), extra=sum(len(r["extra"]) for r in rows),
                           correct=sum(r["correct"] for r in rows), timed=len(times),
                           median_ms=median(times) if times else None, trials=rows)
    return report


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--no-open", action="store_true", help="Prepare the page without opening a browser")
    cli.add_argument("--check", type=Path, help="Re-score one saved pilot JSON, without opening a browser")
    args = cli.parse_args()
    cases = build_cases()
    if args.check:
        result = summarize(cases, json.loads(args.check.read_text(encoding="utf-8-sig")))
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    DESTINATION.parent.mkdir(exist_ok=True, parents=True)
    DESTINATION.write_text(render(cases), encoding="utf-8")
    print("Pilot ready. No responses recorded. Open", DESTINATION.relative_to(ROOT))
    if not args.no_open:
        webbrowser.open(DESTINATION.as_uri())


if __name__ == "__main__":
    main()
