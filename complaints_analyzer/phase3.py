"""Paired retrospective comparison; lock the validation decision before scoring 2025."""
import argparse
import csv
import hashlib
import json
import math
import platform
import random
import statistics
import time
from collections import defaultdict
from pathlib import Path

from .phase2 import ROOT, months, split_of, write_csv
from .phase3_models import prepare_scorer

MODELS = ("mad", "seasonal", "iforest")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save_json(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def load_panel(panel_path, cfg, protocol):
    if digest(panel_path) != protocol["panel_sha256"]:
        raise ValueError("The input differs from the phase-two submission panel")
    counts = {}
    with panel_path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            key = row["month"], row["product"]
            value = int(row["count"])
            if key in counts or value < 0 or row["split"] != split_of(key[0], cfg):
                raise ValueError(f"Invalid panel entry: {key}")
            counts[key] = value
    expected = {(m,p) for m in months(cfg["panel_start"], cfg["panel_end"]) for p in cfg["products"]}
    if set(counts) != expected:
        raise ValueError("Panel does not match the frozen calendar and product set")
    return counts


def ranked_rows(rows, budget):
    ordered = sorted(rows, key=lambda r: (-r["score"], r["month"], r["product"]))
    return {(r["month"], r["product"]): dict(r, rank=i, selected=i <= budget and r["score"] > 0)
            for i, r in enumerate(ordered, 1)}


def score_methods(scorer, timeline, split, protocol, override=None):
    values = scorer.score(timeline, override=override, models=MODELS, window=protocol["mad_window"])
    if split == "validation":
        values["mad6"] = scorer.score(timeline, override=override, models=("mad",),
                                      window=protocol["sensitivity_window"])["mad"]
    return {model: ranked_rows(rows, protocol["budgets"][split]) for model,rows in values.items()}


def position_plan(keys, seeds, size):
    positions = sorted(keys)
    for seed in seeds:
        for trial, key in enumerate(random.Random(seed).sample(positions, size)):
            yield seed, trial, key


def summarize(trials, groups):
    buckets = defaultdict(list)
    for row in trials:
        buckets[tuple(row[field] for field in groups)].append(row)
    results = []
    for key, rows in sorted(buckets.items()):
        hits = sum(r["hit"] for r in rows)
        already = sum(r["baseline_selected"] for r in rows)
        new = sum(r["hit"] and not r["baseline_selected"] for r in rows)
        by_seed = defaultdict(list)
        for r in rows:
            by_seed[r["seed"]].append(r["hit"])
        rates = [statistics.mean(x) for x in by_seed.values()]
        results.append(dict(zip(groups, key), hits=hits, trials=len(rows), rate=hits/len(rows),
                            already_selected=already, newly_selected=new,
                            rescue_rate=new/(len(rows)-already) if len(rows)>already else None,
                            seed_min=min(rates), seed_max=max(rates),
                            seed_sd=statistics.stdev(rates) if len(rates)>1 else 0))
    return results


def select_model(summary, protocol):
    rates = {r["model"]: r["rate"] for r in summary if r["split"] == "validation"
             and r["fraction"] == protocol["primary_growth"] and r["model"] in MODELS}
    if set(rates) != set(MODELS):
        raise ValueError("Selection requires complete validation results for all three models")
    best = max(rates.values())
    eligible = [m for m in protocol["simplicity_order"] if best-rates[m] <= protocol["tolerance"]+1e-12]
    return {"selected": eligible[0], "validation_rates": rates, "eligible": eligible,
            "primary_growth": protocol["primary_growth"], "tolerance": protocol["tolerance"],
            "simplicity_order": protocol["simplicity_order"], "selection_split": "validation"}


def evaluate_split(split, timeline, counts, scorer, protocol, tables):
    clean = score_methods(scorer, timeline, split, protocol)
    keys = list(clean["mad"])
    budget = protocol["budgets"][split]
    for model, rows in clean.items():
        for (month, product), row in rows.items():
            tables["scores"].append({k: row[k] for k in ("month","product","count","score","baseline","rank","selected")}
                                    | {"split":split, "model":model})
    for model in MODELS:
        durations = []
        for _ in range(protocol["timing_repeats"]):
            scorer.clear_score_cache()
            start = time.perf_counter()
            ranked_rows(scorer.score(timeline, models=(model,), window=protocol["mad_window"])[model], budget)
            durations.append(1000*(time.perf_counter()-start))
        tables["timing"].append(dict(split=split, model=model, median_ms=statistics.median(durations),
                                     repeats=len(durations), candidates=len(keys)))
    for seed, trial, (month, product) in position_plan(keys, protocol["seeds"], protocol["positions_per_seed"]):
        original = counts[month, product]
        for fraction in protocol["growth"]:
            added = max(1, math.ceil(original * fraction))
            rankings = score_methods(scorer, timeline, split, protocol, (month, product, original+added))
            for model, ranking in rankings.items():
                before, after = clean[model][month,product], ranking[month,product]
                tables["trials"].append(dict(split=split, model=model, seed=seed, trial=trial, month=month,
                                             product=product, fraction=fraction, original=original, added=added,
                                             baseline_selected=before["selected"], hit=after["selected"],
                                             rank=after["rank"]))
    if split == "validation":
        key = protocol["case_month"], protocol["case_product"]
        for fraction in [0, *protocol["growth"][:2]]:
            observed = counts[key] + (max(1, math.ceil(counts[key]*fraction)) if fraction else 0)
            rows = score_methods(scorer, timeline, split, protocol, (*key, observed)) if fraction else clean
            for model in MODELS:
                row = rows[model][key]
                tables["cases"].append(dict(split=split, month=key[0], product=key[1], fraction=fraction,
                                            model=model, original=counts[key], observed=observed, rank=row["rank"],
                                            score=row["score"], selected=row["selected"]))
    return summarize([t for t in tables["trials"] if t["split"] == split], ("split","model","fraction"))


def error_rows(scores):
    grouped = defaultdict(dict)
    for r in scores:
        if r["model"] in MODELS:
            grouped[r["split"],r["month"],r["product"]][r["model"]] = r
    result = []
    for (split, month, product), models in sorted(grouped.items()):
        selected = [m for m in MODELS if models[m]["selected"]]
        if selected:
            row = {"split":split, "month":month, "product":product, "count":models["mad"]["count"],
                   "methods_selected":len(selected), "selected_by":"+".join(selected)}
            row.update({f"{m}_rank":models[m]["rank"] for m in MODELS})
            result.append(row)
    return result


def run(out, protocol_path):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        raise ValueError("Use an empty output directory to keep runs separate")
    config_path = ROOT / "configs/phase2.json"
    panel = ROOT / "evidence_phase2/panel.csv"
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    protocol = json.loads(protocol_path.read_text(encoding="utf-8"))
    if set(protocol["simplicity_order"]) != set(MODELS) or len(protocol["simplicity_order"]) != len(MODELS):
        raise ValueError("Each main method must appear once in the selection rule")
    counts = load_panel(panel, cfg, protocol)
    months_by_split = {s: [m for m in months(cfg["panel_start"], cfg["panel_end"]) if split_of(m,cfg)==s]
                       for s in ("validation","test")}
    inputs = {"panel_sha256":digest(panel), "protocol_sha256":digest(protocol_path),
              "phase2_config_sha256":digest(config_path), "models_sha256":digest(Path(__file__).with_name("phase3_models.py")),
              "pipeline_sha256":digest(Path(__file__))}
    start = time.perf_counter()
    scorer = prepare_scorer(counts, cfg, seed=protocol["forest_seed"])
    tables = {k:[] for k in ("scores","trials","cases","timing")}
    summary = evaluate_split("validation", months_by_split["validation"], counts, scorer, protocol, tables)
    decision_path = out/"decision.json"
    decision = select_model(summary, protocol) | inputs
    save_json(decision_path, decision)
    lock_digest = digest(decision_path)
    print(f"Validation decision saved before holdout: {decision['selected']}; lock {lock_digest}", flush=True)
    locked = json.loads(decision_path.read_text(encoding="utf-8"))
    summary.extend(evaluate_split("test", months_by_split["test"], counts, scorer, protocol, tables))
    if digest(decision_path) != lock_digest or locked != decision:
        raise ValueError("The model-selection record changed during holdout evaluation")
    tables["summary"] = summary
    tables["per_product"] = summarize(tables["trials"], ("split","model","fraction","product"))
    tables["real_candidates"] = [r for r in tables["scores"] if r["selected"]]
    tables["errors"] = error_rows(tables["scores"])
    for name, rows in tables.items():
        write_csv(out/(name+".csv"), rows)
    metrics = dict(inputs, selected=locked["selected"], decision_sha256=lock_digest,
                   forest_fit_seconds=scorer.fit_seconds, forest_train_rows=scorer.training_rows,
                   forest_trees=scorer.trees, forest_sample_size=scorer.sample_size, forest_max_depth=scorer.max_depth,
                   budgets=protocol["budgets"], candidates={s:len(m)*len(cfg["products"]) for s,m in months_by_split.items()},
                   python=platform.python_version(), platform=platform.platform(), elapsed_seconds=time.perf_counter()-start)
    save_json(out/"metrics.json", metrics)
    print("Completed both splits. Classifier and parameter selection used validation only.", flush=True)
    return metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--outdir", type=Path, default=ROOT/"results/phase3")
    parser.add_argument("--config", type=Path, default=ROOT/"configs/phase3.json")
    args = parser.parse_args()
    run(args.outdir, args.config)


if __name__ == "__main__":
    main()
