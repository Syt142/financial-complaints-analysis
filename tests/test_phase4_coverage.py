"""Regression checks for the controlled product-omission study."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import phase4_coverage as study


class CoverageStudyTests(unittest.TestCase):
    def test_all_six_omissions_and_output_isolation(self):
        with TemporaryDirectory() as directory:
            out = Path(directory)
            marker = out / "keep.txt"
            marker.write_bytes(b"existing evidence")
            with patch("sys.argv", ["phase4_coverage.py", "--outdir", directory]), redirect_stdout(io.StringIO()):
                study.main()
            self.assertEqual(marker.read_bytes(), b"existing evidence")
            summary = json.loads((out / "coverage.json").read_bytes())
            trials = study.parse((out / "coverage.csv").read_bytes())
            cases = study.parse((out / "completeness.csv").read_bytes())
        self.assertEqual(len(trials), 6)
        self.assertEqual((summary["unchecked_detected"], summary["checked_detected"],
                          summary["declared_ones_detected"]), (0, 6, 6))
        self.assertEqual((summary["rankings_preserved"], summary["shortlists_preserved"]), (6, 6))
        self.assertEqual({row["omitted_product"]: int(row["original_top20_exits"]) for row in trials}, {
            "Checking or savings account": 1, "Debt collection": 7,
            "Money transfer, virtual currency, or money service": 3, "Mortgage": 1,
            "Student loan": 5, "Vehicle loan or lease": 3,
        })
        for row in trials:
            self.assertEqual([int(row[col]) for col in ("removed_rows", "remaining_rows", "scored",
                             "selected", "unchecked_pending", "checked_pending")], [104, 520, 120, 20, 0, 24])
        self.assertEqual((summary["matched_scored"], summary["matched_selected"]), (216, 30))
        self.assertEqual([(r["case"], r["http_status"], r["scored"], r["pending"], r["error_line"])
                          for r in cases], [
            ("validation", "200", "144", "0", ""), ("test", "200", "72", "0", ""),
            ("explicit_zero", "200", "132", "12", ""),
            ("blank", "400", "", "", "3"), ("illegal", "400", "", "", "3"),
        ])

    def test_frozen_reference_rejects_changed_score_rank_selection_or_group(self):
        old = study.parse(study.BASELINE.read_bytes())[0]
        row = dict(old, baseline=float(old["baseline"]), count=int(old["count"]), score=float(old["score"]),
                   selected=True, group_id=int(old["group_id"]), rank=int(old["rank"]))
        study.compare_baseline([row], [old])
        for field, value in (("score", row["score"] + 1e-13), ("rank", 2), ("selected", False), ("group_id", None)):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "Frozen"):
                study.compare_baseline([dict(row, **{field: value})], [old])

    def test_cross_endpoint_validation_rejects_inconsistent_exports(self):
        records = study.parse(study.frozen("panel.csv"))
        roster = sorted({r["product"] for r in records})
        panel = study.encode([r for r in records if r["product"] != roster[0]])
        args = (panel, study.VALIDATION, roster)
        with study.live_server() as address:
            replies = study.requests(address, *args)
        with patch.object(study, "requests", return_value=replies):
            for endpoint, field, value in ((1, "score", "-1"), (2, "code", "missing_history"),
                                           (1, "coverage_status", "matched"), (2, "scope_sha256", "0"*64)):
                with self.subTest(field=field), patch.dict(replies[endpoint][0], {field: value}):
                    with self.assertRaises(ValueError):
                        study.collect(address, *args)


if __name__ == "__main__":
    unittest.main()
