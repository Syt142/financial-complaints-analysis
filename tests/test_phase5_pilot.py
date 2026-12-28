"""These are generated test inputs. No human responses are stored or assumed."""
from collections import Counter
import unittest

from scripts.phase5_pilot import ORDERS, build_cases, fingerprint, render, summarize


class PilotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = build_cases()

    def test_balance_and_distinct_equivalent_pairs(self):
        self.assertEqual(len(self.cases), 8)
        for i in range(4):
            a, b = self.cases[i], self.cases[i+4]
            self.assertEqual(a["label"], b["label"])
            self.assertNotEqual(a["answer"], b["answer"])
            self.assertEqual([(r["code"], len(r["targets"])) for r in a["sources"]],
                             [(r["code"], len(r["targets"])) for r in b["sources"]])
        for order in ORDERS.values():
            self.assertEqual(Counter(order), {"0": 4, "1": 4})
            self.assertTrue(all(order[i] != order[i+4] for i in range(4)))
            for arm in "01":
                self.assertEqual(sum(len(c["answer"]) for c, bit in zip(self.cases, order) if bit == arm), 6)
        self.assertTrue(all(a != b for a, b in zip(*ORDERS.values())))

    def test_template_is_self_contained_and_questions_are_reproducible(self):
        page = render(self.cases)
        self.assertIn(fingerprint(build_cases()), page)
        self.assertNotIn("/* CASES */", page)
        self.assertNotIn("/* WORKBENCH */", page)
        self.assertIn("default-src 'none'", page)
        for token in ["<script src", "fetch(", "localStorage", "XMLHttpRequest"]:
            self.assertNotIn(token, page)

    def fixture(self):
        return dict(sequence="A", digest=fingerprint(self.cases), answers=[
            dict(trial=i+1, selected=c["answer"][:], elapsed_ms=1000*i,
                 interrupted=ORDERS["A"][i] == "1")
            for i, c in enumerate(self.cases)])

    def test_omissions_false_positives_and_excluded_times(self):
        doc = self.fixture()
        doc["answers"][1]["selected"] = []
        doc["answers"][0]["selected"].append("2022-01")
        report = summarize(self.cases, doc)
        self.assertEqual(report["original"]["extra"], 1)
        self.assertEqual(report["impact"]["missed"], 2)
        self.assertEqual(report["impact"]["correct"], 3)
        self.assertEqual(report["original"]["median_ms"], 4000)
        self.assertIsNone(report["impact"]["median_ms"])

    def test_invalid_sessions_are_not_accepted(self):
        for field, value in [("elapsed_ms", -1), ("interrupted", "no"), ("selected", ["2022-13"]),
                             ("selected", ["2022-01"] * 2), ("trial", 42)]:
            doc = self.fixture()
            doc["answers"][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                summarize(self.cases, doc)
        for key, value in [("digest", "unknown"), ("answers", []), ("sequence", "Z")]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                summarize(self.cases, {**self.fixture(), key: value})
