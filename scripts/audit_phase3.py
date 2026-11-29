"""Audit saved phase-three results without fitting models or changing any files."""
import argparse
import csv
import hashlib
import json
import math
import random
import statistics
from collections import defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OLD = ROOT / "evidence_phase2"
METHODS = ("mad", "seasonal", "iforest")
GROUPS = {"validation": (*METHODS, "mad6"), "test": METHODS}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def read_csv(directory, name):
    with (directory / (name + ".csv")).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def index(rows, fields):
    result = {}
    for row in rows:
        key = tuple(row[field] for field in fields)
        check(key not in result, f"Duplicate key: {key}")
        result[key] = row
    return result


def flag(text):
    check(text in ("True", "False"), f"Unexpected boolean: {text!r}")
    return text == "True"


def same_number(actual, expected):
    if expected is None:
        return actual in (None, "")
    return math.isclose(float(actual), expected, rel_tol=1e-12, abs_tol=1e-12)


def audit_aggregates(trials, export, fields):
    groups = defaultdict(list)
    for row in trials:
        groups[tuple(row[field] for field in fields)].append(row)
    report = index(export, fields)
    check(groups.keys() == report.keys(), f"Summary group keys differ: {fields}")
    for key, group in groups.items():
        n = len(group)
        by_seed = defaultdict(list)
        hits = new = already = retained = 0
        for row in group:
            hit, baseline = flag(row["hit"]), flag(row["baseline_selected"])
            by_seed[row["seed"]].append(hit)
            hits += hit
            new += hit and not baseline
            already += baseline
            retained += baseline and hit
        seed_rates = [sum(outcomes)/len(outcomes) for outcomes in by_seed.values()]
        expected = dict(trials=n, hits=hits, rate=hits/n, already_selected=already,
                        newly_selected=new, rescue_rate=new/(n-already) if n>already else None,
                        seed_min=min(seed_rates), seed_max=max(seed_rates),
                        seed_sd=statistics.stdev(seed_rates) if len(seed_rates)>1 else 0)
        check(hits == retained + new, f"Hit decomposition differs: {key}")
        for field, value in expected.items():
            check(same_number(report[key][field], value), f"Incorrect {field} for {key}")
    return report


def audit_rankings(scores, panel, budgets, real, errors):
    ranked = index(scores, ("split", "model", "month", "product"))
    selected = {}
    real_keys = index(real, ("split", "model", "month", "product"))
    for split, methods in GROUPS.items():
        cells = {(r["month"],r["product"]): r for r in panel if r["split"] == split}
        check(len(cells) == {"validation":144, "test":72}[split], f"Wrong {split} panel size")
        for model in methods:
            ordered = sorted(cells, key=lambda x: (-float(ranked[(split,model,*x)]["score"]), *x))
            for rank, cell in enumerate(ordered, 1):
                key = (split,model,*cell)
                row = ranked[key]
                score = float(row["score"])
                keep = score > 0 and rank <= budgets[split]
                check(math.isfinite(score) and score >= 0, f"Invalid score for {key}")
                check(row["count"] == cells[cell]["count"], f"Count differs from panel: {key}")
                check(int(row["rank"]) == rank and flag(row["selected"]) == keep, f"Wrong rank: {key}")
                if keep:
                    selected[key] = row
            check(sum(k[:2] == (split,model) for k in selected) == budgets[split], f"Wrong budget: {model}")
    check(len(ranked) == 144 * 4 + 72 * 3, "Unexpected number of model scores")
    check(real_keys == selected, "Exported candidate rows disagree with scores")
    disagreements = index(errors, ("split","month","product"))
    union = {(s,m,p) for s,model,m,p in selected if model in METHODS}
    check(disagreements.keys() == union, "Error table omits or adds candidate cells")
    for (s,m,p), row in disagreements.items():
        voters = [model for model in METHODS if (s,model,m,p) in selected]
        check(row["selected_by"].split("+") == voters and int(row["methods_selected"]) == len(voters),
              f"Invalid model agreement for {(s,m,p)}")
        for model in METHODS:
            check(row[model+"_rank"] == ranked[s,model,m,p]["rank"], f"Wrong agreement rank: {(s,m,p)}")
    return ranked, selected


