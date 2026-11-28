import unittest

from complaints_analyzer.phase3 import position_plan, ranked_rows, select_model, summarize


class PhaseThreeProtocolTests(unittest.TestCase):
    def test_decision_uses_validation_only_and_includes_three_point_boundary(self):
        protocol = {"primary_growth": 0.25, "tolerance": 0.03, "simplicity_order":["seasonal","mad","iforest"]}
        summary = [{"split":s, "fraction":0.25, "model":m, "rate":r}
                   for s, values in [("validation",[0.50,0.53,0.49]),("test",[0.0,0.1,1.0])]
                   for m,r in zip(protocol["simplicity_order"], values)]
        self.assertEqual(select_model(summary, protocol)["selected"], "seasonal")
        summary[0]["rate"] = 0.499
        self.assertEqual(select_model(summary, protocol)["selected"], "mad")

    def test_ties_and_direction_are_consistent_with_phase_two(self):
        rows = [dict(month="2024-01",product=p,score=s) for p,s in [("B",2),("A",2),("C",0)]]
        ranked = ranked_rows(rows,2)
        self.assertEqual([x["product"] for x in ranked.values() if x["selected"]], ["A","B"])
        self.assertFalse(ranked_rows(rows,3)["2024-01","C"]["selected"])

    def test_position_plan_has_no_within_seed_duplicates(self):
        keys = [(str(i),"x") for i in range(30)]
        p = list(position_plan(keys, [1,2], 20))
        self.assertEqual(p, list(position_plan(reversed(keys), [1,2], 20)))
        for seed in (1,2):
            self.assertEqual(len({key for s,_,key in p if s == seed}), 20)

    def test_rescue_only_counts_new_candidates(self):
        rows = [dict(model="a",seed=0,baseline_selected=old,hit=hit)
                for old,hit in [(True,True),(False,False),(False,True),(True,False)]]
        summary = summarize(rows,("model",))[0]
        self.assertEqual((summary["hits"],summary["newly_selected"],summary["rescue_rate"]), (2,1,0.5))
