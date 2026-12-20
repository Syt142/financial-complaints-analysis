import csv
import hashlib
import json
import unittest

from complaints_analyzer.phase2 import ROOT, months
from complaints_analyzer.phase4 import CONFIG, MAX_BYTES, analyze_csv


def panel(*lines):
    return ("month,product,count\n" + "\n".join(lines) + "\n").encode("utf-8")


HISTORY = [f"{month},A,100" for month in months("2023-01", "2023-12")]


def january(data):
    return analyze_csv(data, "2024-01", "2024-01", 1)


class Phase4Tests(unittest.TestCase):
    def test_config_matches_frozen_model_and_scale(self):
        baseline = json.loads((ROOT / "configs/phase2.json").read_bytes())
        protocol = json.loads((ROOT / "configs/phase3.json").read_bytes())
        decision = json.loads((ROOT / "evidence_phase3/decision.json").read_bytes())
        self.assertEqual(CONFIG["model"], decision["selected"])
        self.assertEqual(CONFIG["window"], protocol["mad_window"])
        for field in ("window", "scale_floor", "mad_multiplier"):
            self.assertEqual(CONFIG[field], baseline[field])

    def test_all_216_scores_ranks_and_decisions_match_frozen_results(self):
        data = (ROOT / "evidence_phase2/panel.csv").read_bytes()
        with (ROOT / "evidence_phase3/scores.csv").open(encoding="utf-8-sig", newline="") as f:
            scores = [r for r in csv.DictReader(f) if r["model"] == "mad"]
        for split, start, end, limit, size, groups in [
            ("validation", "2023-01", "2024-12", 20, 144, 10),
            ("test", "2025-01", "2025-12", 10, 72, 6),
        ]:
            result = analyze_csv(data, start, end, limit)
            self.assertEqual(result["summary"], dict(scored=size, selected=limit, groups=groups,
                                                      skipped=0, products=6))
            self.assertEqual(result["input_sha256"], hashlib.sha256(data).hexdigest())
            expected = sorted((r for r in scores if r["split"] == split), key=lambda r: int(r["rank"]))
            self.assertEqual(len(expected), size)
            for actual, record in zip(result["rows"], expected):
                for key in ("product", "month"):
                    self.assertEqual(actual[key], record[key])
                for key in ("count", "rank", "score", "baseline"):
                    self.assertEqual(actual[key], float(record[key]))
                self.assertEqual(actual["selected"], record["selected"] == "True")

    def test_bom_quoted_label_reordered_columns_and_zero_mad(self):
        months_list = months("2023-01", "2024-01")
        data = "count,month,product\r\n" + "".join(
            f'{130 if m == "2024-01" else 100},{m},"测试,产品"\r\n' for m in reversed(months_list))
        row = january(data.encode("utf-8-sig"))["rows"][0]
        self.assertEqual(row["product"], "测试,产品")
        self.assertEqual(row["history"], [100] * 12)
        self.assertTrue(row["zero_mad"])
        self.assertEqual((row["scale"], row["score"]), (1, 30))

    def test_downward_or_equal_months_do_not_fill_budget(self):
        result = analyze_csv(panel(*HISTORY, "2024-01,A,100", "2024-02,A,0"),
                             "2024-01", "2024-02", 2)
        self.assertEqual(result["summary"]["scored"], 2)
        self.assertEqual(result["summary"]["selected"], 0)
        self.assertTrue(all(r["group_id"] is None for r in result["rows"]))

    def test_future_edit_cannot_change_prior_score_or_history(self):
        data = panel(*HISTORY, "2024-01,A,130", "2024-02,A,0")
        changed = data.replace(b"02,A,0", b"02,A,999999999")
        self.assertEqual(january(data)["rows"], january(changed)["rows"])

    def test_consecutive_selections_group_without_promoting_rank_four(self):
        data = panel(*HISTORY, "2024-01,A,140", "2024-02,A,120", "2024-03,A,101", "2024-04,A,130")
        result = analyze_csv(data, "2024-01", "2024-04", 3)
        self.assertEqual([r["group_id"] for r in result["rows"]], [1, 2, 1, None])
        self.assertEqual(result["summary"]["groups"], 2)
        self.assertEqual(result["summary"]["selected"], 3)

    def test_budget_tie_break_and_identical_months_for_different_products(self):
        other = [line.replace(",A,", ",B,") for line in HISTORY]
        data = panel(*other, *HISTORY, "2024-01,B,130", "2024-01,A,130")
        self.assertEqual(january(data)["rows"][0]["product"], "A")
        both = analyze_csv(data, "2024-01", "2024-01", 2)
        self.assertEqual(both["summary"]["groups"], 2)

    def test_absent_target_and_gap_block_only_affected_windows(self):
        current = panel(*HISTORY, "2024-02,A,140")
        result = analyze_csv(current, "2024-01", "2024-02", 1)
        self.assertEqual([s["code"] for s in result["skipped"]], ["missing_month", "missing_history"])
        self.assertIn("2024-01", result["skipped"][1]["reason"])
        self.assertFalse(result["rows"])
        later = panel(*HISTORY, *(f"{m},A,110" for m in months("2024-02", "2025-02")))
        recovered = analyze_csv(later, "2025-01", "2025-02", 1)
        self.assertEqual([r["month"] for r in recovered["rows"]], ["2025-02"])

    def test_new_label_cannot_borrow_old_history(self):
        result = january(panel(*HISTORY, "2024-01,新标签,99999"))
        self.assertEqual({s["product"]: s["code"] for s in result["skipped"]},
                         {"A": "missing_month", "新标签": "insufficient_history"})
        self.assertFalse(result["rows"])

    def test_partial_month_blocks_current_and_subsequent_history(self):
        lines = [f"{line},1" for line in HISTORY]
        data = ("month,product,count,complete\n" +
                "\n".join([*lines, "2024-01,A,99,0", "2024-02,A,101,1"])).encode()
        result = analyze_csv(data, "2024-01", "2024-02", 1)
        self.assertEqual([s["code"] for s in result["skipped"]],
                         ["incomplete_month", "incomplete_history"])
        self.assertFalse(result["rows"])

    def test_rejects_invalid_csv_without_echoing_untrusted_fields(self):
        for data in [b"", b"\xff", b"month,product,count\n", b"month,product\n",
                     b"month,product,count,count\n", b"month,product,count,narrative\n",
                     panel("2024-01,A"), panel('2024-01,"A,10'), panel("2024-13,A,1"),
                     panel("2024-01,A,1", "2024-01,A,2"), panel("2024-01,,1"),
                     panel("2024-01,=1+2,1"), panel("2024-01,PRIVATE\tDATA,1"),
                     b"month,product,count,complete\n2024-01,A,12,yes\n"]:
            with self.subTest(data=data), self.assertRaises(ValueError) as error:
                january(data)
            self.assertNotIn("PRIVATE", str(error.exception))

    def test_rejects_malformed_or_oversize_count(self):
        for value in ("", "-1", "+4", "1.0", "NaN", "1e2", " ", "1000000000"):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "非负整数"):
                january(panel(f"2024-01,A,{value}"))

    def test_rejects_invalid_calendar_and_budget(self):
        for start, end, budget in [("2023-12", "2023-01", 1), ("2020-01", "2023-01", 1),
                                   ("2023-01", "2023-01", True), ("2023-01", "2023-01", 0),
                                   ("2023-01", "2023-01", 101), ("2023-01", "2023-01", 3.5),
                                   ("2024-00", "2024-02", 1), ("1900-12", "1901-01", 1)]:
            with self.subTest(start=start, end=end, budget=budget), self.assertRaises(ValueError):
                analyze_csv(panel(*HISTORY), start, end, budget)

    def test_rejects_excess_data_before_expanding_calendar(self):
        with self.assertRaisesRegex(ValueError, "过大"):
            january(b"x" * (MAX_BYTES + 1))
        with self.assertRaisesRegex(ValueError, "产品标签"):
            january(panel(*(f"2024-01,P{n},1" for n in range(101))))


if __name__ == "__main__":
    unittest.main()
