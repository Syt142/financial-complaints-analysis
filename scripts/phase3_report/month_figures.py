"""Two compact, vector product-month figures for the cumulative course paper."""
import csv
import json
from itertools import groupby

from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String
from reportlab.lib import colors


INK = colors.HexColor("#17303A")
TEXT = colors.HexColor("#293E48")
BLUE = colors.HexColor("#2D6176")
LIGHT = colors.HexColor("#E7ECEF")
RULE = colors.HexColor("#ACB9BE")
ACCENT = colors.HexColor("#8E491F")
OLD = "Credit reporting, credit repair services, or other personal consumer reports"
NEW = "Credit reporting or other personal consumer reports"


def text(drawing, x, y, value, *, anchor="start", bold=False, color=INK):
    drawing.add(String(x, y, value, fontName="CN2B" if bold else "CN2",
                       fontSize=10, textAnchor=anchor, fillColor=color))


def line(drawing, x1, y1, x2, y2, color=RULE, weight=0.6):
    drawing.add(Line(x1, y1, x2, y2, strokeColor=color, strokeWidth=weight))


def box(drawing, x, y, width, height, fill):
    drawing.add(Rect(x, y, width, height, fillColor=fill, strokeColor=None))


def arrow(drawing, x, y):
    line(drawing, x-10, y, x+5, y, BLUE, 1)
    drawing.add(Polygon([x+7, y, x+2.5, y+2.5, x+2.5, y-2.5],
                        fillColor=BLUE, strokeColor=None))


def grouping_figure(width, panel):
    drawing = Drawing(width, 93)
    cols = [0.53*width, 0.72*width, 0.91*width]
    steps = [(.01, "读取每条投诉记录"), (.33, "取 UTC 收件年月与产品原标签"), (.78, "按两列分组计数")]
    for fraction, value in steps:
        text(drawing, width*fraction, 80, value, bold=True, color=BLUE)
    for fraction in (.275, .72):
        arrow(drawing, width*fraction, 84)
    line(drawing, 0, 72, width, 72, INK, 0.85)
    text(drawing, 4, 57, "产品（单位：条投诉记录）", bold=True)
    months = ["2024-05", "2024-06", "2024-07"]
    for col, month in zip(cols, months):
        text(drawing, col, 57, month, anchor="middle", bold=True)
    line(drawing, 0, 52, width, 52)
    for y, (product, name) in zip([36, 18], [
            ("Vehicle loan or lease", "车辆贷款或租赁"), ("Mortgage", "房贷")]):
        text(drawing, 4, y, name)
        for col, month in zip(cols, months):
            highlight = product == "Vehicle loan or lease" and month == "2024-06"
            if highlight:
                box(drawing, col-20, y-3, 40, 15, LIGHT)
            text(drawing, col, y, format(panel[(month, product)], ","), anchor="middle",
                 bold=highlight, color=BLUE if highlight else INK)
    line(drawing, 0, 11, width, 11, INK, 0.85)
    return drawing


def coverage_figure(width, months, products, counts):
    drawing = Drawing(width, 106)
    x0, x1 = 96, width-55
    cell_width = (x1-x0)/len(months)
    box(drawing, 0, 94, 12, 8, BLUE)
    text(drawing, 16, 93, "月表有记录")
    box(drawing, 103, 94, 12, 8, LIGHT)
    text(drawing, 119, 93, "月表无该标签")
    text(drawing, width-1, 93, "覆盖月数", anchor="end", bold=True)

    for month in [months[0], "2020-01", "2023-01", months[-1]]:
        boundary = x0+months.index(month)*cell_width+.5*cell_width
        anchor = "start" if month==months[0] else "end" if month==months[-1] else "middle"
        text(drawing, boundary, 77, month, anchor=anchor, color=TEXT)
        line(drawing, boundary, 75, boundary, 72, RULE)
    rows = [(66, "六类产品（各类）", products[0]),
            (49, "征信旧标签", OLD), (32, "征信新标签", NEW)]
    for y, name, product in rows:
        text(drawing, 0, y-4, name)
        mask = [(month, product) in counts for month in months]
        i = 0
        for present, group in groupby(mask):
            n = sum(1 for _ in group)
            box(drawing, x0+i*cell_width, y-4, n*cell_width, 9, BLUE if present else LIGHT)
            i += n
        text(drawing, width-1, y-4, f"{sum(mask)}/{len(months)}", anchor="end", bold=True)
    overlaps = [m for m in months if (m, OLD) in counts and (m, NEW) in counts]
    assert overlaps == ["2023-08"]
    month = overlaps[0]
    pos = x0+months.index(month)*cell_width
    drawing.add(Rect(pos-.3, 27, cell_width+.6, 28, strokeColor=ACCENT,
                     strokeWidth=.9, fillColor=None))
    line(drawing, pos+.5*cell_width, 27, pos+.5*cell_width, 21, ACCENT, .75)
    text(drawing, x0, 7,
         f"2023年8月两标签并存，旧标签 {counts[month, OLD]:,} 条，新标签 {counts[month, NEW]:,} 条。",
         color=ACCENT)
    return drawing


def build_month_figures(width, root):
    cfg = json.loads((root/"configs/phase2.json").read_text(encoding="utf-8"))
    with (root/"evidence/cross_tables.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["table"] == "month_product"
                and cfg["panel_start"] <= r["key_1"] <= cfg["panel_end"]]
    counts = {(r["key_1"], r["key_2"]): int(r["count"]) for r in rows}
    assert len(counts) == len(rows)
    with (root/"evidence_phase2/panel.csv").open(encoding="utf-8-sig", newline="") as f:
        records = list(csv.DictReader(f))
    panel = {(r["month"], r["product"]): int(r["count"]) for r in records}
    months = sorted({m for m,_ in counts})
    products = cfg["products"]
    labels = {p for _,p in counts if p}
    assert {p for p in labels if all((m,p) in counts for m in months)} == set(products)
    assert len(records) == len(panel) == len(months)*len(products) == 624
    assert all(panel[m,p] == counts[m,p] for m in months for p in products)
    return grouping_figure(width, panel), coverage_figure(width, months, products, counts)
