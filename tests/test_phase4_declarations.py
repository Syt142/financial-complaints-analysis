"""Preserve the prior two-period decisions and six demos, not just top-K sizes."""
import csv
import hashlib
import io
import json
import unittest
from urllib.parse import urlencode

from complaints_analyzer.phase2 import ROOT
from complaints_analyzer.phase4 import analyze_csv
from complaints_analyzer.phase4_server import parse_options, export_csv, pending_csv
from scripts.evaluate_phase4 import check_context


BASELINE = ROOT / "evidence_phase4/baseline"
SAMPLES = ROOT / "data/phase4"
PERIOD = ("2023-01", "2024-12", 20)


def rows(data):
    return list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))


class DeclarationTests(unittest.TestCase):
    def test_all_eight_prior_results_preserve_their_entire_original_payload(self):
        baseline = json.loads((BASELINE / "compatibility.json").read_bytes())
        self.assertEqual(len(baseline["cases"]), 8)
        for name, case in baseline["cases"].items():
            with self.subTest(name=name):
                source = (ROOT / "evidence_phase2/panel.csv" if name in {"validation", "test"}
                          else SAMPLES / (name + ".csv"))
                data = source.read_bytes()
                self.assertEqual(hashlib.sha256(data).hexdigest(), case["input_sha256"])
                if "error" in case:
                    with self.assertRaises(ValueError) as error:
                        analyze_csv(data, *case["args"])
                    self.assertEqual(str(error.exception), case["error"])
                    continue
                result = analyze_csv(data, *case["args"])
                for field in ("coverage", "scope_sha256", "completeness"):
                    result.pop(field)
                prior = json.dumps(result, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
                self.assertEqual(hashlib.sha256(prior.encode()).hexdigest(), case["result_digest"])

    def test_order_independent_non_filtering_check_and_scope_identity(self):
        data = (SAMPLES / "mixed.csv").read_bytes()
        labels = sorted({r["product"] for r in rows(data)})
        original = analyze_csv(data, *PERIOD)
        a = analyze_csv(data, *PERIOD, labels)
        b = analyze_csv(data, *PERIOD, labels[::-1])
        partial = analyze_csv(data, *PERIOD, labels[:-1])
        self.assertEqual(a, b)
        self.assertEqual(a["rows"], partial["rows"])
        self.assertEqual(a["rows"], original["rows"])
        self.assertEqual(partial["coverage"]["unexpected"], labels[-1:])
        self.assertEqual(partial["coverage"]["status"], "mismatch")
        self.assertEqual(a["coverage"]["status"], "matched")
        self.assertEqual(original["coverage"]["status"], "unchecked")
        self.assertEqual(len({r["scope_sha256"] for r in (a, original, partial)}), 3)
        with self.assertRaisesRegex(ValueError, "scope differs"):
            check_context(a, rows(export_csv(original))[0])
        for row in rows(export_csv(a)) + rows(pending_csv(a)):
            self.assertEqual(row["completeness_note"], "完整性未声明")
            self.assertEqual(row["coverage_note"], "产品清单一致")
            check_context(a, row)

    def test_unexpected_label_with_comma_preserved_in_both_lists(self):
        data = (SAMPLES / "mixed.csv").read_bytes()
        result = analyze_csv(data, *PERIOD, ["Mortgage"])
        for row in rows(export_csv(result)) + rows(pending_csv(result)):
            self.assertIn("Money transfer, virtual currency, or money service",
                          json.loads(row["unexpected_products"]))

    def test_invalid_expectations_never_silently_disable_check(self):
        q = urlencode(dict(start="2023-01", end="2024-12", budget=20))
        for tail in ["", "null", "1", "{}", "not_json", "[]&expected=[]"]:
            with self.subTest(tail=tail), self.assertRaises(ValueError):
                parse_options(q + "&expected=" + tail)
        raw = (SAMPLES / "normal.csv").read_bytes()
        for entries in [[], [1], ["A", "A"], [" A"], ["=A"], [["X"]], ["A"] * 101]:
            with self.subTest(entries=entries), self.assertRaises(ValueError):
                analyze_csv(raw, *PERIOD, entries)

    def test_split_is_metadata_and_does_not_discard_preceding_history(self):
        data = (ROOT / "evidence_phase2/panel.csv").read_bytes()
        changed = data.replace(b"development", b"other").replace(b"validation", b"other")
        a = analyze_csv(data, *PERIOD)
        b = analyze_csv(changed, *PERIOD)
        self.assertEqual(a["rows"], b["rows"])
        self.assertNotEqual(a["scope_sha256"], b["scope_sha256"])
