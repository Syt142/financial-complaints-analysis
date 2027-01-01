"""A4 individual report. Rebuild from Git-tracked aggregates, audit and live UI records."""
from fractions import Fraction
from math import isclose
from html import escape,unescape
from pathlib import Path
import argparse
import csv
import json
import re
import shutil
import textwrap

from reportlab.graphics import renderPDF,renderSVG
from reportlab.graphics.shapes import Circle,Drawing,Line,Polygon,Rect,String
from reportlab.lib.colors import HexColor,white
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph,Table,TableStyle
from verify_phase5 import verify
from phase5_single_repair import export as export_repairs
from phase5_study import timing_stats
from phase5_window_proof import export as export_proof
from phase5_rank_check import export as export_ranks

ROOT=Path(__file__).resolve().parents[1]
E=ROOT/"evidence_phase5"
REPO="https://github.com/Syt142/financial-complaints-analysis"
CODE="8eb61774a56b16ccfdf7a812a531db7dc6064ecb"
PLAN="7f72ff89a05a38d25d32e4307c5680a2884d1f9f"
TAG="phase-5-submission"
NAME="85263225孙永滔_phase5_report.pdf"
TITLE="金融产品月度投诉量的异常增长识别研究"
SUB="从增长检出到缺月复核的个人研究总结"
W,H=A4
L=59
B=W-2*L
# One line of Windows SimSun at 10.5 pt: hhea ascent 220, descent -36, line gap 36.
S=10.5
LINE=S*292/256
INK,T,RED,GRAY,RULE,PALE,LIGHT=map(HexColor,("#142B37","#006259","#A34621","#3F5661","#B8C8CB","#E9F3F1","#F3F6F7"))


def rows(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))


def link(label,url):
    return f'<link href="{url}" color="#006259">{label}</link>'


def src(label,path):
    return link(label,REPO+"/blob/"+CODE+"/"+path)


def revised(label,path):
    return link(label,REPO+"/blob/"+TAG+"/"+path)


def ev(name):
    return src(name,"evidence_phase5/"+name)


def md(text):
    text=re.sub(r'<link href="([^"]+)"[^>]*>(.+?)</link>',r'[\2](\1)',text)
    return unescape(text.replace("<br/>","\n\n").replace("<b>","**").replace("</b>","**"))


def txt(d,x,y,s,size=S,c=INK,align="start",bold=False):
    d.add(String(x,y,str(s),fontName="Hei" if bold else "Song",fontSize=size,fillColor=c,textAnchor=align))


def line(d,x,y,u,v,c=RULE,w=.6):
    d.add(Line(x,y,u,v,strokeColor=c,strokeWidth=w))


def box(d,x,y,w,h,c):
    d.add(Rect(x,y,w,h,fillColor=c,strokeColor=None))


class Paper:
    def __init__(self,out):
        self.out=out
        out.mkdir(exist_ok=True,parents=True)
        self.doc=Canvas(str(out/NAME),pagesize=A4,invariant=1)
        self.doc.setTitle(TITLE+"——"+SUB)
        self.doc.setAuthor("孙永滔")
        self.doc.setSubject("阶段五　个人总结、受控评估与系统部署")
        self.page=0
        self.left=[]
        self.md=[]

    def start(self,heading):
        d=self.doc
        if self.page:
            self.left.append(round(self.y-57,1))
            d.showPage()
        self.page+=1
        d.bookmarkPage("sec"+str(self.page))
        d.addOutlineEntry(heading,"sec"+str(self.page))
        self.y=H-61
        d.setFont("Song",S)
        d.setFillColor(GRAY)
        d.drawString(L,H-41,"孙永滔　85263225" if self.page==1 else TITLE)
        d.drawRightString(W-L,H-41,"阶段五　个人报告")
        d.setStrokeColor(RULE)
        d.setLineWidth(.55)
        d.line(L,H-49,W-L,H-49)
        d.setStrokeColor(T)
        d.setLineWidth(1.4)
        d.line(L,H-49,L+35,H-49)
        d.drawCentredString(W/2,33,str(self.page))

    def p(self,s,size=S,lead=LINE,indent=True,before=0,after=6,bold=False,color=INK,center=False,prefix="",font="Song"):
        # Keep the same type sizes and single leading. Only adjust spacing around blocks.
        if self.page in (2, 3, 4, 5, 6):
            cap = {2: 5.1, 3: 4.1, 4: 3.0, 5: 4.55, 6: 2.85}[self.page]
            before = min(before, cap)
            after = min(after, cap)
        style=ParagraphStyle("text",fontName="Hei" if bold else font,fontSize=size,leading=lead,
                             wordWrap="CJK",firstLineIndent=(size*2 if indent else 0),rightIndent=0 if center or font!="Song" else 8,
                             alignment=1 if center else 0,textColor=color)
        item=Paragraph(s,style)
        self.y-=item.wrap(B,1000)[1]+before
        item.drawOn(self.doc,L,self.y)
        self.y-=after
        self.md.append(prefix+md(s))

    def h(self,s,sub=False):
        self.p(s,12 if sub else 14.3,15 if sub else 18,False,before=6 if self.y<H-65 else 0,
               after=6,bold=True,color=T if sub else INK,prefix="### " if sub else "## ")

    def equation(self, expression, number):
        """Set selectable mathematics with a separate right-aligned equation number."""
        face = "Reference" if "Reference" in pdfmetrics.getRegisteredFontNames() else "Times-Roman"
        self.y -= 25
        c = self.doc
        c.setFillColor(LIGHT)
        c.rect(L, self.y + 2, B, 22, fill=1, stroke=0)
        c.setFillColor(INK)
        c.setFont(face, 12)
        c.drawCentredString(W/2, self.y + 9, expression)
        c.setFillColor(T)
        c.setFont(face, 11)
        c.drawRightString(W - L - 8, self.y + 9, f"({number})")
        self.md.append(f"{expression}　({number})")
        self.y -= 2

    def note(self,s):
        self.p(s,indent=False,color=GRAY,after=5)

    def table(self,title,headers,data,widths,pad=3.3,centers=(),accent=()):
        self.p(title,indent=False,bold=True,before=3,after=5,center=True)
        grid=[]
        for i,row in enumerate([headers]+data):
            cells=[]
            for j,value in enumerate(row):
                style=ParagraphStyle("cell",fontName="Song" if i else "Hei",fontSize=S,leading=LINE,
                             textColor=INK if i else T,alignment=1 if j in centers else 0,wordWrap="CJK")
                cells.append(Paragraph(escape(str(value)),style))
            grid.append(cells)
        tab=Table(grid,colWidths=[w*B/sum(widths) for w in widths])
        fmt=[("BACKGROUND",(0,0),(-1,0),PALE),("LINEABOVE",(0,0),(-1,0),.85,T),
             ("LINEBELOW",(0,0),(-1,-2),.4,RULE),("LINEBELOW",(0,-1),(-1,-1),.75,T),
             ("VALIGN",(0,0),(-1,-1),"MIDDLE"),("LEFTPADDING",(0,0),(-1,-1),5),
             ("RIGHTPADDING",(0,0),(-1,-1),5),("TOPPADDING",(0,0),(-1,-1),pad),
             ("BOTTOMPADDING",(0,0),(-1,-1),pad)]
        for r in accent:
            fmt.append(("BACKGROUND",(0,r),(-1,r),LIGHT))
        tab.setStyle(TableStyle(fmt))
        self.y-=tab.wrap(B,1200)[1]
        tab.drawOn(self.doc,L,self.y)
        self.y-=3 if self.page==6 else 7
        self.md.append("\n".join("| "+" | ".join(map(str,row))+" |" for row in [headers,["---"]*len(headers),*data]))

    def fig(self,n,title,d):
        if isinstance(d,str):
            name=d
            img=ImageReader(str(E/d))
            w,h=img.getSize()
            self.y-=B*h/w+3
            self.doc.drawImage(img,L,self.y,B,B*h/w,mask="auto")
            shutil.copyfile(E/d,self.out/d)
        else:
            name=f"figure{n}.svg"
            svg=self.out/name
            renderSVG.drawToFile(d,str(svg))
            xml=svg.read_text(encoding="utf-8")
            xml=xml.replace("<title>...</title>",f"<title>图{n}</title>")
            xml=xml.replace("<desc>...</desc>",f"<desc>{escape(title)}</desc>")
            xml=xml.replace("font-family: Song;","font-family: SimSun, serif;")
            xml=xml.replace("font-family: Hei;","font-family: SimHei, sans-serif;")
            svg.write_text(xml,encoding="utf-8",newline="\n")
            self.y-=d.height+3
            renderPDF.draw(d,self.doc,L,self.y)
        cap=f"图{n}　{title}"
        self.p(cap,indent=False,bold=True,before=4,after=7,center=True)
        self.md[-1]=f"![{cap}]({name})"

    def code(self,n,title,path,first,last):
        raw=(ROOT/path).read_text(encoding="utf-8").splitlines()[first-1:last]
        s=textwrap.dedent("\n".join(raw))
        label=src(f"{Path(path).name}　L{first}–{last}",path+f"#L{first}-L{last}")
        self.p(f"代码{n}　{title}　　 "+label,indent=False,before=2,after=4,bold=True)
        c=self.doc
        height=len(raw)*LINE+11
        self.y-=height
        c.setFillColor(LIGHT)
        c.rect(L,self.y,B,height,stroke=0,fill=1)
        c.setFillColor(T)
        c.rect(L,self.y,1.7,height,stroke=0,fill=1)
        for i,r in enumerate(s.splitlines()):
            y=self.y+height-14.5-i*LINE
            c.setFont("Mono",S)
            c.setFillColor(GRAY)
            c.drawRightString(L+24,y,str(first+i))
            c.setFillColor(INK)
            assert pdfmetrics.stringWidth(r,"Mono",S)<B-32,r
            c.drawString(L+30,y,r)
        self.y-=7
        self.md.append(chr(96)*3+"python\n"+s+"\n"+chr(96)*3)

    def finish(self):
        self.left.append(round(self.y-57,1))
        self.doc.save()
        (self.out/"报告5_可编辑稿.md").write_text("\n\n".join(self.md)+"\n",encoding="utf8")
        print("Bottom margin surplus in points",self.left)
        if self.page!=6 or min(self.left)<0:
            raise ValueError("Six-page layout or margin error")


