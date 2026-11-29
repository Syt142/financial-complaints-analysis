"""Vector figures for the shared-budget comparison; inputs are frozen CSV rows."""
from reportlab.graphics.shapes import Circle, Drawing, Line, PolyLine, Rect, String
from reportlab.lib import colors


MODELS = ("mad", "seasonal", "iforest")
NAMES = {"mad": "滚动MAD", "seasonal": "上年同月", "iforest": "孤立森林", "mad6": "6个月MAD"}
FRACTIONS = (0.25, 0.5, 1.0, 2.0)
INK = colors.HexColor("#1D343B")
RULE = colors.HexColor("#CCD4D6")
PALETTE = dict(zip(MODELS, map(colors.HexColor, ("#24556E", "#975117", "#446E5B"))))
DASH = {"mad": None, "seasonal": [5, 2], "iforest": [1.4, 2]}


def label(d, x, y, s, anchor="start", bold=False, fill=INK):
    d.add(String(x, y, s, fontName="CN2B" if bold else "CN2", fontSize=10,
                 textAnchor=anchor, fillColor=fill))


def curves(width, summary):
    d = Drawing(width, 152)
    for i, model in enumerate(MODELS):
        x = 81 + 108*i
        d.add(Line(x, 142, x+20, 142, strokeColor=PALETTE[model], strokeWidth=1.8,
                   strokeDashArray=DASH[model]))
        label(d, x+25, 138, NAMES[model])
    for i, (split, title) in enumerate([("validation", "验证期"), ("test", "保留测试期")]):
        start = i*width/2 + 33
        end = (i+1)*width/2 - 22
        low, high = 26, 107
        def x(frac):
            return start+(end-start)*(frac-.25)/1.75
        def y(rate):
            return low+rate*(high-low)
        label(d, (start+end)/2, high+11, title, anchor="middle", bold=True)
        for tick in (0, .5, 1):
            d.add(Line(start, y(tick), end, y(tick), strokeColor=RULE, strokeWidth=.6))
            label(d, start-4, y(tick)-3, f"{int(tick*100)}%", anchor="end")
        for fraction in FRACTIONS:
            label(d, x(fraction), low-14, f"+{int(fraction*100)}%", anchor="middle")
        for model in MODELS:
            coords = [(x(f), y(float(summary[split, model, f]["rate"]))) for f in FRACTIONS]
            d.add(PolyLine([a for pt in coords for a in pt],strokeColor=PALETTE[model],
                           strokeWidth=1.5, strokeDashArray=DASH[model],fillColor=None))
            for xx, yy in coords:
                d.add(Circle(xx, yy, 2.3, strokeColor=PALETTE[model], strokeWidth=1,
                             fillColor=colors.white if model=="seasonal" else PALETTE[model]))
    return d


def debt_months(width, selected, observed):
    d = Drawing(width, 109)
    months = sorted({r["month"] for r in observed if r["split"]=="validation"})
    assert len(months) == 24
    left, right = 64, width-27
    dx = (right-left)/24
    cold = colors.HexColor("#E3E9EA")
    label(d,left+6*dx,94,"2023年",anchor="middle",bold=True)
    label(d,left+18*dx,94,"2024年",anchor="middle",bold=True)
    label(d,width-1,94,"个数",anchor="end")
    for j,m in enumerate(months):
        if j%2 == 0:
            label(d,left+(j+.5)*dx,12,m[-2:],anchor="middle")
    for i,model in enumerate(MODELS):
        marks = {r["month"] for r in selected if r["split"]=="validation" and
                 r["model"]==model and r["product"]=="Debt collection"}
        yy=71-19*i
        label(d,0,yy,NAMES[model],bold=True)
        for j,m in enumerate(months):
            d.add(Rect(left+j*dx+.5,yy-1,dx-1,10.5,strokeColor=None,
                       fillColor=PALETTE[model] if m in marks else cold))
        label(d,width-1,yy,str(len(marks)),anchor="end")
    d.add(Line(left+12*dx,27,left+12*dx,86,strokeColor=INK,strokeWidth=.8))
    return d
