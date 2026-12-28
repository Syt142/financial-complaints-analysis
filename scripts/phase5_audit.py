"""Audit impact explanations by HTTP and replay a fixed quarterly monitoring rule.

No serving implementation is imported to compute expected explanations.
"""
import argparse
from collections import Counter
from contextlib import closing
import csv
from fractions import Fraction
from hashlib import sha256
from http.client import HTTPConnection
from io import StringIO
import json
from pathlib import Path
import sys
from urllib.parse import urlencode


ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from scripts.evaluate_phase4 import local_service
from scripts.phase4_independent import encode, frozen, key, parse, require, serial, stamp


THRESHOLD = Fraction(1, 10)
VEHICLE = "Vehicle loan or lease"
Q1 = ("2023-01", "2023-03")
IMPACT_COLUMNS = ["product", "source_month", "code", "target_month", "sole_blocker",
                  "input_sha256", "scope_sha256"]


def request(address, rows, products, period=Q1, *, route="analyze", explain="1", reject=False, budget=5):
    data = encode(rows)
    options = dict(start=period[0], end=period[1], budget=budget)
    if products is not None:
        options["expected"] = json.dumps(products)
    if route == "analyze" and explain is not None:
        options["explain"] = explain
    with closing(HTTPConnection(*address, timeout=15)) as client:
        client.request("POST", f"/api/{route}?{urlencode(options)}", data, {"Content-Type": "text/csv"})
        response = client.getresponse()
        body = response.read()
        require(response.status == (400 if reject else 200), f"Unexpected {route} status {response.status}")
        require(response.getheader("Cache-Control") == "no-store", f"Unexpected cache rule for {route}")
        media = response.headers.get_content_type()
    if reject:
        require(media == "application/json" and json.loads(body).get("error"), "Missing rejection reason")
        return body.decode("utf-8")
    if route == "impact":
        require(media == "text/csv", "Expected an impact CSV")
        reader = csv.DictReader(StringIO(body.decode("utf-8-sig"), newline=""))
        require(reader.fieldnames == IMPACT_COLUMNS, "Unexpected impact columns")
        return list(reader)
    require(media == "application/json", "Expected an analysis response")
    result = json.loads(body)
    require(result["input_sha256"] == sha256(data).hexdigest(), "Input fingerprint differs")
    return result


def verify_export(report, exported):
    """Check the flat download as a multiset, including unresolved targets."""
    impact = report["impact"]
    links = [(r["product"], r["month"], r["code"], t, str(int(t in r["alone"])))
             for r in impact["sources"] for t in r["targets"]]
    unknown = [(r["product"], "", r["code"], r["month"], "") for r in impact["unresolved"]]
    require(Counter(tuple(r[k] for k in IMPACT_COLUMNS[:5]) for r in exported)
            == Counter(links + unknown), "Download changed a relationship")
    require(all(r[k] == report[k] for r in exported for k in IMPACT_COLUMNS[-2:]), "Wrong batch")
    affected = {(r[0], r[3]) for r in links}
    unresolved = {(r[0], r[3]) for r in unknown}
    require(len(links) == impact["links"] and len(affected) == impact["affected"]
            and len(unresolved) == len(unknown) and not affected & unresolved
            and affected | unresolved == set(map(key, report["skipped"])), "Target reconciliation failed")