def flow():
    d=Drawing(B,83)
    block=(B-39)/4
    for i,(a,b,c) in enumerate([
        ("逐条读取","16,545,376条投诉","UTC收件月及原名"),
        ("建立面板","6类 × 104个月","共624个产品月"),
        ("判断能否评分","当月与前12个月","逐月核对可用性"),
        ("分开交接","可评项按得分排序","待查项追溯源月")]):
        x=i*(block+13)
        box(d,x,22,block,59,PALE if i==3 else LIGHT)
        txt(d,x+block/2,66,a,11,T,"middle",True)
        txt(d,x+block/2,49,b,S,INK,"middle")
        txt(d,x+block/2,33,c,S,INK,"middle")
        if i<3:
            edge=x+block
            line(d,edge+1,51,edge+11,51,T,1)
            d.add(Polygon([edge+12,51,edge+8,54,edge+8,48],fillColor=T,strokeColor=None))
    txt(d,B/2,5,"示例　2024年6月车辆贷款或租赁的946条投诉，汇总成月表中的一行。",S,GRAY,"middle")
    return d


def dependency(example):
    """Draw a selectable explanation of the case verified against the program output."""
    assert (example["deleted"],example["links"],example["pending"])==("2022-05|2022-09","6","3")
    d=Drawing(B,78)
    box(d,0,0,B,78,LIGHT)
    box(d,0,55,B,23,PALE)
    centers=(77,180,261,342,426)
    for x,label in zip(centers,("车辆贷款或租赁","2023年1月","2月","3月","单补恢复")):
        txt(d,x,62,label,S,T,"middle",True)
    for y,src_month,num in [(36,"2022年5月",593),(11,"2022年9月",740)]:
        txt(d,centers[0],y,f"{src_month}（{num}条）",S,INK,"middle")
        for x in centers[1:4]:
            d.add(Circle(x-18,y+3,2.3,strokeColor=None,fillColor=RED))
            txt(d,x+4,y,"受阻",S,RED,"middle")
        txt(d,centers[-1],y,"0项",S,INK,"middle")
    line(d,10,27,B-10,27)
    return d


def triangle(repairs):
    d=Drawing(B,171)
    cells={}
    for r in repairs:
        pair=tuple(int(r[k][-2:]) for k in ("earlier_gap","later_gap"))
        cells.setdefault(pair,[]).append(r["restored_if_later"])
    assert len(cells)==66 and all(len(v)==12 and len(set(v))==1 for v in cells.values())
    txt(d,0,156,"较早月",S,GRAY)
    txt(d,141,156,"较晚月（上年月份）",S,GRAY,"middle")
    for j in range(2,13):
        txt(d,55+(j-2)*17,140,j,S,INK,"middle")
    colors=[LIGHT,HexColor("#C6E7E1"),T]
    for i in range(1,12):
        y=127-(i-1)*12
        txt(d,32,y-3.8,i,S,INK,"end")
        for j in range(i+1,13):
            x=55+(j-2)*17
            value=cells[i,j][0]
            box(d,x-7.5,y-5.4,15,11,colors[value])
            txt(d,x,y-3.6,value,S,white if value==2 else (T if value else GRAY),"middle",True)
    line(d,248,2,248,166)
    txt(d,263,154,"单补较晚缺月后，可恢复几项评分？",S,INK,"start",True)
    for v in (0,1,2):
        y=129-v*25
        count=sum(group[0]==v for group in cells.values())
        box(d,263,y-2,16,12,colors[v])
        txt(d,271,y-.1,v,S,white if v==2 else INK,"middle",True)
        txt(d,287,y,f"{count}种组合 × 12组 ＝ {count*12}例",S,INK)
    txt(d,263,53,"每种组合对应6类产品、2个年份。",S,GRAY)
    txt(d,263,34,"能恢复评分的有132＋120＝252例。",S,T,"start",True)
    txt(d,263,15,"恢复量为132×1＋120×2＝372项次。",S,T,"start",True)
    return d


