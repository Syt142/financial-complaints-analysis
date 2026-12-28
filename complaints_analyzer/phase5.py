"""Explain only unscored product months. Never change the original ranking."""
import csv
import io

from .phase4 import WINDOW, _calendar, _read_panel, analyze_csv


def analyze_with_impact(data: bytes, start: str, end: str, budget: int, expected=None):
    result = analyze_csv(data, start, end, budget, expected)
    impact = dict(sources=[], unresolved=[], affected=0, links=0)
    result["impact"] = impact
    if not result["skipped"]:
        return result

    # Deliberately isolate the baseline. The extra parse is included in the benchmark.
    panel, _ = _read_panel(data)
    first = {name: min(series) for name, series in panel.items()}
    calendar = _calendar(start, end, budget)
    windows = {calendar[i]: calendar[i - WINDOW:i + 1] for i in range(WINDOW, len(calendar))}
    grouped = {}
    for entry in result["skipped"]:
        product, target = entry["product"], entry["month"]
        window = windows[target]
        if product not in panel or window[0] < first[product]:
            # No reliable start date. Do not infer months before this label appeared.
            impact["unresolved"].append(dict(product=product, month=target, code=entry["code"]))
            continue
        series = panel[product]
        blockers = [m for m in window if series.get(m) is None]
        if not blockers:
            raise ValueError("待查原因与月表不符，请暂停并复核数据。")
        for month in blockers:
            code = "incomplete" if month in series else "missing"
            item = grouped.setdefault((product, month), dict(
                product=product, month=month, code=code, targets=[], alone=[]))
            item["targets"].append(target)
            if len(blockers) == 1:
                item["alone"].append(target)
        impact["affected"] += 1
        impact["links"] += len(blockers)
    impact["sources"] = [grouped[k] for k in sorted(grouped)]
    return result


def impact_csv(result):
    """One row per dependency or unresolved target, keyed to the same input scope."""
    buf = io.StringIO(newline="")
    writer = csv.writer(buf)
    writer.writerow(["product", "source_month", "code", "target_month", "sole_blocker",
                     "input_sha256", "scope_sha256"])
    suffix = (result["input_sha256"], result["scope_sha256"])
    for item in result["impact"]["sources"]:
        for target in item["targets"]:
            writer.writerow([item["product"], item["month"], item["code"], target,
                             int(target in item["alone"]), *suffix])
    for item in result["impact"]["unresolved"]:
        writer.writerow([item["product"], "", item["code"], item["month"], "", *suffix])
    return buf.getvalue().encode("utf-8-sig")