def audit(address, rows, products):
    checks = []

    def check(name, expected, observed):
        checks.append(dict(case=name, expected=expected, observed=observed, passed=expected == observed))
        require(expected == observed, f"{name}: expected {expected}, got {observed}")

    def probe(data, roster=products):
        result = request(address, data, roster)
        verify_export(result, request(address, data, roster, route="impact"))
        return result

    def edit(k, **values):
        return [dict(r, **values) if key(r) == k else r for r in rows]

    def describe(result):
        i = result["impact"]
        return f'{len(i["sources"])}/{i["affected"]}/{i["links"]}/{len(i["unresolved"])}'

    # Deliberately choose two different blocker types and only partially overlapping windows.
    original = probe(rows)
    check("clean", "0/0/0/0", describe(original))
    zero = probe(edit((VEHICLE, "2022-09"), count="0"))
    check("upstream_zero_indistinguishable", "0/0/0/0", describe(zero))
    first, second = (VEHICLE, "2022-02"), (VEHICLE, "2023-01")
    missing = [r for r in rows if key(r) != first]
    marked = edit(second, complete="0")
    mixed = [r for r in marked if key(r) != first]
    check("missing_history", "1/2/2/0", describe(probe(missing)))
    check("incomplete_current", "1/3/3/0", describe(probe(marked)))
    result = probe(mixed)
    check("overlap", "2/3/5/0", describe(result))
    sources = {key(s): s for s in result["impact"]["sources"]}
    check("types", "missing/incomplete", "/".join(sources[k]["code"] for k in (first, second)))
    check("single_repair", [[], ["2023-03"]], [sources[k]["alone"] for k in (first, second)])
    check("input_order", True, result["impact"] == probe(mixed[::-1])["impact"])
    later = [dict(r, complete="0") if key(r) == (VEHICLE, "2023-04") else r for r in mixed]
    check("future_change", True, result["impact"] == probe(later)["impact"])
    # Without evidence of a product at the beginning of the window, a missing row
    # must not be invented. The next target has 12 observed months.
    short = [r for r in rows if r["product"] != VEHICLE or r["month"] >= "2022-02"]
    check("short_history", "0/0/0/1", describe(probe(short)))
    omitted = [r for r in rows if r["product"] != VEHICLE]
    check("absent_with_roster", "0/0/0/3", describe(probe(omitted)))
    absent = probe(omitted, None)
    check("absent_no_roster", "unchecked/0", f'{absent["coverage"]["status"]}/{absent["summary"]["skipped"]}')
    extra = probe(rows, [p for p in products if p != VEHICLE])
    check("unexpected_retained", True, extra["coverage"]["unexpected"] == [VEHICLE]
          and extra["rows"] == original["rows"])
    changed = request(address, mixed, products, budget=4)
    check("budget_scope", True, changed["impact"] == result["impact"]
          and changed["scope_sha256"] != result["scope_sha256"])
    # A 13-month run of unavailable input blocks one target by 13 distinct causes.
    dense = [dict(r, complete="0") if r["product"] == VEHICLE and "2022-01" <= r["month"] <= "2023-01"
             else r for r in rows]
    check("dense_13", "13/3/36/0", describe(probe(dense)))
    for name, data in [
        ("duplicate_key", rows + [rows[0]]),
        ("blank_flag", [dict(rows[0], complete="")]),
        ("formula_label", [dict(rows[0], product="=TEST")]),
        ("unexpected_field", [dict(rows[0], narrative="PRIVATE_TEST_CONTENT")]),
    ]:
        errors = [request(address, data, products, route=route, reject=True) for route in ("analyze", "impact")]
        check(name, True, not any("PRIVATE_TEST_CONTENT" in message or "=TEST" in message for message in errors))
    check("feature_off", True, request(address, mixed, products, explain=None)
          == request(address, mixed, products, explain="0")
          == {k: v for k, v in result.items() if k != "impact"})
    check("recovery", True, probe(rows) == original)
    return checks


def composition(reference, counts):
    """Total variation on a fixed product roster, exact even at the threshold."""
    require(set(reference) == set(counts) and all(x >= 0 for x in [*reference.values(), *counts.values()]),
            "Composition needs matching cohorts and nonnegative counts")
    base, seen = sum(reference.values()), sum(counts.values())
    require(base > 0 and seen > 0, "No volume")
    return Fraction(sum(abs(reference[p] * seen - counts[p] * base) for p in reference), 2 * base * seen)


def decision(tv, previous_streak, consecutive=True, threshold=THRESHOLD):
    if tv is None:
        return 0, "pause"
    if tv < threshold:
        return 0, "normal"
    streak = (previous_streak if consecutive else 0) + 1
    return streak, "review" if streak >= 2 else "watch"


def quarterly_signal(report, reference):
    """Block before comparing shares. Zero TV cannot certify a complete batch."""
    if report["completeness"] != "declared":
        return "undeclared", None, None
    if report["coverage"]["status"] != "matched":
        return "roster", None, None
    if report["summary"]["skipped"]:
        return "pending", None, None
    if report["summary"]["scored"] != len(reference) * 3:
        return "wrong_size", None, None
    counts = Counter()
    for row in report["rows"]:
        counts[row["product"]] += row["count"]
    if not sum(counts.values()):
        return "no_volume", None, 0
    return "ready", composition(reference, counts), sum(counts.values())


