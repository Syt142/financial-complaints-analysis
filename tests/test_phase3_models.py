import json
import math
import random
import unittest

from complaints_analyzer.phase2 import ROOT, months, score_panel
from complaints_analyzer.phase3_models import (_expected_path, _grow, _path,
                                              prepare_scorer, score_models)


class Phase3ModelTests(unittest.TestCase):
    def setUp(self):
        self.cfg = json.loads((ROOT / "configs/phase2.json").read_text(encoding="utf-8"))
        self.cfg.update(products=["A", "B"], panel_start="2018-01", panel_end="2022-12",
                        warmup_end="2018-12", development_end="2020-12",
                        validation_end="2022-06", test_end="2022-12")
        self.calendar = months(self.cfg["panel_start"], self.cfg["panel_end"])
        self.counts = {(m, p): (120 + i + (i % 12)**2) * (1 if p == "A" else 4)
                       for i, m in enumerate(self.calendar) for p in self.cfg["products"]}
        self.scorer = prepare_scorer(self.counts, self.cfg)

    def test_mad_reproduces_phase_two(self):
        target = months("2021-01", "2021-12")
        before = {(r["month"], r["product"]): r["score"] for r in score_panel(self.counts, self.cfg)}
        for r in self.scorer.score(target)["mad"]:
            self.assertEqual(r["score"], before[r["month"], r["product"]])

    def test_seasonal_reference_is_twelve_months_ago_and_handles_zero(self):
        counts = self.counts.copy()
        counts["2021-05", "A"] = 0
        counts["2021-05", "B"] = 200
        counts["2022-05", "A"] = 30
        counts["2022-05", "B"] = 250
        rows = prepare_scorer(counts, self.cfg).score(["2022-05"], models="seasonal")["seasonal"]
        self.assertEqual([(r["baseline"], r["score"]) for r in rows], [(0, 30.0), (200, 0.25)])

    def test_degenerate_forest_uses_terminal_correction_and_upward_gate(self):
        counts = {key: 100 for key in self.counts}
        counts["2021-01", "A"] = 101
        rows = prepare_scorer(counts, self.cfg).score(["2021-01"])["iforest"]
        self.assertAlmostEqual(rows[0]["score"], 0.5)
        self.assertEqual(rows[1]["score"], 0.0)

    def test_two_training_points_split_and_depth_limit_correction(self):
        points = [(0., 1., 1.), (3., 1., 1.)]
        correction = [0., 0., 1.]
        tree = _grow(points, random.Random(0), 0, 1, correction)
        self.assertNotIsInstance(tree, float)
        self.assertEqual([_path(tree, p) for p in points], [1.0, 1.0])
        self.assertEqual(_grow(points, random.Random(0), 0, 0, correction), 1.)
        self.assertAlmostEqual(_expected_path(3), 5/3)

    def test_future_edit_cannot_change_earlier_scores_or_fitted_forest(self):
        counts = self.counts.copy()
        counts["2022-01", "B"] = 10000000
        target = months("2021-01", "2021-12")
        changed = score_models(counts, self.cfg, target)
        self.assertEqual(self.scorer.score(target), changed)
        self.assertEqual(self.scorer.training_rows, 48)
        self.assertEqual(self.scorer.max_depth, math.ceil(math.log2(self.scorer.sample_size)))

    def test_single_injection_matches_full_scenario_including_later_windows(self):
        target = months("2021-01", "2022-02")
        expected_counts = self.counts.copy()
        expected_counts["2021-01", "A"] = 10000
        expected = score_models(expected_counts, self.cfg, target)
        clean = self.scorer.score(target)
        changed = self.scorer.score(target, override=("2021-01", "A", 10000))
        self.assertEqual(changed, expected)
        self.assertEqual(self.scorer.score(target), clean)
        for method in changed:
            for actual, original in zip(changed[method], clean[method]):
                if actual["product"] == "B" or actual["month"] == "2022-02":
                    self.assertEqual(actual, original)
        year_later = next(r for r in changed["seasonal"] if r["month"] == "2022-01" and r["product"] == "A")
        self.assertEqual(year_later["baseline"], 10000)

    def test_sensitivity_changes_only_mad_and_cache_is_optional(self):
        target = ["2021-07", "2021-08"]
        twelve = self.scorer.score(target)
        six = self.scorer.score(target, window=6)
        self.assertNotEqual(twelve["mad"], six["mad"])
        self.assertEqual(twelve["seasonal"], six["seasonal"])
        self.assertEqual(twelve["iforest"], six["iforest"])
        self.scorer.clear_score_cache()
        self.assertEqual(six, self.scorer.score(target, window=6))

    def test_missing_history_and_development_scoring_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "follow the development"):
            self.scorer.score(["2020-12"])
        with self.assertRaisesRegex(ValueError, "post-development"):
            self.scorer.score(["2021-01"], override=("2020-12", "A", 3))
        broken = self.counts.copy()
        del broken["2021-04", "A"]
        with self.assertRaisesRegex(ValueError, "Missing product-month"):
            prepare_scorer(broken, self.cfg).score(["2022-01"])


if __name__ == "__main__":
    unittest.main()