def mixed():
    d=Drawing(B,100)
    centers=(245,335,425)
    txt(d,2,86,"待补数据与单项补正效果",S,GRAY)
    for x,m in zip(centers,("2023年1月","2月","3月")):
        txt(d,x,86,m,S,GRAY,"middle")
    for i,(title,vals) in enumerate([("上年2月缺行",("阻塞","阻塞","已移出窗口")),
             ("当年1月数据未结",("阻塞","阻塞","阻塞")),
             ("仅补回上年2月",("仍待查","仍待查","仍待查")),
             ("仅确认并补齐当年1月",("仍待查","仍待查","恢复评分"))]):
        y=68-i*19
        if i==2:
            line(d,0,y+10,B,y+10)
        txt(d,2,y-4,title,S,INK,"start",i>=2)
        for x,s in zip(centers,vals):
            c=T if s=="恢复评分" else RED if s=="阻塞" else GRAY
            box(d,x-43,y-8,86,16,PALE if c==T else HexColor("#FBF1E9") if c==RED else LIGHT)
            txt(d,x,y-4,s,S,c,"middle",s=="恢复评分")
    return d


def trend(replay):
    d=Drawing(B,150)
    left,right=40,B-10
    dx=(right-left)/12
    for v in (0,.1,.2,.3):
        y=27+v*340
        txt(d,left-7,y-4,f"{v:.2f}",S,GRAY,"end")
        line(d,left,y,right,y,RED if v==.1 else RULE,1 if v==.1 else .45)
    for j in [4,8]:
        line(d,left+dx*j,25,left+dx*j,130,RULE,.5)
    prev=None
    for i,r in enumerate(replay):
        x=left+dx*(i+.5)
        v=float(r["tv"])
        y=27+340*v
        if prev:
            line(d,*prev,x,y,T,1.55)
        d.add(Circle(x,y,3,strokeColor=None,fillColor=RED if i==5 else T))
        txt(d,x,12,r["period"] if i%4==0 else "Q"+str(i%4+1),S,GRAY,"middle")
        if i in (0,4,5,8,11):
            lbl=f"{v:.3f}"
            if i==5:
                lbl="首次复评 "+lbl
            txt(d,x-(6 if i==5 else 0),y+({0:14,5:15,8:14}.get(i,10)),lbl,S,RED if i==5 else T,"middle",True)
        prev=x,y
    txt(d,5,139,"六类产品份额的总变差距离（TV）",S,INK,"start",True)
    txt(d,right-2,46,"预设关注线 0.10",S,RED,"end")
    return d


def check_report_claims(scores, hits, cases, cost):
    """Check the paper's derived counts against individual records before rendering."""
    trials = [r for r in rows(ROOT/"evidence_phase3/trials.csv") if float(r["fraction"]) == .25]
    for split, distinct, size in (("validation", 108, 144), ("test", 68, 72)):
        reference = None
        for model in ("mad", "seasonal", "iforest"):
            subset = [r for r in trials if r["split"] == split and r["model"] == model]
            paired = {(r["seed"], r["trial"]): (r["product"], r["month"], r["added"]) for r in subset}
            assert len(subset) == len(paired) == 200
            assert len(set(v[:2] for v in paired.values())) == distinct
            assert reference is None or reference == paired
            reference = paired
            assert sum(r["hit"] == "True" for r in subset) == hits[split, model]
            if model == "mad":
                before = [r for r in subset if r["baseline_selected"] == "True"]
                assert len(before) == (27 if split == "validation" else 29)
                assert all(r["hit"] == "True" for r in before)
                assert sum(r["hit"] == "True" and r["baseline_selected"] == "False"
                           for r in subset) == 67
        ranked = sorted((r for r in scores if r["split"] == split),
                        key=lambda r: (-Fraction(r["exact_score"]), r["month"], r["product"]))
        assert len(ranked) == size and all(int(r["rank"]) == i for i, r in enumerate(ranked, 1))
    pairs = [(float(r["score"]), float(r["reference_score"])) for r in scores]
    assert all(isclose(a, b, rel_tol=1e-12, abs_tol=1e-12) for a, b in pairs)
    assert sum(a != b for a, b in pairs) == 59
    assert format(max(abs(a-b) for a, b in pairs), ".2e") == "1.14e-13"

    assert len(cases) == 3312 and all(r["same_output"] == "1" for r in cases)
    assert sum(r["horizon"] == "3" for r in cases) == 936
    extra = [r for r in cases if r["horizon"] == "3" and r["first_exact"] == "0"]
    assert len(extra) == 540 and all(r["first_left"] == "3" and r["map_left"] == "0" for r in extra)
    quarter = [r for r in cases if r["horizon"] == "3" and r["gaps"] == "2"]
    groups = {(r["year"], r["product"]) for r in quarter}
    assert len(groups) == 12
    for key in groups:
        group = [r for r in quarter if (r["year"], r["product"]) == key]
        assert len(group) == 66 and sum(int(r["first_exact"]) for r in group) == 21
        assert all(r["map_exact"] == "1" for r in group)
    blocks = cost["block_median_ms"]
    assert json.loads((ROOT/"configs/phase5.json").read_bytes())["timing"]["provisional_max_p95_ms"] == 1000
    assert len(blocks) == 6 and [round(f(blocks), 2) for f in (min, max)] == [1.78, 1.88]
    rerun_dir = ROOT/"docs/phase5_acceptance"
    rerun = json.loads((rerun_dir/"cost.json").read_bytes())
    observed = rows(rerun_dir/"latency.csv")
    assert rerun["plan_sha256"] == cost["plan_sha256"] and len(observed) == 60
    assert all(int(r["pair"]) == i+1 and r["first"] == ("on" if i%2 else "off")
               for i, r in enumerate(observed))
    timings = [{k: float(r[k]) for k in ("on_ms", "off_ms", "on_bytes", "off_bytes")}
               for r in observed]
    assert all(rerun[k] == v for k, v in timing_stats(timings, 6).items())
    audits = {r["case"]: r for r in rows(E/"audit.csv")}
    assert all(audits[name]["passed"] == "True" for name in
               ("formula_label", "unexpected_field", "single_repair", "recovery"))
    assert [audits[k]["observed"] for k in ("overlap", "dense_13")] == ["2/3/5/0", "13/3/36/0"]

    monitor = {(r["scenario"], r["period"]): r for r in rows(E/"monitor.csv")}
    original = monitor["replay", "2023Q1"]
    doubled = monitor["double_all", "2023Q1"]
    assert original["total"] == "48173" and doubled["total"] == "96346" and original["tv"] == doubled["tv"]
    assert round(float(monitor["shock", "2023Q1"]["tv"]), 3) == .299
    sequence = [monitor["interruption", f"2024Q{q}"] for q in range(1, 5)]
    assert [(r["streak"], r["action"]) for r in sequence] == [
        ("1", "watch"), ("0", "pause"), ("1", "watch"), ("2", "review")]
    for r in sequence[2:]:
        clean = monitor["replay", r["period"]]
        assert r["status"] == "ready" and all(r[k] == clean[k] for k in ("total", "tv"))
    return rerun


