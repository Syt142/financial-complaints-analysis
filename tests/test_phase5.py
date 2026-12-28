"""Challenges to the dependency map, the prior explanation and their comparison."""
from copy import deepcopy
import unittest
from urllib.parse import urlencode

from complaints_analyzer.phase4_server import request_options
from complaints_analyzer.phase5 import analyze_with_impact, impact_csv
from scripts.phase5_study import (
    PLAN_DATA, ROOT, calendar_check, check_map, compare_case, disclosed, frozen, parse, trial_input,
)


class ImpactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.panel=parse(frozen("panel.csv"))
        cls.roster=sorted({r["product"] for r in cls.panel})
        cls.args=("2023-01","2023-03",5,cls.roster)
        cls.name="Vehicle loan or lease"
        cls.missing={(cls.name, "2022-05"),(cls.name, "2022-09")}
        cls.data=trial_input(cls.panel,cls.missing)
        cls.example=analyze_with_impact(cls.data,*cls.args)

    def test_fixture_and_fair_baseline(self):
        sample=(ROOT/"data/phase5/double.csv").read_bytes()
        self.assertEqual(parse(self.data),parse(sample))
        self.assertEqual(disclosed(self.example), {(self.name,"2022-05")})
        self.assertEqual(calendar_check(sample,self.roster,2022),self.missing)
        self.assertEqual(len(parse(impact_csv(self.example))),6)

    def test_expiry_exposes_second_cause_without_extension(self):
        for gap,expected in [((1,2),1),((2,11),1),((3,4),0),((11,12),0)]:
            row=compare_case(self.panel,self.roster,self.name,2023,gap,3,PLAN_DATA)
            self.assertEqual(row["first_exact"],expected)

    def test_sole_blocker_predicts_actual_release(self):
        omitted={(self.name,"2022-01"),(self.name,"2022-10")}
        blocked=analyze_with_impact(trial_input(self.panel,omitted),*self.args)
        for source in blocked["impact"]["sources"]:
            remaining=omitted-{(source["product"],source["month"])}
            actual=analyze_with_impact(trial_input(self.panel,remaining),*self.args)
            freed={r["month"] for r in blocked["skipped"]}-{r["month"] for r in actual["skipped"]}
            self.assertEqual(set(source["alone"]),freed)

    def test_map_audit_rejects_missing_link_duplicate_and_false_sole(self):
        for k in ("missing","duplicate","false"):
            changed=deepcopy(self.example)
            source=changed["impact"]["sources"][0]
            if k=="missing":
                source["targets"].pop()
            elif k=="duplicate":
                source["targets"].append("2023-01")
            else:
                source["alone"].append("2023-01")
            with self.assertRaises(ValueError):
                check_map(changed,self.missing,["2023-01","2023-02","2023-03"])

    def test_unknown_prefix_not_backfilled_and_csv_preserves_scope(self):
        data=b"month,product,count\n2022-10,New,3\n"
        r=analyze_with_impact(data,"2023-01","2023-02",1,["New","Absent"])
        rows=parse(impact_csv(r))
        self.assertEqual(len(rows),4)
        self.assertTrue(all(not x["source_month"] and not x["sole_blocker"]
                            and x["scope_sha256"]==r["scope_sha256"] for x in rows))

    def test_reject_malformed_feature_switch(self):
        q=urlencode(dict(start="2023-01",end="2023-03",budget=5))
        for suffix in ("&explain=1&explain=0","&explain=true","&explain="):
            with self.assertRaises(ValueError):
                request_options(q+suffix)
        self.assertFalse(request_options(q)[1])
        self.assertTrue(request_options(q+"&explain=1")[1])

    def test_explicit_zero_vs_unreported_are_distinct(self):
        rows=parse(self.data)
        for r in rows:
            if (r["month"],r["product"])==("2022-07",self.name):
                r["count"]="0"
        result=analyze_with_impact(trial_input(rows,set()),*self.args)
        self.assertEqual({r["month"] for r in result["impact"]["sources"]},{"2022-05","2022-09"})
