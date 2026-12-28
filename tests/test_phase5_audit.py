"""Verify manual expectations, failure detection and the monitoring guardrails."""
from fractions import Fraction
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts import phase5_audit as audit


class ImpactAuditTests(unittest.TestCase):
    def test_threshold_inclusive_exact_and_counterexample(self):
        base = {"A": 1, "B": 1}
        threshold = audit.composition(base, {"A": 6, "B": 4})
        self.assertEqual(threshold, Fraction(1, 10))
        self.assertEqual(audit.decision(threshold, 0), (1, "watch"))
        self.assertEqual(audit.composition(base, {"A": 2, "B": 2}), 0)
        for invalid in ({"A": 1}, {"A": 0, "B": 0}, {"A": -1, "B": 2}):
            with self.assertRaises(ValueError):
                audit.composition(base, invalid)

    def test_streak_cannot_cross_a_pause_or_missing_quarter(self):
        high = Fraction(3, 20)
        self.assertEqual(audit.decision(high, 1), (2, "review"))
        self.assertEqual(audit.decision(high, 1, consecutive=False), (1, "watch"))
        self.assertEqual(audit.decision(None, 2), (0, "pause"))
        self.assertEqual(audit.decision(Fraction(99, 1000), 2), (0, "normal"))

    def test_tampered_export_or_batch_fails_before_publication(self):
        source = dict(product="A", month="2022-02", code="missing", targets=["2023-01"], alone=["2023-01"])
        report = dict(impact=dict(sources=[source], unresolved=[], links=1, affected=1),
                      skipped=[dict(product="A", month="2023-01")], input_sha256="ab", scope_sha256="cd")
        row = dict(zip(audit.IMPACT_COLUMNS, ("A", "2022-02", "missing", "2023-01", "1", "ab", "cd")))
        audit.verify_export(report, [row])
        for altered in ([], [row, row], [dict(row, sole_blocker="0")], [dict(row, scope_sha256="ef")]):
            with self.assertRaises(ValueError):
                audit.verify_export(report, altered)

    def test_no_raw_label_or_extra_field_echoed_in_event_log(self):
        # The simulated label goes in the encoded URL as well as the body.
        label = "SamplePrivateName"
        data = [dict(product=label, count="17", month="2023-01", note="SensitiveText")]
        with self.assertLogs(level="INFO") as captured, audit.local_service() as address:
            error = audit.request(address, data, [label], route="impact", reject=True)
        self.assertIn("/api/impact 400", "\n".join(captured.output))
        for token in (label, "SensitiveText", "expected="):
            self.assertNotIn(token, "\n".join(captured.output) + error)

    def test_frozen_replay_and_drills_preserve_sibling_outputs(self):
        with TemporaryDirectory() as directory:
            out = Path(directory)
            marker = out / "existing.txt"
            marker.write_bytes(b"keep")
            result = audit.run(out)
            self.assertEqual(marker.read_bytes(), b"keep")
            self.assertEqual(result, json.loads((out / "audit.json").read_bytes()))
            cases = audit.parse((out / "audit.csv").read_bytes())
            log = audit.parse((out / "monitor.csv").read_bytes())
        self.assertEqual(len(cases), 21)
        self.assertTrue(all(r["passed"] == "True" and r["expected"] == r["observed"] for r in cases))
        self.assertEqual(result["monitor"]["first_review"], "2024Q2")
        self.assertEqual(result["monitor"]["sensitivity"], {
            "0.08": "2024Q2", "0.15": "2024Q3", "0.20": "2025Q1"})
        replay = [r for r in log if r["scenario"] == "replay"]
        self.assertEqual([r["action"] for r in replay], ["normal"] * 4 + ["watch"] + ["review"] * 7)
        self.assertEqual(len(log), 22)
        self.assertTrue(all(r["tv"] == "" for r in log if r["action"] == "pause"))
        self.assertEqual([r["action"] for r in log if r["scenario"] == "interruption"],
                         ["watch", "pause", "watch", "review"])


if __name__ == "__main__":
    unittest.main()
