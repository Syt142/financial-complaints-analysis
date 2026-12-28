"""Enumerate known source omissions; compare actual requests and one-round repairs."""
from collections import Counter
from contextlib import closing
from hashlib import sha256
from http.client import HTTPConnection
from itertools import combinations
from pathlib import Path
from time import perf_counter_ns
from urllib.parse import urlencode
import argparse
import json
import math
import re
import statistics
import sys
import tracemalloc

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from complaints_analyzer.phase4 import analyze_csv
from complaints_analyzer.phase5 import analyze_with_impact
from scripts.evaluate_phase4 import local_service
from scripts.phase4_independent import parse, encode, frozen, key, require, serial

PLAN = ROOT / "configs/phase5.json"
PLAN_DATA = json.loads(PLAN.read_bytes())
METHODS = ("first", "map", "calendar")


def trial_input(panel, remove):
    return encode([r for r in panel if key(r) not in remove])


def disclosed(report):
    """Read all period labels explicitly named anywhere in the original pending list."""
    out = set()
    for row in report["skipped"]:
        require(row["code"] == "missing_history", "Trial is not a historical omission")
        source, = re.findall(r"\d{4}-\d\d", row["reason"])
        out.add((row["product"], source))
    return out


def calendar_check(data, roster, prior_year):
    wanted = {(p, f"{prior_year}-{m:02}") for p in roster for m in range(1, 13)}
    return wanted - {key(r) for r in parse(data)}


def check_map(response, removed, targets):
    """Independently enumerate all edges by distance from injected dates."""
    impact = response["impact"]
    expected = {(p, m, t) for p, m in removed for t in targets if 1 <= serial(t)-serial(m) <= 12}
    counts = Counter((p, t) for p, _, t in expected)
    edges = [(r["product"], r["month"], t) for r in impact["sources"] for t in r["targets"]]
    sole = [(r["product"], r["month"], t) for r in impact["sources"] for t in r["alone"]]
    require(len(edges) == len(expected) == impact["links"] and set(edges) == expected, "Incorrect links")
    require(Counter(sole) == Counter((p, m, t) for p, m, t in expected if counts[p, t] == 1),
            "Incorrect sole-blocker explanation")
    require(not impact["unresolved"] and len(counts) == impact["affected"]
            and set(map(key, response["skipped"])) == set(counts), "Incorrect target coverage")
    require(all(r["code"] == "missing" for r in impact["sources"]), "Wrong reason")
    return set(map(key, impact["sources"]))


def request(addr, data, args, enabled):
    start, end, budget, roster = args
    q = dict(start=start, end=end, budget=budget, expected=json.dumps(roster, ensure_ascii=False))
    if enabled:
        q["explain"] = 1
    url = "/api/analyze?" + urlencode(q)
    t0 = perf_counter_ns()
    with closing(HTTPConnection(*addr, timeout=15)) as conn:
        conn.request("POST", url, data, {"Content-Type": "text/csv"})
        resp = conn.getresponse()
        raw = resp.read()
        require(resp.status == 200, f"Analysis returned {resp.status}")
        result = json.loads(raw)
    return result, len(raw), (perf_counter_ns()-t0)/1e6


def compare_case(panel, roster, product, year, omitted, horizon, plan, addr=None):
    targets = [f"{year}-{i:02}" for i in range(1, horizon+1)]
    args = (targets[0], targets[-1], plan["budget"], roster)
    removed = {(product, f"{year-1}-{i:02}") for i in omitted}
    data = trial_input(panel, removed)
    if addr:
        before, after = (request(addr, data, args, arm)[0] for arm in (False, True))
    else:
        before = analyze_csv(data, *args)
        after = analyze_with_impact(data, *args)
    require(before == {k: v for k, v in after.items() if k != "impact"}, "Original output changed")
    require(before["input_sha256"] == sha256(data).hexdigest(), "Unexpected input")
    found = dict(first=disclosed(before), map=check_map(after, removed, targets),
                 calendar=calendar_check(data, roster, year-1))
    item = dict(year=year, horizon=horizon, product=product, gaps=len(removed),
                deleted="|".join(sorted(m for _, m in removed)),
                disclosed="|".join(sorted(m for _, m in found["first"])),
                pending=len(before["skipped"]), links=after["impact"]["links"],
                scored=len(before["rows"]), same_output=1)
    for method, proposed in found.items():
        item[method+"_exact"] = int(proposed == removed)
        item[method+"_hits"] = len(proposed & removed)
        item[method+"_extra"] = len(proposed - removed)
    if addr:
        # Reinsert only named original rows, never assume a missing count is zero.
        for method in ("first", "map"):
            repair = trial_input(panel, removed - found[method])
            checked = analyze_csv(repair, *args)
            item[method+"_left"] = len(checked["skipped"])
            require(int(not checked["skipped"]) == item[method+"_exact"], "Unexpected repair outcome")
    else:
        item.update(first_left="", map_left="")
    return item


