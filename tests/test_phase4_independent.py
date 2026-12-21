"""Hand-computable controls for the independent reference, including a shared-rule error."""
from fractions import Fraction
import unittest
from unittest.mock import patch

from complaints_analyzer import phase4
from scripts import phase4_independent as audit


def records(tail, product="A"):
    # December 2022 through November 2023 are the twelve reference months.
    months = ["2022-12"] + [f"2023-{i:02}" for i in range(1, 13)] + ["2024-01", "2024-02", "2024-03"]
    return [dict(month=m, product=product, count=c) for m, c in zip(months, [10] * 12 + tail)]


class IndependentAuditTests(unittest.TestCase):
    def test_rational_median_mad_floor_and_direction(self):
        # Center 6.5, MAD 3. Scale 4.4478, positive gap 6.5.
        self.assertEqual(audit.exact_point(range(1, 13), 13), (Fraction(13, 2), 3, Fraction(32500, 22239)))
        self.assertEqual(audit.exact_point([100] * 6 + [101] * 6, 102),
                         (Fraction(201, 2), Fraction(1, 2), Fraction(3, 2)))
        self.assertEqual(audit.exact_point([100] * 12, 99), (100, 0, 0))

    def test_groups_use_calendar_order_not_rank_and_reset_at_gap(self):
        scores, skipped = audit.reference(records([11, 12, 10, 13]), ("2023-12", "2024-03", 4))
        self.assertFalse(skipped)
        self.assertEqual(audit.selected(scores), [("A", "2024-03"), ("A", "2024-01"), ("A", "2023-12")])
        self.assertEqual([r["group_id"] for r in scores.values()], [2, 1, 1, None])

    def test_tie_and_local_missing_history(self):
        period = ("2023-12", "2023-12", 1)
        both = records([20], "B") + records([20])
        self.assertEqual(audit.selected(audit.reference(both, period)[0]), [("A", "2023-12")])
        missing = [r for r in both if audit.key(r) != ("A", "2023-01")]
        scores, skipped = audit.reference(missing, period)
        self.assertEqual(skipped, {("A", "2023-12")})
        self.assertEqual(audit.selected(scores), [("B", "2023-12")])

    def test_wrong_scale_is_detected_even_when_the_same_month_is_selected(self):
        # Change the production denominator in-memory only. The count, rank and top 1 stay the same.
        payload = audit.encode(records([40]))
        with patch.dict(phase4.CONFIG, {"scale_floor": 2.0}), audit.live_server() as address:
            with self.assertRaisesRegex(ValueError, "score differs"):
                audit.compare(address, payload, ("2023-12", "2023-12", 1))

    def test_cross_table_distinguishes_trials_and_affected_scores(self):
        events = [dict(zero_changed_scores=n, zero_replacements=k)
                  for n, k in [(0, 0), (2, 0), (5, 0), (3, 1)]]
        rows = audit.cross_table(events)
        self.assertEqual([(r["trials"], r["changed_scores"]) for r in rows],
                         [(1, 0), (0, 0), (2, 7), (1, 3)])

    def test_direct_lookup_rejects_bad_values_and_unpaired_cohorts(self):
        scores, _ = audit.reference(records([40]), ("2023-12", "2023-12", 1))
        old = dict(product="A", month="2023-12", count="40", score="30")
        new = dict(old, history_start="2022-12", history_end="2023-10", input_sha256="wrong")
        tasks = audit.handoff_tasks([old], [new], scores, "expected")
        self.assertEqual([t["phase4_direct"] for t in tasks], [1, 1, 0, 0, 0, 0])
        with self.assertRaisesRegex(ValueError, "Different comparison cohorts"):
            audit.handoff_tasks([old], [], scores, "expected")


if __name__ == "__main__":
    unittest.main()