def audit_pairing(trials, ranked, selected, panel, cfg):
    by_key = index(trials, ("split","model","seed","trial","fraction"))
    expected = 0
    for split, methods in GROUPS.items():
        possible = sorted((r["month"],r["product"]) for r in panel if r["split"] == split)
        # An injection changes only one product series. These unaffected positive
        # scores guarantee a full selection budget for the altered ranking.
        for model in methods:
            for excluded in {p for _, p in possible}:
                positive_elsewhere = sum(float(ranked[split,model,m,p]["score"]) > 0
                                         for m,p in possible if p != excluded)
                check(positive_elsewhere >= cfg["budgets"][split],
                      f"Cannot verify a full positive budget for {split}, {model}, {excluded}")
        for seed in cfg["seeds"]:
            plan = random.Random(seed).sample(possible, cfg["positions_per_seed"])
            for trial, (m,p) in enumerate(plan):
                for fraction in cfg["growth"]:
                    for model in methods:
                        key = (split,model,str(seed),str(trial),str(float(fraction)))
                        row = by_key[key]
                        clean_key = (split,model,m,p)
                        original = int(ranked[clean_key]["count"])
                        expected += 1
                        check((row["month"],row["product"]) == (m,p), f"Unpaired injection {key}")
                        check(int(row["original"]) == original and int(row["added"]) == max(1, math.ceil(original*fraction)),
                              f"Wrong injection magnitude: {key}")
                        check(flag(row["baseline_selected"]) == (clean_key in selected), f"Wrong clean selection: {key}")
                        rank = int(row["rank"])
                        check(1 <= rank <= len(possible), f"Invalid post-injection rank: {key}")
                        check(flag(row["hit"]) == (rank <= cfg["budgets"][split]), f"Hit disagrees with rank: {key}")
    check(expected == len(trials) == 5600, "Missing or extra per-model trial rows")


def audit_old_baseline(ranked, selected, trials, summary):
    old_top = read_csv(OLD, "top20")
    for rank, row in enumerate(old_top, 1):
        key = ("validation","mad",row["month"],row["product"])
        check(key in selected and int(selected[key]["rank"]) == rank, f"Historical Top20 differs: {key}")
    check(len(old_top) == 20, "Unexpected phase-two Top20 length")
    for row in read_csv(OLD, "validation_scores"):
        current = ranked["validation","mad",row["month"],row["product"]]
        for field in ("count","score","baseline"):
            check(same_number(current[field],float(row[field])), f"Historical clean {field} differs")
    old_trials = index(read_csv(OLD,"injection_trials"), ("seed","trial","fraction"))
    new_trials = index([r for r in trials if r["split"]=="validation" and r["model"]=="mad"],
                       ("seed","trial","fraction"))
    check(old_trials.keys() == new_trials.keys() and len(old_trials) == 800, "Historical trial keys differ")
    for key, row in old_trials.items():
        check(all(v == new_trials[key][k] for k,v in row.items()), f"Historical trial differs: {key}")
    for row in read_csv(OLD,"injection_summary"):
        current = summary["validation","mad",row["fraction"]]
        for field in ("hits","trials","rate","already_selected","newly_selected"):
            check(same_number(current[field],float(row[field])), f"Historical summary differs: {field}")


def audit_cases_and_windows(panel, ranked, cases, trials, cfg):
    months = sorted({r["month"] for r in panel})
    counts = {(r["month"],r["product"]): int(r["count"]) for r in panel}
    positions = {m: i for i,m in enumerate(months)}
    validation = [(r["month"],r["product"]) for r in panel if r["split"] == "validation"]

    def raw_mad(window, cell, override=None):
        m,p = cell
        i = positions[m]
        history = [override[1] if override and (n,p)==override[0] else counts[n,p]
                   for n in months[i-window:i]]
        median = statistics.median(history)
        current = override[1] if override and cell==override[0] else counts[cell]
        scale = max(1, 1.4826*statistics.median(abs(v-median) for v in history))
        return median, max(0,(current-median)/scale)

    for method, window in (("mad",12),("mad6",6)):
        for cell in validation:
            row = ranked[("validation",method,*cell)]
            baseline, score = raw_mad(window, cell)
            check(same_number(row["baseline"],baseline) and same_number(row["score"],score),
                  f"Independent {window}-month window differs: {cell}")

    key = cfg["case_month"],cfg["case_product"]
    check(key in validation and counts[key] == 946, "Missing 946-record case")
    related = defaultdict(list)
    for t in trials:
        if t["split"] == "validation" and (t["month"],t["product"]) == key:
            related[t["model"], float(t["fraction"])].append(t)
    records = {(r["model"],float(r["fraction"])):r for r in cases}
    check(len(cases) == len(records) == 9, "Expected three case scenarios per method")
    for fraction, value in [(0,946),(.25,1183),(.5,1419)]:
        order = sorted(validation, key=lambda cell: (-raw_mad(12,cell,(key,value))[1], *cell))
        row = records["mad",fraction]
        check(int(row["rank"]) == order.index(key)+1 and same_number(row["score"],raw_mad(12,key,(key,value))[1]),
              f"Independent MAD case differs: {fraction}")
        for model in METHODS:
            row = records[model,fraction]
            check((row["month"],row["product"]) == key and int(row["original"]) == 946 and int(row["observed"]) == value,
                  f"Incorrect case count: {model}, {fraction}")
            if fraction:
                repeated = related[model,fraction]
                check(repeated and all(t["rank"]==row["rank"] and t["hit"]==row["selected"] for t in repeated),
                      f"Case disagrees with paired trials: {model}, {fraction}")
            else:
                clean = ranked[("validation",model,*key)]
                check(all(row[k]==clean[k] for k in ("rank","selected","score")), f"Wrong observed case: {model}")