def verify_subgroups_and_rounds(gaps, cases):
    """Compare the two 72-row records and match residual inputs to recorded single gaps."""
    def keyed(records):
        keyed_counts = {(r["product"], r["gap"]): int(r["zero_changed_scores"])
                        for r in records}
        assert len(records) == len(keyed_counts) == 72
        return keyed_counts

    observed = keyed(gaps)
    assert observed == keyed(rows(ROOT/"evidence_phase4/independent_gaps.csv"))
    by_product = {}
    for product in {key[0] for key in observed}:
        changes = [observed[product, f"2022-{month:02}"] for month in range(1, 13)]
        by_product[product] = (sum(n > 0 for n in changes), sum(changes))
    assert by_product == {
        "Debt collection": (11, 56), "Vehicle loan or lease": (11, 54),
        "Checking or savings account": (11, 53), "Mortgage": (11, 44),
        "Money transfer, virtual currency, or money service": (9, 25),
        "Student loan": (6, 21),
    }
    assert sum(n > 0 for n in observed.values()) == 59 and sum(observed.values()) == 253

    # Count a request per round. No second human exchange was timed or observed.
    quarter = [r for r in cases if r["horizon"] == "3"]
    singles = {(r["year"], r["product"], r["deleted"]): r
               for r in quarter if r["gaps"] == "1"}
    extra = [r for r in quarter if r["first_exact"] == "0" and r["map_exact"] == "1"]
    assert len(extra) == 540
    matched = set()
    for case in extra:
        assert case["first_hits"] == "1" and case["map_hits"] == "2"
        assert case["first_left"] == "3" and case["map_left"] == "0"
        remaining, = set(case["deleted"].split("|")) - set(case["disclosed"].split("|"))
        key = case["year"], case["product"], remaining
        single = singles[key]
        assert single["disclosed"] == remaining and single["first_left"] == "0"
        matched.add(key)
    assert len(matched) == 108


