"""Black-box study of missing products, separately from month-level declarations."""
import argparse
from contextlib import closing
from hashlib import sha256
from http.client import HTTPConnection
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from scripts.phase4_independent import (
    TEST, VALIDATION, encode, frozen, key, live_server, parse, reference, require, verify,
)


BASELINE = ROOT / "evidence_phase4/baseline/independent_scores.csv"
BASELINE_DIGEST = "7127ac23bfbe9cd665bb74451ca33e8f55160c633b74668f49422bfd7c34b2f7"
ROUTES = ("analyze", "export", "pending")
EXPORT_VALUES = ("rank", "product", "month", "count", "baseline", "mad", "scale", "score",
                 "group_id", "zero_mad", "history_start", "history_end")
STATUS_NOTES = {"unchecked": "产品覆盖未核对", "matched": "产品清单一致", "mismatch": "产品清单不一致"}


def requests(address, data, period, roster=None, status=200):
    params = dict(zip(("start", "end", "budget"), period))
    if roster is not None:
        params["expected"] = json.dumps(roster, ensure_ascii=False)
    replies = []
    for route in ROUTES:
        with closing(HTTPConnection(*address, timeout=10)) as client:
            client.request("POST", f"/api/{route}?{urlencode(params)}", data, {"Content-Type": "text/csv"})
            response = client.getresponse()
            body = response.read()
            require(response.status == status, f"Unexpected HTTP status on {route}: {response.status}")
            replies.append(json.loads(body) if route == "analyze" or status != 200 else parse(body))
    return replies


def collect(address, data, period, roster=None):
    """Compare requested scope and actual source to JSON and both exported CSVs."""
    records = parse(data)
    observed = sorted({r["product"] for r in records})
    declared = "complete" in records[0]
    flag = "declared" if declared else "undeclared"
    note = "已提供完整性标记" if declared else "完整性未声明"
    missing = sorted(set(roster or []) - set(observed))
    extra = sorted(set(observed) - set(roster)) if roster is not None else []
    status = "unchecked" if roster is None else ("mismatch" if missing or extra else "matched")
    report, selected, pending = requests(address, data, period, roster)
    coverage = report["coverage"]
    require(report["completeness"] == flag and coverage["status"] == status, "Batch status differs")
    for name, labels in (("missing", missing), ("unexpected", extra), ("observed", observed),
                         ("expected", sorted(roster or []))):
        require(sorted(coverage[name]) == labels, f"Incorrect product set: {name}")
    require(report["input_sha256"] == sha256(data).hexdigest(), "Unexpected input")
    require(re.fullmatch("[a-f0-9]{64}", report["scope_sha256"]), "Missing scope fingerprint")
    chosen = [r for r in report["rows"] if r["selected"]]
    require(len(chosen) == len(selected) == report["summary"]["selected"], "Selection count differs")
    require(len(report["skipped"]) == len(pending) == report["summary"]["skipped"], "Pending count differs")
    require(report["summary"]["scored"] == len(report["rows"]), "Scored count differs")
    for row, source in zip(selected, chosen):
        require(all(row[f] == str(source[f]) for f in EXPORT_VALUES), "Selected row differs")
    for row, source in zip(pending, report["skipped"]):
        require(all(row[f] == source[f] for f in ("product", "month", "code", "reason")), "Pending row differs")
    for row in selected + pending:
        require(row["completeness"] == flag and row["completeness_note"] == note, "Missing declaration")
        require(row["coverage_status"] == status and row["coverage_note"] == STATUS_NOTES[status],
                "Missing coverage note")
        require(json.loads(row["missing_products"]) == missing and json.loads(row["unexpected_products"]) == extra,
                "Exported product set differs")
        require(all(row[k] == report[k] for k in ("input_sha256", "scope_sha256")), "Scope differs")
        require(all(int(row[k]) == report["summary"][k] for k in ("scored", "selected", "skipped")),
                "Exported counts differ")
    return report, [tuple(r[f] for f in EXPORT_VALUES) for r in selected]


def compare_baseline(rows, frozen_rows):
    """Require exact saved float, order, rank, selection and group at every position."""
    require(len(rows) == len(frozen_rows), "Frozen score count differs")
    for row, old in zip(rows, frozen_rows):
        require(key(row) == key(old) and row["count"] == int(old["count"]), "Frozen product month differs")
        require(row["score"] == float(old["score"]) and row["baseline"] == float(old["baseline"]),
                "Frozen score differs")
        require(str(row["selected"]) == old["selected"] and str(row["rank"]) == old["rank"]
                and str(row["group_id"] or "") == old["group_id"], "Frozen selection, rank or group differs")


def compare_periods(address, panel, products):
    original = BASELINE.read_bytes()
    require(sha256(original).hexdigest() == BASELINE_DIGEST, "Frozen 216-row reference changed")
    ones = encode([dict(r, complete="1") for r in parse(panel)])
    cases = []
    for split, period, size in (("validation", VALIDATION, 144), ("test", TEST, 72)):
        baseline = [r for r in parse(original) if r["split"] == split]
        require(len(baseline) == size, "Missing frozen scores")
        old, main = collect(address, panel, period, products)
        marked, new = collect(address, ones, period, products)
        for report in (old, marked):
            require(not report["skipped"], "Unexpected abstentions")
            compare_baseline(report["rows"], baseline)
        require(old["rows"] == marked["rows"] and main == new and len(main) == period[2],
                "Explicit and implicit month status changed the result")
        cases.append(dict(case=split, http_status=200, scored=size, selected=len(main), pending=0,
                          matches_frozen=size, same_main=len(new), error_line=""))
    return cases