def summarize(items):
    out = []
    for gaps, horizon in sorted({(r["gaps"], r["horizon"]) for r in items}):
        chosen = [r for r in items if (r["gaps"], r["horizon"]) == (gaps, horizon)]
        row = dict(gaps=gaps, horizon=horizon, trials=len(chosen))
        for field in ("pending", "links", "scored", "same_output",
                      *(f"{m}_{s}" for m in METHODS for s in ("exact", "hits", "extra"))):
            row[field] = sum(r[field] for r in chosen)
        row["map_wins"] = sum(r["map_exact"] > r["first_exact"] for r in chosen)
        row["first_wins"] = sum(r["map_exact"] < r["first_exact"] for r in chosen)
        for m in ("first", "map"):
            col = m+"_left"
            row[col] = sum(r[col] for r in chosen) if chosen[0][col] != "" else ""
        out.append(row)
    return out


def percentile(xs, p):
    return sorted(xs)[math.ceil(p*len(xs))-1]


def timing_stats(rows, blocks):
    diff = [r["on_ms"] - r["off_ms"] for r in rows]
    size = len(rows)//blocks
    block_med = [statistics.median(diff[i:i+size]) for i in range(0, len(diff), size)]
    stats = dict(delta_median_ms=statistics.median(diff), block_median_ms=block_med)
    for arm in ("off", "on"):
        ms = [r[arm+"_ms"] for r in rows]
        stats[arm+"_p50_ms"] = percentile(ms, .50)
        stats[arm+"_p95_ms"] = percentile(ms, .95)
        sizes = {r[arm+"_bytes"] for r in rows}
        require(len(sizes) == 1, "Response size varied")
        stats[arm+"_bytes"] = sizes.pop()
    return stats


def benchmark(addr, roster, plan):
    cfg = plan["timing"]
    data = (ROOT/cfg["input"]).read_bytes()
    args = ("2023-01", "2023-03", plan["budget"], roster)
    rows, cache = [], {}
    for i in range(-cfg["warmup_pairs"], cfg["pairs"]):
        order = ("off", "on") if i % 2 == 0 else ("on", "off")
        item = dict(pair=i+1, first=order[0])
        for arm in order:
            answer, length, elapsed = request(addr, data, args, arm=="on")
            require(answer == cache.setdefault(arm, answer), "Non-repeatable benchmark")
            item[arm+"_ms"] = elapsed
            item[arm+"_bytes"] = length
        if i >= 0:
            rows.append(item)
    require(cache["off"] == {k:v for k,v in cache["on"].items() if k!="impact"}, "Timing arms differ")
    metrics = timing_stats(rows, cfg["blocks"])
    for arm in ("off", "on"):
        tracemalloc.start()
        try:
            answer = request(addr, data, args, arm=="on")[0]
            metrics[arm+"_peak_kib"] = tracemalloc.get_traced_memory()[1]/1024
        finally:
            tracemalloc.stop()
        require(answer == cache[arm], "Probe result changed")
    return rows, metrics


def study(out):
    plan = PLAN_DATA
    panel_bytes = frozen("panel.csv")
    require(sha256(panel_bytes).hexdigest()==plan["panel_sha256"], "Panel not pinned")
    panel = parse(panel_bytes)
    roster = sorted({r["product"] for r in panel})
    require(len(roster)==6 and len(panel)==624, "Panel dimensions")
    res = []
    with local_service() as addr:
        for year in plan["target_years"]:
            for product in roster:
                for size in (1,2):
                    for omitted in combinations(range(1,13),size):
                        for h in ([plan["main_months"]] if size==1 else plan["windows"]):
                            is_main = h==plan["main_months"]
                            res.append(compare_case(panel,roster,product,year,omitted,h,plan,addr if is_main else None))
                print(f"Checked {year}, {product} ({len(res)} cases)")
        times, cost = benchmark(addr,roster,plan)
    require(len(res)==3312, "Case count")
    out.mkdir(exist_ok=True, parents=True)
    for name, rows in (("cases",res),("comparison",summarize(res)),("latency",times)):
        (out/(name+".csv")).write_bytes(encode(rows))
    cost["plan_sha256"] = sha256(PLAN.read_bytes()).hexdigest()
    (out/"cost.json").write_text(json.dumps(cost,indent=2)+"\n",encoding="utf-8",newline="\n")
    print(json.dumps(cost, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--outdir", type=Path, required=True)
    study(parser.parse_args().outdir)