def article(a):
    verify(E)
    p,h,n,t,f=a.p,a.h,a.note,a.table,a.fig
    cases=rows(E/"cases.csv")
    summary={(int(r["gaps"]),int(r["horizon"])):r for r in rows(E/"comparison.csv")}
    primary=summary[2,3]
    cost=json.loads((E/"cost.json").read_bytes())
    audit=json.loads((E/"audit.json").read_bytes())
    replay=[r for r in rows(E/"monitor.csv") if r["scenario"]=="replay"]
    panel=rows(ROOT/"evidence_phase2/panel.csv")
    counts={(r["product"],r["month"]):int(r["count"]) for r in panel}
    assert sum(counts.values())==1698605 and len(counts)==624
    car="Vehicle loan or lease"
    assert [counts[car,m] for m in ("2022-05","2022-09","2024-06")]==[593,740,946]
    source=json.loads((ROOT/"evidence/full_run.json").read_bytes())
    assert source["rows"]==16545376 and len(source["columns"])==16
    monthly={(r["key_2"],r["key_1"]):int(r["count"])
             for r in rows(ROOT/"evidence/cross_tables.csv") if r["table"]=="month_product"}
    assert all(monthly[key]==n for key,n in counts.items())
    assert sorted(n for (pname,mo),n in monthly.items()
                  if mo=="2023-08" and pname.startswith("Credit reporting"))==[20736,77311]
    validation=sum(n for (pr,mo),n in monthly.items() if "2023"<=mo[:4]<="2024")
    covered=sum(n for (pr,mo),n in counts.items() if "2023"<=mo[:4]<="2024")
    assert round(100*covered/validation,2)==11.25
    prior_gap=rows(ROOT/"evidence_phase4/gap_cross.csv")
    assert sum(int(r["trials"]) for r in prior_gap)==72
    assert any([r[k] for k in ("score_changed","membership_changed","trials","changed_scores")]
               ==["1","0","40","150"] for r in prior_gap)
    example=next(r for r in cases if r["product"]==car and r["horizon"]=="3"
                 and r["deleted"]=="2022-05|2022-09")
    assert [example[k] for k in ("disclosed","pending","links","first_left","map_left")]==[
        "2022-05","3","6","3","0"]
    for method,expected in (("first",252),("map",792)):
        assert sum(r[method+"_left"]=="0" for r in cases
                   if r["horizon"]=="3" and r["gaps"]=="2")==expected
    assert sum(audit["monitor"]["reference_counts"].values())==150426
    assert audit["monitor"]["sensitivity"]["0.15"]=="2024Q3"
    assert audit["monitor"]["sensitivity"]["0.20"]=="2025Q1"
    assert [int(primary[k]) for k in ("trials","first_exact","map_exact","calendar_exact","first_left",
                                      "map_left","map_wins","first_wins")]==[792,252,792,792,1620,0,540,0]
    assert audit["monitor"]["first_review"]=="2024Q2" and audit["passed"]==21
    log=(E/"run_log.txt").read_text(encoding="utf8")
    assert "PYCHARM_HOSTED=1" in log and "Ran 99 tests" in log
    repairs=export_repairs(a.out/"single_repair.csv")
    windows=export_proof(a.out/"window_proof.csv",a.out/"single_repair.csv")
    export_ranks(a.out/"rank_check.csv")
    shutil.copyfile(E/"impact.png",a.out/"impact.png")
    phase4=ROOT/"evidence_phase4"
    check=rows(phase4/"independent_scores.csv")
    assert len(check)==216 and all(r["matched"]=="True" for r in check)
    ranking={(r["product"],r["month"]):int(r["rank"]) for r in check if r["split"]=="validation"}
    assert [ranking[car,m] for m in ["2023-01","2023-02"]]==[4,11]
    changed=rows(phase4/"mixed_selected.csv")
    assert [ranking[r["product"],r["month"]] for r in changed[-2:]]==[21,22]
    assert [r["rank"] for r in changed[-2:]]==["19","20"]
    gaps=rows(phase4/"gaps.csv")
    verify_subgroups_and_rounds(gaps, cases)
    assert [sum(int(r[k]) for r in gaps) for k in
            ["abstained","original_top_affected","zero_changed_scores"]]==[468,67,253]
    omission=rows(phase4/"coverage.csv")
    assert len(omission)==6 and all(r["unchecked_pending"]=="0" and
                                   r["checked_pending"]=="24" for r in omission)
    assert counts[car,"2022-02"]==741 and counts[car,"2023-01"]==1505
    prior=rows(ROOT/"evidence_phase3/summary.csv")
    hits={(r["split"],r["model"]):int(r["hits"]) for r in prior if float(r["fraction"])==.25}
    strength=rows(ROOT/"evidence_phase2/injection_summary.csv")
    assert [int(r["hits"]) for r in strength]==[94,153,190,200]
    assert [strength[0][k] for k in ("already_selected","newly_selected")]==["27","67"]
    assert len(rows(ROOT/"evidence_phase2/injection_trials.csv"))==800
    assert [hits["validation",m] for m in ("mad","seasonal","iforest","mad6")]==[94,37,60,117]
    assert [hits["test",m] for m in ("mad","seasonal","iforest")]==[96,93,63]
    assert sum(int(r["count"]) for r in panel if r["month"][:4]=="2022")==150426

    rerun = check_report_claims(check, hits, cases, cost)

    a.start("研究问题与个人贡献")
    p(TITLE,19.4,25,False,after=4,bold=True,center=True,prefix="# ")
    p("——"+SUB,13,17,False,after=7,center=True)
    p("孙永滔　　85263225　　2026年12月28日",11.4,15,False,bold=True,after=8,center=True)
    n("项目仓库　"+link("github.com/Syt142/financial-complaints-analysis",REPO)
      +"　　提交标签　"+link(TAG,REPO+"/tree/"+TAG)
      +"<br/>阶段五　创新、部署与最终综合　　 实验方案　"+link(PLAN[:7],REPO+"/tree/"+PLAN)
      +"　　 程序与原始实测　"+link(CODE[:7],REPO+"/tree/"+CODE))
    p("<b>摘　要　</b>排满复核名额时，历史缺行仍可能使应查月份失去评分资格。我从增长检出与缺月处理两方面检验名单。对25%模拟增长，滚动MAD在验证期和保留期分别命中94/200和96/200次。完整输入下216项复算名次一致。误填零时，72轮中有40轮前20名成员未变而得分改变。对同一产品上年缺两月的情形，滚动窗口推导和逐案复算均表明，第一季度程序首次列全缺口的比例由252/792提高到792/792，与月历差集持平。扩展还标出了单补一行可恢复的评分。",indent=False,before=4,after=7)
    p("<b>关键词　</b>金融投诉　异常增长　滚动中位数绝对偏差　缺失数据　人工复核",indent=False)
    h("1　项目总结与个人贡献")
    p("一份排满20项的复核名单也可能漏掉重要月份。车辆贷款或租赁的2023年1月、2月原排验证期第4、第11。删掉2022年2月的一行历史数据后，这两个候选月都从名单消失，交出的表却仍有20行。")
    p("<b>核心主张。</b>已知产品清单和历史范围，同一产品仅在上年缺两月时，汇总全部缺口提高了第一季度首次列全率，且未改变同一输入的得分、名次和入选状态。")
    p("<b>RQ1　增长检出。</b>固定复核名额后，三种方法能检出多少模拟增长？",indent=False,after=3)
    p("<b>RQ2　缺失影响。</b>前20名成员没变，能否说明误填零没有影响评分和次序？",indent=False,after=3)
    p("<b>RQ3　缺口解释。</b>程序首次输出能否列全待补月份？单补哪一行能恢复评分？",indent=False)
    t("表1　五个阶段的研究问题、结果与个人贡献",["阶段","研究问题","关键结果","我的决定与核验方式"],[
        ["一","普通电脑能否处理整份文件？","8.93 GB快照含16列、16,545,376条记录。","我在PyCharm运行20项测试，追问样例和全量日志各能证明什么。"],
        ["二","一个复核名额对应什么？","6类产品覆盖104个月，形成624个产品月。","我确定按产品月排序、验证期取前20项，要求从原始记录说明构建过程。"],
        ["三","怎样公平选择模型？","验证期200次模拟中，三种方法命中94、37、60次。","我确认三种方法共用注入位置和名额，要求核查选型依据与仓库版本。"],
        ["四","入选成员相同，次序也相同吗？","40轮成员未变但得分改变，其中19轮内部次序改变。","我要求分开核对成员、名次与得分，检查缺月、整类漏传和月结声明。"],
        ["五","程序首次输出能否列全缺口？","季度双缺月共792例，首次列全净增540例。","我要求逐案核算单补效果，并区分缺口数、恢复评分的项次和新增收益。"]
    ],[35,93,146,203],4.3,centers=(0,),accent=(5,))
    n("表1显示，我从核对数据总量入手，逐步把验收范围扩展到每个产品月的入选依据和恢复条件。")
    h("1.1　我的三项研究贡献",True)
    p("数据、产品月面板和复核系统属于前四阶段的共同项目成果。我的贡献集中在三项判断。")
    p("<b>区分原有和新增命中。</b>我要求三种方法在相同位置接受检验，再区分注入前已入选和注入后才入选的月份。为使结果可核查，我要求把冻结方法的提交和包含实验记录的提交分列。")
    p("<b>把排名拆成三项核对。</b>我分别考察得分、入选成员与内部次序。开头的车贷案例还促使我追查，哪些月份因缺行失去了评分资格。")
    p("<b>用月历检验解释的价值。</b>我选用应交与实收月份的差集作为对照，要求逐案核算两种补法。我把首次列全按案例计，把恢复评分按目标月计，避免同一结果被重复算作收益。")
    n("数据 "+src("full_run.json","evidence/full_run.json")+"　面板 "+src("panel.csv","evidence_phase2/panel.csv")+"　复算 "+src("independent_scores.csv","evidence_phase4/independent_scores.csv")+"　运行 "+ev("run_log.txt"))

    a.start("数据口径与模型选择")
    h("2　方法与结果　产品月构建与增长检出（RQ1）")
    h("2.1　阶段一、二　确认每行数字代表什么",True)
    p("样例能检验换行和重复编号的处理，不能证明程序读完了文件。我运行20项测试后，又追问怎样用交叉表核实全量处理。")
    p("课程数据来自美国消费者金融保护局（CFPB）投诉快照[1]。程序流式读取CSV，按收件时间的UTC年月和产品原名分组，每条投诉计一次。不同公司、有无公开叙述都计入同一组。图1给出一个实例。")
    f(1,"投诉聚合与复核分流。同一产品同月的投诉只形成一个候选项",flow())
    p("2023年8月新旧征信标签并存，分别有20,736条和77,311条。为避免把分类变化当成增长，我将主分析限于2017年5月至2025年12月连续出现的六类原标签。")
    p("房贷、助学贷款、债务催收、支票或储蓄账户、车辆贷款或租赁、汇款与虚拟货币等货币服务合计1,698,605条。624个产品月与交叉表逐行相符。六类在2023至2024年验证期仅覆盖同期投诉的11.25%，因此结论不能外推至全部产品。")
    h("2.2　阶段二　用手算检查增长得分",True)
    p("我用零波动样例检验评分规则。以此前12个月的中位数为基准，用中位数绝对偏差（MAD）的1.4826倍衡量波动，尺度最低取1。若历史每月均为100条，当月升至130条，代码1算得30分。另一个测试改写未来月份的计数，检查过去得分是否随之变化。")
    a.code(1,"增长得分的计算与零波动保护","complaints_analyzer/phase2.py",83,88)
    h("2.3　阶段三　把选型和事后解释分开",True)
    p("异常检测方法的适用性取决于数据特点和异常定义[5]。表2以四档增幅中最小的25%比较三种方法。各方法共用面板、种子和注入位置，每次仅增加一个产品月的计数。若该位置入选则记为命中。验证期取前20名，2025年保留期取前10名。")
    t("表2　同一时期各方法的配对检出结果",["比较方法","验证期命中","保留期命中","复核得分所需信息"],
      [[name,str(hits["validation",k])+"/200",str(hits["test",k])+"/200",reason] for k,name,reason in [
          ("mad","滚动MAD","近12个月的计数与波动"),
          ("seasonal","上年同月","一年前同月的计数"),
          ("iforest","孤立森林[2]","开发期拟合的模型及特征")]],
      [101,89,89,198],3.1,centers=(1,2),accent=(1,))
    p("表2中滚动MAD验证期检出率为47%，另两种方法均落在3个百分点的容差之外。我按预设规则选定滚动MAD，再看保留期。6个月窗口虽命中117次，但仅用于敏感性分析，未参与选型。")
    p("每期200次注入并非200个独立样本。验证期只覆盖108个不同产品月，保留期为68个。我把两期命中分别拆成原有与新增。验证期为27＋67，保留期为29＋67。只看注入前未入选的试次，新增入选率为67/173（38.7%）和67/171（39.2%）。两期命中数相差2次，差在原已入选项。")
    n("构建 "+src("cross_tables.csv","evidence/cross_tables.csv")+"　逐次 "+src("trials.csv","evidence_phase3/trials.csv")+"　比较 "+src("summary.csv","evidence_phase3/summary.csv")+"　选型 "+src("decision.json","evidence_phase3/decision.json"))


    a.start("输入完整性与交接设计")
    h("3　系统验收与缺失数据的影响（RQ2）")
    h("3.1　阶段四　检验一份看起来正常的名单",True)
    p("完整输入下，验证期144项与保留期72项合计216项，独立复算的名次完全一致。59项得分有浮点尾差，最大绝对差约为1.14e-13，均通过相对、绝对容差各为1e-12的检验。")
    p("回到开头的例子。2022年2月，车辆贷款或租赁有741条投诉。删去这一行，2023年1月和2月因历史不足转入待查，3月的历史从上年3月开始，仍能评分。原排名第21和第22的产品月顺次升至第19、第20位。只检查名单长度就发现不了这次替换。")
    p("我把缺行与确实没有投诉分开处理。填零等于对缺失的原因作出假设[3][6]。将六类产品与2022年的12个月交叉组合，每轮从完整表中删一行。表3对照了误填零与保留原值两种结果。")
    t("表3　误填零对前20名成员和验证期全部得分的影响",
      ["入选成员","得分","轮数","改变的得分（项次）","验收含义"],[
       ["不变","不变","13","0","两项检查均未发现差异"],
       ["不变","变化","40","150","只看成员会漏掉改分"],
       ["变化","变化","19","103","复核对象随之改变"],
       ["合计","—","72","253","每个产品月按轮次累计"]],[80,68,48,121,160],3.3,(1,2,3),(2,))
    p("表3中，53轮前20名成员未变，其中40轮发生改分。重排这40轮时，我沿用同分先按月份、再按产品原名升序的规则。19轮内部次序改变，21轮次序未变。例如，支票或储蓄账户2022年1月误填零后，该产品次年1月由第2降至第4，前20名成员完全相同。")
    p("每类各测12轮。按改分项次计，债务催收最多（11轮56项次），助学贷款最少（6轮21项次）。其余为车贷11轮54项次、支票或储蓄账户11轮53项次、房贷11轮44项次、汇款等9轮25项次。保留缺口则累计468项次待查，其中67项次原本入选。我据此要求主名单同时附上待查原因。")
    h("3.2　从缺行检查到缺口解释",True)
    p("零待查也不能证明输入完整。每轮移除一个产品的全部104行，若不提供应有产品清单，六轮均显示零待查。提供六类清单后，每轮均指出缺失的产品及24个待查月。因此我把产品范围和月结状态列为使用名单前的两项检查。")
    p("阶段四仅提示每个目标月的首个缺口，同一行可能被反复索取。我要求按待补月份（源月）汇总全部缺口。程序保留原评分，逐一检查待查的目标月及此前12个月。代码2记录各源月影响的目标，并标出单补这一行就能恢复评分的目标。")
    a.code(2,"按源月记录受影响目标以及单补即可恢复的目标","complaints_analyzer/phase5.py",32,38)
    f(2,"缺口与评分窗口的关系。两处缺口同时影响三个目标，单补任一行都无法恢复评分",dependency(example))
    p("图2中，车辆贷款或租赁漏传了2022年5月与9月，应补两行，受阻的是次年第一季度三次评分，关联表则有六行。若把每条关联当成一项补录任务，就会把同一行数据重复索取三次。")
    n("复算 "+src("phase4_independent.py","scripts/phase4_independent.py#L115-L130")+"　"+src("gap_cross.csv","evidence_phase4/gap_cross.csv")+"　"+src("gaps.csv","evidence_phase4/gaps.csv")+"　缺类 "+src("coverage.csv","evidence_phase4/coverage.csv")+"　"+revised("rank_check.csv","docs/phase5_report/rank_check.csv"))

    a.start("首次列全的条件与单补恢复")
    h("4　创新扩展　缺口解释的数学推导与受控评估（RQ3）")
    h("4.1　首次输出列全两个缺月的条件",True)
    p("我按产品和年份分组。2023年、2025年每年首季六类共用5个名额。每次仅删同一产品上年两行。首次输出的缺口与删行集合完全相同才算列全。月历差集取应交月份减去实收月份。")
    p("设上年缺月为i、j（1≤i＜j≤12），次年从1月复核至H月。第t月需上年第t至12月的数据。原提示逐月只报最早缺口，再取并集。1月先报i，第i＋1月才首次报j，故列全当且仅当i＜H。")
    p("每组共12×11÷2＝66对缺月。漏报时两个缺月都在第H至12月，共有13－H个月可选。减去从中任选两月的组合数，得到每组列全数N(H)，其中1≤H≤12。")
    a.equation("N(H) = 66 − (13 − H)(12 − H) / 2 = (H − 1)(24 − H) / 2",1)
    p("第一季度H＝3。按式（1），每组列全21对（i为1月或2月），另45对漏报。六类、两年合计列全21×12＝252例，漏报45×12＝540例，与表4实测一致。")
    t("表4（a）　复核期长度与首次列全结果。每档792例，历史窗口固定为12个月",
      ["复核月份","每组推导","原提示推导","原提示实测","扩展实测","提高（百分点）"],
      [[f"1至{r['horizon']}月" if r['horizon']>1 else "仅1月",
        f"{r['predicted_per_group']}/66",r['predicted_total'],r['observed_total'],r['expanded_total'],r['gain_pp']]
       for r in windows], [78,70,83,83,69,94],2.0,centers=(0,1,2,3,4,5),accent=(2,))
    p("复核期越长，较早缺月移出窗口的组合越多，原提示越容易报出第二个缺口。全年两法持平。单缺月144例也都列全。重复枚举相同组合不能估计实际缺月概率。")
    t("表4（b）　第一季度双缺月对照。每例两处缺口，共1,584处",
      ["比较方法","首次列全（例）","找到源月（个）","多报（个）","补后待查（项次）"],
      [[name,primary[k+"_exact"]+"/792",f"{int(primary[k+'_hits']):,}/1,584",primary[k+"_extra"],last]
       for name,k,last in [("原提示","first","1,620"),("缺口分析","map","0"),("月历差集","calendar","未另行补录")]],
      [84,103,108,73,109],2.0,centers=(1,2,3,4),accent=(2,))
    p("新增列全的540例，每例按原提示补后仍有3项待查，按扩展补后为零。若每轮只补所列原行，每例少一轮请求。这是补录规则下的推算，未计人工用时。")
    h("4.2　月历也找得全，关联表多说明了什么",True)
    p("需要i的目标也缺j，故单补i无效。单补j仅恢复满足i＜t≤min(j,H)的目标月。<br/>恢复数为max(0, min(j,H)－i)。图3按792例分别补回早月和晚月，核对了1,584种补法。")
    f(3,"第一季度单补较晚月恢复的评分项数。行是较早缺月，列是较晚缺月",triangle(repairs))
    p("图3中，单补有效当且仅当i＜3。这252例原提示均已列全，另540例须齐补。每个待查目标缺一或两行，故两倍待查数减关联数即恢复量，2×2,364－4,356＝372项次。")
    n("逐案 "+ev("cases.csv")+"　"+ev("comparison.csv")+"　推导 "+revised("window_proof.csv","docs/phase5_report/window_proof.csv")+"　补录 "+revised("single_repair.csv","docs/phase5_report/single_repair.csv"))

    a.start("适用边界与运行取舍")
    h("5　责任审计、部署与监控")
    h("5.1　有记录也可能不能用",True)
    p("月历只能指出缺行。图4中，车辆贷款或租赁缺少2022年2月的记录，2023年1月有记录却未结。两处问题产生五条关联，影响三个目标月。")
    f(4,"缺行与未结并存时，从同一份输入出发，只有先补齐当年1月才能恢复3月评分",mixed())
    p("月结字段complete为0表示未结，留空按行号退回。旧表无此列可回放，界面与主名单、待查表的非空行注明“完整性未声明”。窗口早于产品首条记录时，须先确认启用日期。")
    p("21项审计均通过。连续13个月未结产生36条关联，仅涉及3个目标。接口拒绝叙述列及等号开头的产品名，未回显测试值。产品名仍需检查个人信息。")
    h("5.2　监控指标也会有盲区",True)
    p("六类同比例增长不改变构成。以2022年150,426条为参照，各类当季份额与参照份额之差取绝对值，求和减半得总变差距离TV。图5假定各月已结，回放12季，TV达到0.10先关注，连续两季达线复评。")
    f(5,"六类产品构成的季度变化。按试行规则，2024年第二季度首次触发复评",trend(replay))
    p("2024年前两季TV为0.117和0.168。阈值取0.15或0.20，首次复评分别在当年第三季和次年第一季。删去2024年5月车贷行后，第二季暂停并清零计数，第三季重计，第四季才复评。")
    p("2023年首季六类计数翻倍，总量从48,173升至96,346，TV仍为0.076。仅催收量乘四，TV升至0.299。我据此把总量和待查比例列为辅助指标。复评先核查更名、渠道与季节性。持续偏移时，复核人用独立时段比较新旧窗口，系统不自动换模。")
    h("5.3　运行成本、启用与回退条件",True)
    p(f"同机以622行输入测两轮，每轮60对，接口耗时增量中位数分别为{cost['delta_median_ms']:.2f}和{rerun['delta_median_ms']:.2f}毫秒，开启后P95原测从{cost['off_p95_ms']:.2f}升至{cost['on_p95_ms']:.2f}毫秒，复跑从{rerun['off_p95_ms']:.2f}升至{rerun['on_p95_ms']:.2f}毫秒，均低于1秒试行上限，原测Python单次分配峰值从{cost['off_peak_kib']:.1f}升至{cost['on_peak_kib']:.1f} KiB。")
    p("我把使用范围限定为单机本地复核。聚合表限2 MiB、5万行和100类。运行仅需Python 3.10及以上标准库。按标签固定代码与配置，留存输入摘要，日志只记路径、状态和耗时。复核人按批次、产品与月份提出异议[4]，提供者查原表，争议未解暂停结案。")
    p("我的启用条件是原评分、名次和入选状态均通过开关对照，且补录提示能逐项追溯到输入。解释与下载不符就关闭解释。评分改变则停服，回退到阶段四标签。误传个人信息时隔离输出并通知数据负责人。恢复前须核对原排名、图4两种补法及导出内容。")
    n("审计 "+ev("audit.csv")+"　回放 "+ev("monitor.csv")+"　阈值 "+ev("audit.json")+"　"+ev("cost.json")+"　"+revised("复跑","docs/phase5_acceptance/README.md")+"　"+src("phase5_operations.md","docs/phase5_operations.md"))

    a.start("个人总结、结论与反思")
    h("6　个人总结、局限与反思")
    h("6.1　我如何检验生成式AI给出的答案",True)
    p("表5按实际要求和修订过程归纳了我对生成式AI的追问及核验结果，非逐字记录。")
    t("表5　提示词与核验结果（按研究过程整理）",["编号","我给AI的提示词","AI给出的建议或采取的行动"],[
        ["1","20项测试通过，能证明读完近9 GB吗？","区分样例和全量运行，核对总数及交叉表。"],
        ["2","命中的94次中，多少次原本就在前20名？","原有27次，新增67次，新增率为67/173。"],
        ["3","前20名成员相同，顺序也一定相同吗？","40轮成员未变但改分，其中19轮次序改变。"],
        ["4","月历也能找全缺行，为什么还要关联表？","用图4对照两种补法，定位可先恢复的评分。"],
        ["5","能单补恢复的，是多找出缺口的那批吗？","逐案匹配。252例与新增540例没有交集。"],
        ["6","六类投诉一起翻倍，系统会提醒吗？","TV不变，建议把总量与构成分开监控。"]
    ],[35,218,224],1.35,centers=(0,),accent=(5,))
    p("表5第5问区分了列全缺口和恢复评分。表6汇总了五个阶段的处理与核对依据。")
    t("表6　五个阶段的问题、我的处理与核对位置",["阶段与问题","我的处理","核对位置及边界"],[
        ["一　研究对象与输出","我确定按产品月排序并规定复核名额。","第1、2节。名次只表示复核次序。"],
        ["二　产品月如何构建","我要求按收件月和产品原名核对计数。","图1。只保留连续的六类产品。"],
        ["三　模型如何公平选择","我确认三种方法共用注入位置和复核名额，按预设规则选型。","第2.3节。结论仅限模拟增长。"],
        ["四　入选成员相同能否说明得分相同","我要求分别核对得分变化和入选成员变化，检查缺月与整类漏传。","第3节。完整输入下复算一致，名次相同，得分在容差内。"],
        ["五　待补月份能否一次列全","我要求用月历差集作对照，并逐案核算单补恢复的252例与372项次。","第4节式（1）及图3。已知产品清单和历史范围。"]
    ],[118,193,166],1.45)
    h("6.2　结论、局限与个人反思",True)
    p("<b>RQ1　增长检出。</b>对25%模拟增长，滚动MAD在验证期和保留期分别命中94/200和96/200次，两期新增命中均为67次。验证期增幅为100%时命中190/200次。我据此把排名用于安排复核。缺少真实异常标签，模拟检出率不能解释为真实风险识别准确率。")
    p("<b>RQ2　缺失影响。</b>完整输入下216项复算名次相同、得分在容差内。误填零累计改变253项次得分，保留缺口则有67项次原入选记录转入待查。我要求同时交付待查原因。上游若已把缺行写成合法的零，程序仍无法识别。")
    p("<b>RQ3　首次列全。</b>第一季度双缺月的首次列全率由252/792升至792/792，与月历差集持平。关联表明确了每个缺口影响哪些目标。全年复核时列全率优势消失，人工用时也不能由程序输出推断。")
    h("6.3　最终验收与个人收获",True)
    p("在本机独立目录复跑提交包后，3,312例结果与原记录一致，其中936例通过本机接口、2,376例直接调用评分核心。同一输入切换缺口分析，得分、名次和入选状态均未改变。99项测试、21项审计和30项浏览器检查全部通过。图2的车贷案例补齐两行后，三个目标月均恢复评分，是否入选仍由得分和名额决定。")
    p("<b>个人收获。</b>起初我用“程序能跑通”判断任务是否完成。看到车贷的两个候选月消失，名单却仍有20项，我才把失去评分资格的月份也纳入验收。我负责界定问题、设定验收标准和限定结论，生成式AI协助编程、运行、复算与排版。")
    p("我要求AI逐案核算单补效果，重点核对一个猜想。新增列全的540例，是否也贡献了单补恢复的372项次？按产品、年份和两个缺月逐案匹配后，372项次全部来自原提示已列全的案例。我据此区分了程序的两种作用。它多列全了540例，也解释了补录顺序，但不能把372项次算作新增收益。")
    h("参考文献",True)
    reference_font = "Reference" if "Reference" in pdfmetrics.getRegisteredFontNames() else "Times-Roman"
    for s in [
        '[1] CFPB. '+link("Consumer Complaint Database","https://www.consumerfinance.gov/data-research/consumer-complaints/")+' [DB/OL]. [2026-12-28].',
        '[2] Liu F T, Ting K M, Zhou Z H. '+link("Isolation Forest","https://doi.org/10.1109/ICDM.2008.17")+' [C]//ICDM. IEEE, 2008, 413–422.',
        '[3] Rubin D B. '+link("Inference and Missing Data","https://doi.org/10.1093/biomet/63.3.581")+' [J]. Biometrika, 1976, 63(3), 581–592.',
        '[4] Amershi S, et al. '+link("Guidelines for Human-AI Interaction","https://doi.org/10.1145/3290605.3300233")+' [C]//CHI. ACM, 2019, 1–13.',
        '[5] Chandola V, Banerjee A, Kumar V. '+link("Anomaly Detection: A Survey","https://doi.org/10.1145/1541880.1541882")+' [J]. ACM Comput. Surv., 2009, 41(3), 15.',
        '[6] Little R J A, Rubin D B. '+link("Statistical Analysis with Missing Data","https://doi.org/10.1002/9781119482260")+' [M]. 3rd ed. Wiley, 2019.'
    ]:
        p(s,indent=False,after=1.0,color=GRAY,font=reference_font)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir",type=Path,required=True)
    parser.add_argument("--fonts",type=Path,default=Path("C:/Windows/Fonts"))
    args=parser.parse_args()
    for name,filename in [("Song","simsun.ttc"),("Hei","simhei.ttf"),("Mono","consola.ttf")]:
        pdfmetrics.registerFont(TTFont(name,str(args.fonts/filename)))
    pdfmetrics.registerFontFamily("Song",normal="Song",bold="Hei")
    if (args.fonts/"times.ttf").is_file():
        pdfmetrics.registerFont(TTFont("Reference",str(args.fonts/"times.ttf")))
    paper=Paper(args.output_dir)
    article(paper)
    paper.finish()