def audit(directory):
    cfg = read_json(ROOT/"configs/phase3.json")
    check(cfg["budgets"] == {"validation":20,"test":10} and cfg["seeds"] == list(range(10))
          and cfg["growth"] == [.25,.5,1.,2.] and cfg["positions_per_seed"] == 20, "Different protocol")
    check(cfg["mad_window"] == 12 and cfg["sensitivity_window"] == 6, "Different sensitivity settings")
    metrics = read_json(directory/"metrics.json")
    decision = read_json(directory/"decision.json")
    check(digest(directory/"decision.json") == metrics["decision_sha256"], "Model lock digest differs")
    for key, path in {"panel_sha256":OLD/"panel.csv","protocol_sha256":ROOT/"configs/phase3.json",
                      "phase2_config_sha256":ROOT/"configs/phase2.json",
                      "models_sha256":ROOT/"complaints_analyzer/phase3_models.py",
                      "pipeline_sha256":ROOT/"complaints_analyzer/phase3.py"}.items():
        check(metrics[key] == decision[key] == digest(path), f"Input digest differs: {path}")
    manifest = directory/"manifest.json"
    if manifest.exists():
        entries = read_json(manifest)
        for name, sha in entries.items():
            check(Path(name).name == name and digest(directory/name)==sha, f"Invalid artifact digest: {name}")
    panel = read_csv(OLD,"panel")
    ranked, selected = audit_rankings(read_csv(directory,"scores"), panel, cfg["budgets"],
                                      read_csv(directory,"real_candidates"), read_csv(directory,"errors"))
    trials = read_csv(directory,"trials")
    audit_pairing(trials, ranked, selected, panel, cfg)
    summary = audit_aggregates(trials, read_csv(directory,"summary"), ("split","model","fraction"))
    check(all(int(r["trials"]) == 200 for r in summary.values()), "Each amplitude needs 200 trials")
    audit_aggregates(trials, read_csv(directory,"per_product"), ("split","model","fraction","product"))
    audit_old_baseline(ranked, selected, trials, summary)
    audit_cases_and_windows(panel, ranked, read_csv(directory,"cases"), trials, cfg)
    primary = cfg["primary_growth"]
    rates = {m:float(summary["validation",m,str(primary)]["rate"]) for m in METHODS}
    eligible = [m for m in cfg["simplicity_order"] if max(rates.values())-rates[m] <= cfg["tolerance"]+1e-12]
    check(decision["primary_growth"] == primary and decision["tolerance"] == cfg["tolerance"]
          and decision["simplicity_order"] == cfg["simplicity_order"], "Decision settings differ")
    check(decision["selection_split"] == "validation" and decision["eligible"] == eligible
          and eligible[0] == metrics["selected"] == decision["selected"]
          and rates == decision["validation_rates"], "Frozen model choice cannot be reproduced")
    timing = index(read_csv(directory, "timing"), ("split","model"))
    check(timing.keys() == {(s,m) for s in GROUPS for m in METHODS}, "Missing method timings")
    for (s,m), row in timing.items():
        check(int(row["repeats"]) == cfg["timing_repeats"] and int(row["candidates"]) == metrics["candidates"][s]
              and float(row["median_ms"]) > 0, f"Invalid inference timing: {s}, {m}")
    print(f"Audit OK: {len(ranked)} scores; 5,600 paired model trials; 200 per method/amplitude/split.")
    print("Phase-two MAD: all 144 scores, 20 selections and 800 individual injections agree.")
    print("Per-product summaries and seed SDs, 6/12-month windows and all nine case rows agree.")
    print(f"Selected by validation: {eligible[0]}. Artifact manifest: {'verified' if manifest.exists() else 'absent'}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", type=Path, default=ROOT/"evidence_phase3")
    audit(parser.parse_args().dir)