def flag_cases(address, records, products):
    # An incomplete January blocks itself and the eleven later months in our selected period.
    target = ("Vehicle loan or lease", "2024-01")
    rows = [dict(r, complete="0" if key(r) == target else "1") for r in records]
    report, selected = collect(address, encode(rows), VALIDATION, products)
    blocked = {key(r): r["code"] for r in report["skipped"]}
    require(blocked == {(target[0], f"2024-{i:02}"): "incomplete_month" if i == 1 else "incomplete_history"
                        for i in range(1, 13)}, "Unexpected incomplete-month window")
    require(len(report["rows"]) == 132, "Incorrect number of unaffected rows")
    cases = [dict(case="explicit_zero", http_status=200, scored=len(report["rows"]), selected=len(selected),
                  pending=len(blocked), matches_frozen="", same_main="", error_line="")]
    for case, value in [("blank", ""), ("illegal", "2")]:
        # Use a valid first data row, then a bad third physical CSV line.
        bad = encode([rows[0], dict(rows[1], complete=value)])
        replies = requests(address, bad, VALIDATION, products, 400)
        for reply in replies:
            require("complete" in reply["error"] and re.search(r"第\s*3\s*行", reply["error"]),
                    "Invalid completeness flag not localized")
        cases.append(dict(case=case, http_status=400, scored="", selected="", pending="",
                          matches_frozen="", same_main="", error_line=3))
    return cases


def omit_one(address, records, products, omitted, original_top):
    retained = [row for row in records if row["product"] != omitted]
    require(len(retained) == 520, "Each removal must delete one complete 104-month series")
    data = encode(retained)
    base, raw_main = collect(address, data, VALIDATION)
    guarded, guarded_main = collect(address, data, VALIDATION, products)
    declared, declared_main = collect(address, encode([dict(r, complete="1") for r in retained]),
                                      VALIDATION, products)
    scores, skipped = reference(retained, VALIDATION)
    require(len(scores) == 120 and not skipped, "An incomplete retained series would confound this comparison")
    verify((scores, skipped), base)
    require(base["scope_sha256"] != guarded["scope_sha256"], "Different rosters share a scope")
    targets = {(omitted, f"{y}-{m:02}") for y in (2023, 2024) for m in range(1, 13)}
    for report in (guarded, declared):
        verify((scores, targets), report)
        require(all(r["code"] == "missing_product" for r in report["skipped"]), "Wrong omission reason")
    require(base["rows"] == guarded["rows"] == declared["rows"], "Roster changed scores or ranking")
    require(raw_main == guarded_main == declared_main and len(raw_main) == 20, "Roster changed the shortlist")
    current = {key(r) for r in guarded["rows"] if r["selected"]}
    exits = original_top - current
    require(exits == {k for k in original_top if k[0] == omitted}, "An unaffected selection disappeared")
    return dict(omitted_product=omitted, removed_rows=len(records)-len(retained), remaining_rows=len(retained),
                scored=len(scores), selected=len(current), unchecked_missing=len(base["coverage"]["missing"]),
                checked_missing=len(guarded["coverage"]["missing"]), unchecked_pending=len(base["skipped"]),
                checked_pending=len(guarded["skipped"]), original_top20_exits=len(exits),
                same_rankings=base["rows"] == guarded["rows"],
                same_selected=raw_main == guarded_main,
                declared_ones_detected=declared["coverage"]["missing"] == [omitted])


def study(address):
    panel = frozen("panel.csv")
    records = parse(panel)
    # Freeze the roster before each perturbation, never derive it from the reduced input.
    products = sorted({r["product"] for r in records})
    original_top = {key(r) for r in parse(frozen("top20.csv"))}
    require(len(products) == 6 and len(records) == 624 and len(original_top) == 20, "Unexpected panel")
    cases = compare_periods(address, panel, products) + flag_cases(address, records, products)
    trials = [omit_one(address, records, products, p, original_top) for p in products]
    summary = dict(baseline_sha256=BASELINE_DIGEST, trials=len(trials),
                   unchecked_detected=sum(t["unchecked_missing"] for t in trials),
                   checked_detected=sum(t["checked_missing"] for t in trials),
                   declared_ones_detected=sum(t["declared_ones_detected"] for t in trials),
                   pending_product_months=sum(t["checked_pending"] for t in trials),
                   rankings_preserved=sum(t["same_rankings"] for t in trials),
                   shortlists_preserved=sum(t["same_selected"] for t in trials),
                   matched_scored=sum(t["matches_frozen"] for t in cases[:2]),
                   matched_selected=sum(t["same_main"] for t in cases[:2]))
    return trials, cases, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--outdir", type=Path, required=True)
    out = parser.parse_args().outdir
    out.mkdir(parents=True, exist_ok=True)
    with live_server() as address:
        trials, cases, summary = study(address)
    (out / "coverage.csv").write_bytes(encode(trials))
    (out / "completeness.csv").write_bytes(encode(cases))
    report = json.dumps(summary, indent=2)
    (out / "coverage.json").write_text(report + "\n", encoding="utf-8", newline="\n")
    print(report)


if __name__ == "__main__":
    main()