def monitor(address, rows, products):
    reference = Counter()
    for r in rows:
        if r["month"].startswith("2022-"):
            reference[r["product"]] += int(r["count"])
    log, distances, actions = [], [], {}

    def replay(scenario, quarters):
        streak, previous = 0, None
        actions[scenario] = []
        for q, batch, roster in quarters:
            start = serial("2023-01") + 3 * q
            period = stamp(start), stamp(start + 2)
            report = request(address, batch, roster, period)
            status, tv, total = quarterly_signal(report, reference)
            streak, action = decision(tv, streak, previous == q - 1)
            previous = q
            label = f"{2023 + q // 4}Q{1 + q % 4}"
            log.append(dict(scenario=scenario, period=label, status=status, total=total,
                            tv="" if tv is None else f"{float(tv):.8f}", streak=streak, action=action))
            actions[scenario].append(action)
            if scenario == "replay":
                require(tv is not None, "Expected a full historical quarter")
                distances.append((label, tv))

    replay("replay", [(q, rows, products) for q in range(12)])
    # These controls change only 2023-Q1. Keep the reference and all history constant.
    for name, factor, only in (("double_all", 2, None), ("shock", 4, "Debt collection"),
                               ("all_zero", 0, None)):
        shock = [dict(r, count=str(int(r["count"]) * factor))
                 if Q1[0] <= r["month"] <= Q1[1] and (only is None or r["product"] == only) else r
                 for r in rows]
        replay(name, [(0, shock, products)])
    require(log[12]["tv"] == log[0]["tv"] and log[12]["total"] == 2 * log[0]["total"],
            "Proportional scaling changed shares")
    require(actions["shock"] == ["watch"] and actions["all_zero"] == ["pause"], "Control signal")
    gap = [r for r in rows if key(r) != (VEHICLE, "2024-05")]
    replay("interruption", [(4, rows, products), (5, gap, products), (6, rows, products), (7, rows, products)])
    require(actions["interruption"] == ["watch", "pause", "watch", "review"], "Streak did not restart")
    undeclared = [{k: v for k, v in r.items() if k != "complete"} for r in rows]
    replay("old_panel", [(0, undeclared, products)])
    replay("missing_product", [(0, [r for r in rows if r["product"] != VEHICLE], products)])
    replay("no_roster", [(0, rows, None)])
    require(all(actions[s] == ["pause"] for s in ("old_panel", "missing_product", "no_roster")),
            "Incomplete provenance was not paused")

    def first_review(limit):
        streak = 0
        for label, tv in distances:
            streak, action = decision(tv, streak, threshold=limit)
            if action == "review":
                return label
        return None

    summary = dict(reference_year=2022, reference_counts=dict(reference), threshold=float(THRESHOLD),
                   quarters=len(distances), first_review=first_review(THRESHOLD),
                   replay_actions=dict(Counter(actions["replay"])),
                   sensitivity={f"{p / 100:.2f}": first_review(Fraction(p, 100)) for p in (8, 15, 20)},
                   replay_assumption="complete=1 is simulated; no live decisions or retraining")
    return log, summary


def run(outdir):
    panel = frozen("panel.csv")
    rows = [dict(r, complete="1") for r in parse(panel)]
    products = sorted({r["product"] for r in rows})
    require(len(rows) == len(set(map(key, rows))) == 624 and len(products) == 6, "Panel mismatch")
    with local_service() as address:
        checks = audit(address, rows, products)
        log, summary = monitor(address, rows, products)
    require(len({r["case"] for r in checks}) == len(checks), "Duplicate audit case")
    result = dict(panel_sha256=sha256(panel).hexdigest(), passed=sum(r["passed"] for r in checks),
                  total=len(checks), monitor=summary)
    outdir.mkdir(exist_ok=True, parents=True)
    (outdir / "audit.csv").write_bytes(encode(checks))
    (outdir / "monitor.csv").write_bytes(encode(log))
    (outdir / "audit.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                                       encoding="utf-8", newline="\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--outdir", type=Path, default=ROOT / "results/phase5_audit")
    result = run(parser.parse_args().outdir)
    print(f"HTTP audit {result['passed']}/{result['total']}, quarterly replay "
          f"{result['monitor']['quarters']} periods, first review {result['monitor']['first_review']}")
