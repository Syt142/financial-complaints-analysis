"""A handoff is valid only when both downloads refer to the same analysis."""
import unittest
from unittest.mock import patch

from complaints_analyzer.phase2 import ROOT
from complaints_analyzer import phase4_server
from scripts.evaluate_phase4 import (
    PERIODS, check_export, local_service, pending_rows, post, workflow,
)


class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.period = PERIODS["validation"]
        self.mixed = (ROOT / "data/phase4/mixed.csv").read_bytes()

    def test_same_input_different_budget_cannot_be_joined(self):
        with local_service() as addr:
            a, rows = workflow(addr, self.mixed, self.period)
            other = (*self.period[:2], 5)
            b, fewer = workflow(addr, self.mixed, other)
            check_export(a, rows)
            check_export(b, fewer)
            self.assertEqual(a["input_sha256"], b["input_sha256"])
            with self.assertRaisesRegex(ValueError, "scope differs"):
                pending_rows(addr, self.mixed, other, a)
            self.assertEqual(len(pending_rows(addr, self.mixed, other, b)), 2)

    def test_one_missing_pending_row_is_detected(self):
        original = phase4_server.pending_csv
        def drop_last(report):
            return b"".join(original(report).splitlines(keepends=True)[:-1])
        with local_service() as addr, patch.object(phase4_server, "pending_csv", drop_last):
            result, _ = workflow(addr, self.mixed, self.period)
            with self.assertRaisesRegex(ValueError, "Missing pending"):
                pending_rows(addr, self.mixed, self.period, result)

    def test_changed_scope_rejected_even_with_identical_row_count(self):
        with local_service() as addr:
            response, exported = workflow(addr, self.mixed, self.period)
        self.assertEqual((len(exported), exported[0]["scored"], exported[0]["skipped"]), (20, "142", "2"))
        for field in ("review_start", "review_end", "input_sha256", "model_version", "skipped"):
            altered = [dict(exported[0], **{field: "wrong"}), *exported[1:]]
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "scope differs"):
                check_export(response, altered)

    def test_header_only_with_no_pending_data(self):
        data = (ROOT / "evidence_phase2/panel.csv").read_bytes()
        with local_service() as addr:
            status, body = post(addr, "pending", data, self.period)
        self.assertEqual(status, 200)
        lines = body.decode("utf-8-sig").splitlines()
        self.assertEqual(len(lines), 1)
        self.assertIn("reason", lines[0].split(","))
