"""Local, retrospective review of aggregate counts. Each request stands alone."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re

from .phase2 import ROOT, months, score_point
from .phase3 import ranked_rows


CONFIG = json.loads((ROOT / "configs/phase4.json").read_text(encoding="utf-8"))
MAX_BYTES = CONFIG["max_bytes"]
WINDOW = CONFIG["window"]
REQUIRED = {"month", "product", "count"}
OPTIONAL = {"split", "complete"}


def _ordinal(month: str, field: str) -> int:
    if not isinstance(month, str) or not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", month):
        raise ValueError(f"{field}请使用 YYYY-MM 格式，例如 2024-01。")
    year, number = map(int, month.split("-"))
    if year < 1900:
        raise ValueError(f"{field}不能早于 1900-01。")
    return year * 12 + number - 1


def _calendar(start: str, end: str, budget: int) -> list[str]:
    left = _ordinal(start, "起始月")
    right = _ordinal(end, "结束月")
    if start < "1901-01":
        raise ValueError("起始月不能早于 1901-01，需留出历史窗口。")
    if right < left:
        raise ValueError("结束月不能早于起始月。")
    if right - left >= CONFIG["max_months"]:
        raise ValueError(f"一次最多复核 {CONFIG['max_months']} 个月。")
    if type(budget) is not int or not 1 <= budget <= CONFIG["max_budget"]:
        raise ValueError(f"复核名额须为 1 至 {CONFIG['max_budget']} 的整数。")
    first = left - WINDOW
    return months(f"{first // 12:04d}-{first % 12 + 1:02d}", end)


def _validate_product(product, line):
    if (not isinstance(product, str) or not product or product != product.strip()
            or len(product) > 120 or not product.isprintable()):
        raise ValueError(f"{line}产品名须为 1 至 120 个可见字符，首尾不能有空格。")
    if product.startswith(("=", "+", "-", "@")):
        raise ValueError(f"{line}产品名不能以电子表格公式符号开头。")


def _read_panel(data: bytes) -> tuple[dict[str, dict[str, int | None]], str]:
    """Absent keys indicate gaps. An explicit incomplete row is stored as None."""
    if not isinstance(data, bytes) or not data:
        raise ValueError("请选择包含产品月计数的非空 CSV 文件。")
    if len(data) > MAX_BYTES:
        raise ValueError(f"CSV 文件过大，最多 {MAX_BYTES // 1024} KiB。")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("无法读取文件，请另存为 UTF-8 编码的 CSV。") from exc
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    panel = {}
    try:
        header = next(reader, [])
        fields = set(header)
        if len(fields) != len(header):
            raise ValueError("CSV 表头有重复列，请每个字段只保留一列。")
        if not REQUIRED <= fields:
            raise ValueError("CSV 表头缺少必填列，请提供 month、product、count。")
        if fields - REQUIRED - OPTIONAL:
            raise ValueError("含额外列，仅接受 month、product、count 及可选的 split、complete。")
        declaration = "declared" if "complete" in fields else "undeclared"
        for index, values in enumerate(reader, 1):
            if index > CONFIG["max_records"]:
                raise ValueError(f"CSV 最多允许 {CONFIG['max_records']} 条记录。")
            line = f"第 {reader.line_num} 行"
            if len(values) != len(header):
                raise ValueError(f"{line}列数与表头不符，含逗号的产品名请加双引号。")
            row = dict(zip(header, values))
            product, month = row["product"], row["month"]
            _ordinal(month, line + "的 month ")
            _validate_product(product, line)
            if not re.fullmatch(r"[0-9]{1,9}", row["count"]):
                raise ValueError(f"{line}的 count 须为不超过 9 位的非负整数。")
            # Only a column absent from the entire header permits compatibility mode.
            complete = row["complete"] if declaration == "declared" else "1"
            if complete not in {"0", "1"}:
                raise ValueError(f"{line}的 complete 只能填 0（未完结）或 1（完整）。")
            series = panel.setdefault(product, {})
            if len(panel) > CONFIG["max_products"]:
                raise ValueError(f"一次最多分析 {CONFIG['max_products']} 个产品标签。")
            if month in series:
                raise ValueError(f"{line}存在重复产品月，请核对同一产品、同一月份的计数。")
            series[month] = int(row["count"]) if complete == "1" else None
    except csv.Error as exc:
        raise ValueError(f"第 {reader.line_num} 行 CSV 格式错误，请检查引号和字段长度。") from exc
    if not panel:
        raise ValueError("CSV 只有表头，请添加产品月记录。")
    return panel, declaration


def _coverage(panel, expected):
    observed = sorted(panel)
    if expected is None:
        return dict(status="unchecked", missing=[], unexpected=[], expected=[], observed=observed)
    if not isinstance(expected, list) or not 1 <= len(expected) <= CONFIG["max_products"]:
        raise ValueError("预期清单须包含 1 至 100 个产品原名。")
    for pos, product in enumerate(expected, 1):
        _validate_product(product, f"预期清单第 {pos} 项")
    if len(set(expected)) != len(expected):
        raise ValueError("预期产品清单有重复项。")
    missing = sorted(set(expected) - set(observed))
    unexpected = sorted(set(observed) - set(expected))
    status = "mismatch" if missing or unexpected else "matched"
    return dict(status=status, missing=missing, unexpected=unexpected,
                expected=sorted(expected), observed=observed)


def _abstention(series, first_month, month, past):
    if month not in series:
        return "missing_month", "缺少当月记录，请核对数据范围或产品名称。"
    if series[month] is None:
        return "incomplete_month", "当月尚未完结，请在月结后重新导入。"
    if past[0] < first_month:
        return "insufficient_history", f"该标签历史不足 {WINDOW} 个月，请核对起始时间或标签变更。"
    for previous in past:
        if previous not in series:
            return "missing_history", f"历史缺少 {previous}，请核对原表，不能自动填零。"
        if series[previous] is None:
            return "incomplete_history", f"历史月份 {previous} 尚未完结，请补齐后重试。"
    return None


def _group_selected(ranked, calendar, products):
    """Annotate the original top K. Missing or unselected months break a run."""
    groups = 0
    for product in products:
        previous_selected = False
        for month in calendar[WINDOW:]:
            row = ranked.get((month, product))
            if row is None or not row["selected"]:
                previous_selected = False
                continue
            if not previous_selected:
                groups += 1
            row["group_id"] = groups
            previous_selected = True
    return groups


def analyze_csv(data: bytes, start: str, end: str, budget: int, expected=None) -> dict:
    """Rank over the inclusive interval, using strictly prior months for scores."""
    calendar = _calendar(start, end, budget)
    panel, declaration = _read_panel(data)
    coverage = _coverage(panel, expected)
    products = coverage["observed"]
    rows, skipped = [], []
    # The scope is a cross-check. It never filters or fabricates observations.
    for product in coverage["missing"]:
        for month in calendar[WINDOW:]:
            skipped.append(dict(product=product, month=month, code="missing_product",
                                reason="整份表中缺少该预期产品，请向提供者核对清单及源表。"))
    for product in products:
        series = panel[product]
        first_month = min(series)
        for i in range(WINDOW, len(calendar)):
            month = calendar[i]
            past = calendar[i - WINDOW:i]
            issue = _abstention(series, first_month, month, past)
            if issue:
                code, reason = issue
                skipped.append(dict(month=month, product=product, code=code, reason=reason))
                continue
            history = [series[m] for m in past]
            count = series[month]
            point = score_point(count, history, CONFIG["scale_floor"], CONFIG["mad_multiplier"])
            rows.append(dict(month=month, product=product, count=count, history=history,
                             history_start=past[0], history_end=past[-1],
                             group_id=None, **point))

    ranked = ranked_rows(rows, budget)
    groups = _group_selected(ranked, calendar, products)
    result = list(ranked.values())
    summary = dict(scored=len(result), selected=sum(r["selected"] for r in result),
                   groups=groups, skipped=len(skipped), products=len(products))
    fingerprint = hashlib.sha256(data).hexdigest()
    scope = [fingerprint, start, end, budget, CONFIG["model_version"], coverage["expected"]]
    scope_bytes = json.dumps(scope, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return dict(start=start, end=end, budget=budget, summary=summary, rows=result,
                skipped=skipped, input_sha256=fingerprint, completeness=declaration,
                coverage=coverage, scope_sha256=hashlib.sha256(scope_bytes).hexdigest(),
                model_version=CONFIG["model_version"])
