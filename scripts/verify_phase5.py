"""Read-only verification using the geometry of known omissions, not the app."""
from collections import Counter
from hashlib import sha256
from itertools import combinations
from pathlib import Path
import argparse
import csv
import json
import math
import re
from statistics import median

ROOT = Path(__file__).resolve().parents[1]


def check(ok, name):
    if not ok:
        raise ValueError(name)


def verify(folder, checking_run=False):
    def load(name):
        return json.loads((folder / (name+".json")).read_bytes())

    def rows(name):
        with (folder / (name+".csv")).open(encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))

    if folder.resolve() == (ROOT/"evidence_phase5").resolve():
        manifest=load("manifest")
        check(set(manifest)=={p.name for p in folder.iterdir() if p.is_file() and p.name!="manifest.json"},
              "Submission evidence missing or unexpected")
        for name, value in manifest.items():
            check(sha256((folder/name).read_bytes()).hexdigest()==value, "Changed record: "+name)
        for name, total in (("browser",12),("browser_legacy",18)):
            report=load(name)
            check(not report["faults"] and len(set(report["cases"]))==len(report["cases"])==total,
                  "Walkthrough count: "+name)
        print(f"Frozen evidence: {len(manifest)} files verified, 18 legacy and 12 new UI checks")
    config = (ROOT / "configs/phase5.json").read_bytes()
    plan = json.loads(config)
    panel = (ROOT / "evidence_phase2/panel.csv").read_bytes()
    check(sha256(panel).hexdigest() == plan["panel_sha256"], "Original input changed")
    products = {r["product"] for r in csv.DictReader(panel.decode("utf-8-sig").splitlines())}
    check(len(products)==6, "Product count")
    seen = set()
    groups = {}
    for row in rows("cases"):
        year, h, size = (int(row[f]) for f in ("year", "horizon", "gaps"))
        months = row["deleted"].split("|")
        nums = [int(m[5:]) for m in months]
        case = (year,h,row["product"],tuple(nums))
        check(case not in seen and size == len(nums) and
              months == [f"{year-1}-{i:02}" for i in nums], "Case key")
        seen.add(case)
        # In target month t, any deleted source in the previous year with month >= t
        # still blocks the score. The second can be named only after the first expires.
        exposed = months if h>nums[0] else months[:1]
        left = 0 if len(exposed)==size else min(h,nums[-1])
        check(row["disclosed"]=="|".join(exposed), f"Unexpected first reason {case}")
        expected = dict(first_hits=len(exposed),first_exact=int(left==0),first_extra=0,
                        map_hits=size,map_exact=1,map_extra=0,calendar_hits=size,calendar_exact=1,
                        calendar_extra=0,links=sum(min(h,b) for b in nums),pending=min(h,nums[-1]),
                        scored=6*h-min(h,nums[-1]),same_output=1)
        check(all(int(row[k])==v for k,v in expected.items()), f"Wrong result {case}")
        check([row["first_left"],row["map_left"]] == ([str(left),"0"] if h==3 else ["",""]), "Repair")
        cnt = groups.setdefault((size,h), Counter())
        cnt.update(expected)
        cnt.update(trials=1, map_wins=int(left>0), first_wins=0)
        if h==3:
            cnt.update(first_left=left, map_left=0)
    expected_cases = {(y,h,p,ms) for y in (2023,2025) for p in products for n in [1,2]
                      for h in ([3] if n==1 else [1,3,6,12]) for ms in combinations(range(1,13),n)}
    check(seen==expected_cases and len(seen)==3312, "Incomplete grid")
    table=rows("comparison")
    check(len(table)==5, "Comparison rows")
    for row in table:
        k=int(row["gaps"]),int(row["horizon"])
        for name,value in groups.pop(k).items():
            check(row[name]==str(value), "Aggregation: "+name)
    check(not groups, "Missing comparison")
    stats, times = load("cost"),rows("latency")
    check(stats["plan_sha256"]==sha256(config).hexdigest(), "Study plan changed")
    check(len(times)==60 and all(r["first"]==("on" if i%2 else "off") and int(r["pair"])==i+1
                                 for i,r in enumerate(times)), "Unbalanced order")
    for arm in ("on","off"):
        values=sorted(float(r[arm+"_ms"]) for r in times)
        check(0<values[0] and math.isfinite(values[-1]) and stats[arm+"_p50_ms"]==values[29]
              and stats[arm+"_p95_ms"]==values[56], "Latency quantile")
        check({int(r[arm+"_bytes"]) for r in times}=={stats[arm+"_bytes"]}, "Response size")
    diff=[float(r["on_ms"])-float(r["off_ms"]) for r in times]
    check(stats["delta_median_ms"]==median(diff) and stats["block_median_ms"]==
          [median(diff[i:i+10]) for i in range(0,60,10)],"Paired timings")
    audit, scenarios=load("audit"), rows("audit")
    check(audit["panel_sha256"]==plan["panel_sha256"] and
          len({r["case"] for r in scenarios})==len(scenarios)==audit["total"]==audit["passed"]>=21
          and all(r["expected"]==r["observed"] and r["passed"]=="True" for r in scenarios),"Audit results")
    history=[r for r in rows("monitor") if r["scenario"]=="replay"]
    check(len(history)==12, "Monitoring period")
    raw=list(csv.DictReader(panel.decode("utf-8-sig").splitlines()))
    def mix(ym):
        return {p:sum(int(r["count"]) for r in raw if r["product"]==p and r["month"] in ym)
                for p in products}
    base=mix({f"2022-{i:02}" for i in range(1,13)})
    streak=0
    for i,r in enumerate(history):
        year,q=2023+i//4,i%4
        now=mix({f"{year}-{q*3+j:02}" for j in (1,2,3)})
        tv=sum(abs(now[p]/sum(now.values())-base[p]/sum(base.values())) for p in products)/2
        streak=streak+1 if tv>=.10 else 0
        check(abs(float(r["tv"])-tv)<1e-7 and r["period"]==f"{year}Q{q+1}" and
              int(r["total"])==sum(now.values()) and int(r["streak"])==streak and
              r["action"]==("review" if streak>=2 else "watch" if streak else "normal"), "TV replay")
    if not checking_run:
        log=(folder/"run_log.txt").read_text(encoding="utf-8")
        count=re.search(r"Ran (\d+) tests",log)
        check(count and int(count[1])==len(re.findall(r"^test_.* \.\.\. ok$",log,re.M))
              and int(count[1])>83 and log.count("Exit code: 0")==5
              and "PHASE 5 COMPLETE" in log,"Missing run record")
        print(f"Test log: {count[1]} passed")
        if (folder/"browser.json").is_file():
            browser=load("browser")
            check(not browser["faults"] and len(set(browser["cases"]))==len(browser["cases"])>0,
                  "Browser records")
            print(f'Browser: {len(browser["cases"])} checks')
    print("Verified: 3312 cases, 936 paired HTTP inputs and repairs, 60 timing pairs,"
          f" {len(scenarios)} audits and 12 quarterly records.")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",nargs="?",type=Path,default=ROOT/"evidence_phase5")
    parser.add_argument("--checking-run",action="store_true",help=argparse.SUPPRESS)
    a=parser.parse_args()
    verify(a.folder,a.checking_run)
