"""Controls for the synthetic size experiment and its reporting."""
import unittest
from unittest.mock import patch

from complaints_analyzer.phase4 import CONFIG
from scripts.evaluate_phase4 import local_service, workflow
from scripts.phase4_scale import (
    PERIOD, SPEC, check_synthetic, rejected_statuses, summary_row, synthetic_panel, timed_rounds,
)


class ScaleStudyTests(unittest.TestCase):
    def test_larger_fixtures_only_prepend_old_months(self):
        small = synthetic_panel(5000)
        large = synthetic_panel(50000)
        excess = synthetic_panel(50001)
        self.assertTrue(large.endswith(small.split(b"\n", 1)[1]))
        self.assertTrue(excess.endswith(large.split(b"\n", 1)[1]))
        self.assertLess(len(excess), CONFIG["max_bytes"])
        self.assertEqual(len(excess.splitlines()), 50002)

    def test_oracle_catches_changed_unselected_score(self):
        with local_service() as address:
            result, exported = workflow(address, synthetic_panel(5000), PERIOD)
        check_synthetic(result, exported)
        result["rows"][-1]["score"] += 1
        with self.assertRaisesRegex(ValueError, "Synthetic score"):
            check_synthetic(result, exported)

    def test_row_limit_rejected_on_all_routes_and_reason_matters(self):
        data = synthetic_panel(50001)
        with local_service() as address:
            self.assertEqual(rejected_statuses(address, data), [400, 400, 400])
        with patch("scripts.phase4_scale.post", return_value=(400, b'{"error":"wrong month"}')):
            with self.assertRaisesRegex(ValueError, "specifically for excess rows"):
                rejected_statuses(None, data)

    def test_balanced_order_and_changed_response_detection(self):
        panels = {1: b"a", 2: b"b", 3: b"c"}
        with patch("scripts.phase4_scale.workflow", side_effect=lambda addr, data, period: data):
            records = timed_rounds(None, panels, panels, 3)
            self.assertEqual({(r["rows"], r["order"]) for r in records},
                             {(size, order) for size in panels for order in panels})
            with self.assertRaisesRegex(ValueError, "Unbalanced"):
                timed_rounds(None, panels, panels, 4)
            with self.assertRaisesRegex(ValueError, "Repeated response"):
                timed_rounds(None, panels, {1: b"wrong"}, 3)

    def test_nearest_ranks_and_preservation_of_target_misses(self):
        values = list(range(1, 29)) + [SPEC["p95_target_ms"] + 1, SPEC["p95_target_ms"] + 2]
        result = {"rows": [], "summary": {"products": 100}}
        row = summary_row(50000, b"fixture", (200, 200), (result, []), reversed(values), 42)
        self.assertEqual(row["p50_ms"], 15)
        self.assertEqual(row["p95_ms"], values[-2])
        self.assertFalse(row["target_met"])
        rejected = summary_row(50001, b"large", (400, 400))
        self.assertEqual((rejected["p95_ms"], rejected["target_met"]), ("", ""))
