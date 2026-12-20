"""Negative controls for the phase-four evaluation itself."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from complaints_analyzer import phase4_server
from scripts.evaluate_phase4 import audit_groups, run_evaluation


class SystemEvaluationTests(unittest.TestCase):
    def test_dropped_download_row_prevents_publication(self):
        original = phase4_server.export_csv

        def incomplete_export(result):
            lines = original(result).splitlines(keepends=True)
            return b"".join(lines[:-1])

        with TemporaryDirectory() as tmp, patch.object(phase4_server, "export_csv", incomplete_export):
            out = Path(tmp) / "evaluation"
            with self.assertRaisesRegex(ValueError, "Export size differs"):
                run_evaluation(out)
            self.assertFalse((out / "metrics.json").exists())

    def test_group_audit_detects_link_across_missing_month(self):
        selected = [
            {"month": "2024-01", "product": "A", "group_id": 1},
            {"month": "2024-03", "product": "A", "group_id": 1},
        ]
        with self.assertRaisesRegex(ValueError, "Unrelated months"):
            audit_groups("validation", selected, 1)
