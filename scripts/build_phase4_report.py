"""Typeset the cumulative paper from the frozen phase-four evaluation and HTML walkthrough."""
import argparse
import csv
import hashlib
from html import escape, unescape
import json
from pathlib import Path
import re
import shutil
import textwrap

from reportlab.graphics import renderPDF, renderSVG
from reportlab.graphics.shapes import Circle, Drawing, Line, Polygon, Rect, String
from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph, Table, TableStyle

from phase3_report.month_figures import grouping_figure
from verify_phase4 import verify


ROOT = Path(__file__).resolve().parents[1]
E = ROOT / "evidence_phase4"
REPO = "https://github.com/Syt142/financial-complaints-analysis"
CODE = "45719e9a113a2efb6f8864d4201e69e3ed99c6c1"
TITLE = "金融产品月度投诉量的异常增长识别研究"
FILE = "85263225孙永滔_85263224束琪遇_phase4_report.pdf"
W, H = A4
LEFT = 59
WIDTH = W - 2 * LEFT
INK, TEAL, GREY, RULE, TINT, OCHRE = map(
    HexColor, ("#132A35", "#00675F", "#415A64", "#BCCBCF", "#EDF5F3", "#A44B25"))


def records(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def link(label, target):
    return f'<link href="{target}" color="#00675F">{label}</link>'


def source(label, path):
    return link(label, f"{REPO}/blob/{CODE}/{path}")


def markdown(value):
    value = re.sub(r'<link href="([^"]+)"[^>]*>(.*?)</link>', r'[\2](\1)', value)
    return unescape(value.replace("<b>", "**").replace("</b>", "**").replace("<br/>", "\n\n"))


def label(d, x, y, s, size=10, color=INK, anchor="start", bold=False):
    d.add(String(x, y, s, fontName="CN2B" if bold else "CN2", fontSize=size,
                 fillColor=color, textAnchor=anchor))


def stroke(d, x, y, x2, y2, color=RULE, weight=.5):
    d.add(Line(x, y, x2, y2, strokeColor=color, strokeWidth=weight))


def architecture():
    d = Drawing(WIDTH, 128)
    nodes = [
        ("本机浏览器", "月表、区间与名额", "可选预期产品清单"),
        ("请求校验", "字段、月结、重复键", "格式不合格返回400"),
        ("内存中的月历", "向前取12个完整月", "缺月或缺类转待查"),
        ("滚动MAD", "正分排序、连续归组", "配置来自phase4.json"),
    ]
    box = (WIDTH-3*13)/4
    for i, (name, top, bottom) in enumerate(nodes):
        x = i*(box+13)
        d.add(Rect(x,64,box,60,strokeColor=RULE,strokeWidth=.7,fillColor=TINT if i==3 else white))
        label(d,x+box/2,108,name,11,TEAL,"middle",True)
        label(d,x+box/2,90,top,9.85,INK,"middle")
        label(d,x+box/2,74,bottom,9.8,INK,"middle")
        if i<3:
            edge = x+box
            stroke(d,edge,94,edge+11,94,TEAL,.9)
            d.add(Polygon([edge+12,94,edge+8,97,edge+8,91],fillColor=TEAL,strokeColor=None))
    for i,(api,title) in enumerate([("analyze","页面结果"),("export","入选名单"),("pending","待核查表")]):
        x = i*(WIDTH+8)/3
        w = (WIDTH-16)/3
        d.add(Rect(x,23,w,26,strokeColor=None,fillColor=TINT))
        label(d,x+w/2,33,"/api/"+api+" → "+title,10,TEAL,"middle")
        center = x+w/2
        stroke(d,center,56,center,51,TEAL,.8)
        d.add(Polygon([center,49,center-2.5,53,center+2.5,53],fillColor=TEAL,strokeColor=None))
    stroke(d,(WIDTH-16)/6,56,WIDTH-box/2,56,TEAL,.8)
    stroke(d,WIDTH-box/2,56,WIDTH-box/2,64,TEAL,.8)
    label(d,WIDTH/2,6,"日志只记接口、状态码和耗时　｜　输入按次处理　｜　复核人员在本机保存并核对两表",10,GREY,"middle")
    return d


def scale_plot(scale):
    d = Drawing(WIDTH,144)
    label(d,0,130,"合成输入行数",10,GREY)
    label(d,90,130,"分析与主名单导出耗时（ms）",10,INK)
    label(d,300,130,"P50",10,TEAL,"end",True)
    label(d,357,130,"P95",10,OCHRE,"end",True)
    label(d,WIDTH-3,130,"分配峰值（MiB）",10,GREY,"end")
    for i in (0,100,200,300):
        x=83+i*.54
        stroke(d,x,17,x,118,RULE,.4)
        label(d,x,4,str(i),9,GREY,"middle")
    for i,r in enumerate(scale[1:5]):
        y=106-25*i
        p50,p95=float(r["p50_ms"]),float(r["p95_ms"])
        label(d,59,y-3,f"{int(r['rows']):,}",10.5,INK,"end")
        stroke(d,83,y,83+p50*.54,y,TEAL,3.0)
        stroke(d,83+p50*.54,y,83+p95*.54,y,OCHRE,1.4)
        d.add(Circle(83+p95*.54,y,2.8,strokeColor=None,fillColor=OCHRE))
        label(d,300,y-3,f"{p50:.2f}",10.4,TEAL,"end")
        label(d,357,y-3,f"{p95:.2f}",10.4,OCHRE,"end")
        label(d,WIDTH-21,y-3,f"{float(r['peak_kib'])/1024:.2f}",10.4,INK,"end")
    return d


def cross_plot(cross):
    d = Drawing(WIDTH,86)
    start = 0
    for cell,caption,col in [((0,0),"两者均不变",GREY),((1,0),"得分改变，名单不变",TEAL),
                             ((1,1),"两者均改变",OCHRE)]:
        times,changed=cross[cell]
        width=WIDTH*times/72
        d.add(Rect(start,37,width-1,24,fillColor=col,strokeColor=None))
        x=start+width/2
        label(d,x,69,caption,10,col,"middle",True)
        label(d,x,44,f"{times}轮",11,white,"middle",True)
        label(d,x,20,f"{100*times/72:.1f}%",10.5,col,"middle")
        label(d,x,5,f"改动{changed}项次",9.8,GREY,"middle")
        start+=width
    return d


def omission_plot(gaps, coverage):
    names = {"Checking or savings account":"支票或储蓄账户", "Mortgage":"房贷",
             "Vehicle loan or lease":"车辆贷款或租赁", "Debt collection":"债务催收",
             "Student loan":"学生贷款", "Money transfer, virtual currency, or money service":"汇款与货币服务"}
    d = Drawing(WIDTH, 135)
    label(d,3,118,"原产品",10,GREY)
    for x, title, color in [(132,"暂缓后名单变动（轮）",TEAL),(252,"补零后名单变动（轮）",OCHRE),(387,"整类漏传后退出（条）",INK)]:
        label(d,x,118,title,10,color,"middle",True)
    for i,r in enumerate(sorted(coverage,key=lambda r:-int(r["original_top20_exits"]))):
        rows = [z for z in gaps if z["product"] == r["omitted_product"]]
        assert len(rows)==12
        y = 100-17*i
        label(d,3,y-3,names[r["omitted_product"]])
        for j,key in enumerate(("guarded_replacements","zero_replacements","original_top20_exits")):
            x = (94,214,347)[j]
            count = sum(int(k[key])>0 for k in rows) if j<2 else int(r[key])
            denom = (12,12,20)[j]
            color = (TEAL,OCHRE,INK)[j]
            d.add(Rect(x,y-3.5,72,7,fillColor=TINT,strokeColor=None))
            if count:
                d.add(Rect(x,y-3.5,72*count/denom,7,fillColor=color,strokeColor=None))
            label(d,x+78,y-3,f"{count}/{denom}",10,color)
    stroke(d,0,3,WIDTH,3)
    return d


class Paper:
    def __init__(self, out):
        self.out = out
        out.mkdir(parents=True, exist_ok=True)
        self.pdf = Canvas(str(out/FILE), pagesize=A4, invariant=1)
        self.pdf.setTitle(TITLE + "——基于大规模投诉记录的时间回测与复核系统评估")
        self.pdf.setAuthor("孙永滔、束琪遇")
        self.md = []
        self.page = 0
        self.y = 0
        self.layout = []

    def new(self, title):
        if self.page:
            self.layout.append(round(self.y - 57))
            self.pdf.showPage()
        self.page += 1
        self.pdf.bookmarkPage(f"p{self.page}")
        self.pdf.addOutlineEntry(title, f"p{self.page}")
        self.y = H-61
        c = self.pdf
        c.setFillColor(GREY)
        c.setFont("CN2",10)
        c.drawString(LEFT,H-42,TITLE if self.page>1 else "孙永滔　束琪遇")
        c.drawRightString(W-LEFT,H-42,"阶段四　集成系统与评估")
        c.setStrokeColor(RULE)
        c.setLineWidth(.55)
        c.line(LEFT,H-50,W-LEFT,H-50)
        c.drawCentredString(W/2,33,str(self.page))

    def p(self, text, size=10.65, lead=14.7, indent=True, before=0, after=5,
          bold=False, color=INK, align=0, md_prefix=""):
        style = ParagraphStyle("line", fontName="CN2B" if bold else "CN2", fontSize=size,
                               firstLineIndent=2*size if indent else 0, leading=lead, textColor=color,
                               wordWrap="CJK", alignment=align, rightIndent=9 if not align else 0)
        item = Paragraph(text, style)
        self.y -= item.wrap(WIDTH,900)[1]+before
        item.drawOn(self.pdf,LEFT,self.y)
        self.y -= after
        self.md.append(md_prefix+markdown(text))

    def h(self, text, sub=False):
        self.p(text,12.2 if sub else 14.5,16 if sub else 20,False,
               before=5 if self.y < H-70 else 0, after=5, bold=True,
               color=TEAL if sub else INK, md_prefix="### " if sub else "## ")

    def note(self, text):
        self.p(text,10,13.5,False,after=5,color=GREY)

    def table(self, caption, headings, data, widths, pad=4, leading=13):
        self.p(caption,10.5,14,False,before=3,after=4,bold=True,align=1)
        matrix = []
        for i,row in enumerate([headings]+data):
            style = ParagraphStyle("cell", fontName="CN2" if i else "CN2B", fontSize=10,
                                   leading=leading, textColor=INK if i else TEAL, wordWrap="CJK")
            matrix.append([Paragraph(escape(str(v)),style) for v in row])
        tab = Table(matrix,colWidths=[x*WIDTH/sum(widths) for x in widths])
        tab.setStyle(TableStyle([
            ("BACKGROUND",(0,0),(-1,0),TINT), ("LINEABOVE",(0,0),(-1,0),.8,TEAL),
            ("LINEBELOW",(0,0),(-1,-2),.35,RULE),("LINEBELOW",(0,-1),(-1,-1),.7,TEAL),
            ("VALIGN",(0,0),(-1,-1),"MIDDLE"),("LEFTPADDING",(0,0),(-1,-1),5),
            ("RIGHTPADDING",(0,0),(-1,-1),5),("TOPPADDING",(0,0),(-1,-1),pad),
            ("BOTTOMPADDING",(0,0),(-1,-1),pad)]))
        for index,row in enumerate(data,1):
            if headings[0]=="编号" and row[0] in ("21","22"):
                tab.setStyle(TableStyle([("BACKGROUND",(0,index),(-1,index),HexColor("#EFF6F4")),
                                         ("LINEBEFORE",(0,index),(0,index),1.4,TEAL)]))
        self.y -= tab.wrap(WIDTH,1000)[1]
        tab.drawOn(self.pdf,LEFT,self.y)
        self.y -= 7
        self.md.append("\n".join("| "+" | ".join(map(str,row))+" |" for row in
                                 [headings,["---"]*len(headings),*data]))

    def fig(self, number, title, obj, width=WIDTH):
        if isinstance(obj, str):
            file = E/obj
            pic = ImageReader(str(file))
            w,h = pic.getSize()
            # The alert text occupies the left part of the full-width status line.
            visible = 855 if obj == "duplicate.png" else w
            height = width*h/visible
            self.y -= height+2
            self.pdf.saveState()
            region = self.pdf.beginPath()
            region.rect((W-width)/2, self.y, width, height)
            self.pdf.clipPath(region, stroke=0)
            self.pdf.drawImage(pic, (W-width)/2, self.y, width*w/visible, height, mask="auto")
            self.pdf.restoreState()
            shutil.copyfile(file, self.out/obj)
            name = obj
        else:
            self.y -= obj.height+2
            renderPDF.draw(obj,self.pdf,LEFT,self.y)
            name = f"fig{number}.svg"
            renderSVG.drawToFile(obj,str(self.out/name))
        caption = f"图{number}　{title}"
        self.p(caption,10.2,14,False,before=3,after=7,bold=True,align=1)
        self.md[-1] = f"![{caption}]({name})"

    def code(self, title, path, first, last):
        lines = (ROOT/path).read_text(encoding="utf-8").splitlines()[first-1:last]
        code = textwrap.dedent("\n".join(lines))
        locator = source(f"{Path(path).name}　L{first}–{last}", f"{path}#L{first}-L{last}")
        self.p(title+"　　"+locator,10.1,14,False,before=3,after=3,bold=True)
        c = self.pdf
        height = len(lines)*12+10
        self.y -= height
        c.setFillColor(HexColor("#F1F5F6"))
        c.rect(LEFT,self.y,WIDTH,height,stroke=0,fill=1)
        c.setFillColor(TEAL)
        c.rect(LEFT,self.y,1.6,height,stroke=0,fill=1)
        for i,line in enumerate(code.splitlines()):
            ypos = self.y+height-14-i*12
            c.setFillColor(GREY)
            c.setFont("Mono",9.0)
            c.drawRightString(LEFT+23,ypos,str(first+i))
            c.setFillColor(INK)
            c.setFont("Mono",10.0)
            assert pdfmetrics.stringWidth(line,"Mono",10.0)<WIDTH-34, line
            c.drawString(LEFT+29,ypos,line)
        self.y -= 7
        self.md.append(chr(96)*3+"python\n"+code+"\n"+chr(96)*3)

    def finish(self):
        self.layout.append(round(self.y - 57))
        print("Space left above bottom margin (pt):", self.layout)
        self.pdf.save()
        (self.out/"报告4_可编辑稿.md").write_text("\n\n".join(self.md)+"\n",encoding="utf-8")
        if min(self.layout) < 0:
            raise ValueError("Text crosses the bottom margin")


def article(a):
    verify(E)
    m = json.loads((E/"metrics.json").read_bytes())
    scale = records(E/"scale.csv")
    v,tst = (m["latency"][split] for split in ("validation","test"))
    small,large,actual = (float(scale[idx]["p95_ms"]) for idx in (1,4,0))
    coverage = records(E/"coverage.csv")
    assert len(coverage)==6 and max(int(r["original_top20_exits"]) for r in coverage)==7
    assert all(int(r["checked_pending"])==24 for r in coverage)
    assert len(records(E/"completeness.csv"))==5
    assert all(row["target_met"]=="True" for row in scale[:-1])
    cross = {(int(r["score_changed"]),int(r["membership_changed"])):
             (int(r["trials"]),int(r["changed_scores"])) for r in records(E/"gap_cross.csv")}
    assert cross == {(0,0):(13,0), (0,1):(0,0), (1,0):(40,150), (1,1):(19,103)}
    assert [r["phase2_direct"] for r in records(E/"artifact_tasks.csv")]==["20"]*3+["0"]*3
    assert all(r["phase4_direct"]=="20" for r in records(E/"artifact_tasks.csv"))
    assert all(r["full_rank"] == r["restored_rank"] for r in records(E/"mixed_case.csv"))
    assert m["comparison"]["validation"]["phase2_matches"]==20
    assert len(records(E/"mixed_pending.csv")) == 2
    gaps = records(E/"gaps.csv")
    times = records(E/"latency.csv")
    tasks = records(E/"tasks.csv")
    groups = records(E/"groups.csv")
    log = (E/"run_log.txt").read_text(encoding="utf-8")
    browser = json.loads((E/"browser.json").read_bytes())
    panel = {(r["month"],r["product"]): int(r["count"]) for r in records(ROOT/"evidence_phase2/panel.csv")}
    assert len(panel)==624 and sum(panel.values())==1698605
    snapshot=json.loads((ROOT/"evidence/full_run.json").read_bytes())
    assert (snapshot["source"]["bytes"],snapshot["rows"],len(snapshot["columns"]))==(8925381287,16545376,16)
    phase2=json.loads((ROOT/"evidence_phase2/metrics.json").read_bytes())
    assert phase2["validation_complaints"]==452936 and round(phase2["validation_coverage"]*100,2)==11.25
    raw_counts={(r["key_1"],r["key_2"]):int(r["count"])
                for r in records(ROOT/"evidence/cross_tables.csv") if r["table"]=="month_product"}
    assert all(raw_counts[k]==count for k,count in panel.items())
    assert raw_counts["2023-08","Credit reporting, credit repair services, or other personal consumer reports"]==77311
    assert raw_counts["2023-08","Credit reporting or other personal consumer reports"]==20736
    assert raw_counts["2024-06","Vehicle loan or lease"]==946
    assert hashlib.sha256((ROOT/"evidence_phase2/panel.csv").read_bytes()).hexdigest()==m["panel_sha256"]
    assert "PYCHARM_HOSTED=1" in log and "Ran 83 tests" in log and "PHASE 4 COMPLETE" in log
    assert len(tasks)==18 and all(r["passed"]=="True" for r in tasks)
    assert len(groups)==16 and len(browser["cases"])==18 and not browser["faults"]
    assert browser["viewports"]==["1360x850","390x844"]
    batches=[records(E/name)[0] for name in ("mixed_selected.csv","corrected_selected.csv")]
    assert all((r["month"],r["product"],r["rank"])==("2024-04","Debt collection","1") for r in batches)
    assert [r["group_id"] for r in batches]==["4","3"] and batches[0]["score"]==batches[1]["score"]
    assert all(int(r["zero_replacements"])==0 for r in gaps if r["product"]=="Checking or savings account")
    assert sum(int(r["zero_changed_scores"]) for r in gaps if r["product"]=="Checking or savings account")==53
    assert len(gaps)==72 and sum(int(r["abstained"]) for r in gaps)==468
    assert [sum(int(r[k])>0 for r in gaps) for k in ("zero_replacements","guarded_replacements")]==[19,50]
    assert sum(int(r["zero_changed_scores"]) for r in gaps)==253
    assert sum(int(r["original_top_affected"]) for r in gaps)==67
    assert all(r["original_top_affected"]==r["guarded_replacements"] for r in gaps)
    for split in ("validation","test"):
        seq = sorted(float(row["elapsed_ms"]) for row in times if row["split"]==split)
        assert len(seq)==30 and seq[14]==m["latency"][split]["p50_ms"] and seq[28]==m["latency"][split]["p95_ms"]
    p,h,t,fig,n = a.p,a.h,a.table,a.fig,a.note
    a.new("研究问题与样本")
    p(TITLE,18.9,25,False,after=3,bold=True,align=1,md_prefix="# ")
    p("——基于大规模投诉记录的时间回测与复核系统评估",12.3,17,False,after=7,align=1)
    p("孙永滔（85263225）　　　束琪遇（85263224）",11.6,16,False,after=3,align=1,bold=True)
    p("阶段四　集成系统与评估　　　2026年12月21日",10.4,14,False,after=7,align=1,color=GREY)
    n("项目仓库　"+link("github.com/Syt142/financial-complaints-analysis",REPO)
      +"　　提交标签　"+link("phase-4-submission",REPO+"/tree/phase-4-submission")
      +"<br/>系统与运行记录　"+link(CODE[:7],REPO+"/tree/"+CODE)
      +"　　阶段三方法与选型依据　"+link("phase-3-submission",REPO+"/tree/phase-3-submission"))
    p("<b>摘　要　</b>复核名单排满、待查数为零，能否说明月度投诉数据完整？我们把六类金融产品的624个产品月接入本地复核系统，独立复算两期216项得分与名次，结果全部一致。在72轮单月缺失实验中，误填零有40轮未改变入选成员，却累计改变150项次得分。另将六类产品逐一整类移除，未提供清单时六轮均显示零待查。按预先确定的清单核对后，六轮均指出所缺产品，每轮列出24个待查月份。系统能提示已知范围内的遗漏，仍依赖上游确认产品范围与月结状态。下一步将检验提示能否减少人工漏查。",10.5,14,False,before=3)
    p("<b>关键词　</b>金融投诉　产品月　滚动中位数绝对偏差　缺失数据　系统评估",10.3,14,False)
    h("1　引言")
    p("车辆贷款有一个月的投诉数漏传后，复核名单依然有20行。原来排第4和第11的两项失去评分依据，其他月份递补。只收到名单的复核人员，怎样才能发现这两项仍需要补查？")
    p("沿用阶段三选出的12个月滚动MAD，我们分别检验计算和覆盖范围。前者要求接入系统后能逐月复算，后者要求在部分历史缺失、甚至整类产品从未出现时，让接手者知道还有什么需要核实。")
    h("2　从原始投诉到可复核的产品月")
    p("教师提供的美国消费者金融保护局（CFPB）投诉快照共8,925,381,287字节，含16个字段、16,545,376条投诉。程序逐条读取，以收件日期的UTC年月和产品原标签为键计数。有无公开叙述均计入。每个产品在一个自然月的记录数形成一个产品月。图1以车辆贷款或租赁为例，2024年6月的946条记录汇为一行。")
    fig(1,"产品月的构建与相邻月份计数（单位为条）",grouping_figure(WIDTH,panel))
    p("例如，若同月收到的两条投诉指向不同公司，但产品名称相同，两条都计入该产品当月的总数。表中没有出现的组合不自动填零。只有数据提供者确认当月已结且确无记录时，零才有明确含义。")
    h("2.1　产品分类变动与样本范围",True)
    p("2023年8月，月表同时记录了77,311条旧征信标签投诉和20,736条新标签投诉。两个名称在同月并存，不能仅凭名称相似就断定它们覆盖的业务相同。我们保留原标签分别计数。新名称独立积累历史，避免将记录口径变化解释成业务突增。")
    p("2017年5月至2025年12月，六个原标签连续覆盖104个月，共1,698,605条投诉。验证期六类产品的452,936条仅占同期全库的11.25%。投诉库反映主动提交并进入记录的投诉[1–2]，排名用于安排核查顺序，结论适用于这里观察到的产品和时段。")

    a.new("选型依据与端到端架构")
    h("2.2　沿用阶段三的选型依据",True)
    p("前12个月积累历史，开发期截至2022年12月。表1沿用阶段三的配对注入，每期在相同位置模拟200次25%增长。按验证期最高检出率下浮3个百分点，仅滚动MAD入围，再核对保留期。")
    prior = records(ROOT/"evidence_phase3/summary.csv")
    counts = {(r["split"],r["model"]):int(r["hits"]) for r in prior if float(r["fraction"])==.25}
    holdout=records(ROOT/"evidence_phase3/trials.csv")
    hits={name:{(r["seed"],r["trial"],r["month"],r["product"]) for r in holdout if r["model"]==name
                and r["split"]=="test" and float(r["fraction"])==.25 and r["hit"]=="True"}
          for name in ("mad","seasonal")}
    assert len(hits["mad"]-hits["seasonal"])==56 and len(hits["seasonal"]-hits["mad"])==53
    assert counts["validation","mad6"]==117
    methods = [("mad","滚动MAD","核对当月计数与历史波动，逐项复算得分。"),
               ("seasonal","上年同月","依赖一年前的单点，需查参照月是否异常。"),
               ("iforest","孤立森林[3]","需要回查开发期拟合过程和输入特征。")]
    t("表1　25%模拟增长的检出次数及复核要求",["方法","验证期","保留期","复核时需要查看什么"],
      [[name,f"{counts['validation',key]}/200",f"{counts['test',key]}/200",why] for key,name,why in methods],
      [83,60,60,274],3)
    p("保留期两种统计方法相差3次命中，实际有56次仅滚动MAD命中、53次仅同比命中。6个月窗口在验证期命中117次，仅作敏感性分析。为隔离集成差错，我们沿用12个月窗口。")
    h("3　系统需求与架构")
    p("月结后，分析人员导入月表、查看依据并下载两表。2023—2024年验证期共20个名额，2025年保留期10个。区间排名须等期末确定。")
    fig(2,"从浏览器到本机服务的处理流程与三种输出",architecture())
    p("图2所示服务仅监听127.0.0.1，上传内容不落盘。三个接口以CSV为请求体，参数为start、end、budget及可选的产品清单expected。表2列出正常响应。非法输入返回HTTP 400。改参数使旧结果失效，导出时重算。")
    t("表2　本机服务接口及接收方的核对依据",["POST路径","响应","接收方核对内容"],[
       ["/api/analyze","JSON","已评分数、入选数、待查数、历史值及原因。"],
       ["/api/export","主名单CSV","名次、分数、历史区间、组号及同批待查数。"],
       ["/api/pending","待核查CSV","原标签、目标月、阻塞原因及同批入选数。"]],[110,90,277],2.6)
    h("3.1　输入约束与验收条件",True)
    p("UTF-8月表须含month、product、count。旧表的split标注开发期、验证期等时段。系统保留此列以兼容旧表，仅按起止月限定评分范围，保留区间前的历史。输入上限为2 MiB、5万行和100类产品，每次可复核1至36个月，名额1至100。")
    p("缺失数据的解释依赖假设[4]。若整列缺少complete，仍按旧表计算，在界面及导出行标注“完整性未声明”。有此列时，1表示已完结，0暂停相关窗口，空白或非法值按行号退回。")
    p("验收要求两表互斥、行数与页面相符、补正可复算。为支持反复筛选，规模实验前将分析与主名单导出的本机P95目标暂定为1秒。")

    a.new("评分实现与独立复算")
    h("3.2　评分与逐月追溯",True)
    p("服务读取配置后按原标签建月历。代码1检查当月与前12个月，缺月暂缓，重复键退表。对照清单，缺类逐月待查，额外产品提示后仍参与排名。")
    path="complaints_analyzer/phase4.py"
    code_lines=(ROOT/path).read_text(encoding="utf-8").splitlines()
    start=next(i for i,line in enumerate(code_lines,1) if "past = calendar[i - WINDOW:i]" in line)
    a.code("代码1　历史切片与暂缓分支",path,start,start+6)
    p("历史中位数记为m，MAD为各月计数与m之差的绝对值的中位数。代码2取尺度max(1, 1.4826×MAD)。当月计数超出m的部分除以尺度即为得分，下降或持平记零。仅正分可入选，同分按月份、原标签升序排列。页面显示两位小数，排序用原精度。")
    a.code("代码2　复用阶段二的中位数与尺度下限","complaints_analyzer/phase2.py",83,85)
    fig(3,"验证期复核界面。按月查看入选项，右侧展示历史参照与同组月份","workbench.png",width=389)
    top=records(ROOT/"evidence_phase2/top20.csv")[0]
    assert (top["product"],top["month"])==("Debt collection","2024-04")
    count,med,mad,scale0,score=(float(top[k]) for k in ("count","baseline","mad","scale","score"))
    assert abs(scale0 - 1.4826*mad)<1e-10 and abs((count-med)/scale0-score)<1e-10
    feb=panel["2024-02","Debt collection"]
    p(f"图3中，2024年4月债务催收共{count:,.0f}条，历史中位数为{med:,.1f}条，MAD为{mad:,.1f}条。超出中位数的{count-med:,.1f}条除以{scale0:.4f}，得{score:.2f}分，排名第一。切到2月可查{feb:,}条及其参照月份。")
    h("3.3　评分与测试同时出错怎么办",True)
    p("参考程序另写月历、评分与分组。代码4用两倍中位数和四倍MAD作有理数复算，对照HTTP响应。评分相对与绝对容差均为10的负12次方，名次和组号须相同。")
    p("在测试中，我们将尺度下限临时调为2。历史12个月均为10、当月为40的样例仍排第一，得分从30降至15。参考程序检出了错误。仅核对首名会漏掉这一错误。")

    a.new("集成验证与规模实验")
    h("4　系统级评估")
    h("4.1　一次复核任务何时算成功",True)
    p("在Windows 11与Python 3.14.5下，用PyCharm运行83项测试，阶段四占39项。表3的18个接口场景和18项浏览器自动走查均通过。后者在1360×850桌面视口测15项，在390×844窄屏测3项。三组检查有重叠，分别报告。")
    t("表3　从输入到响应的接口任务及通过数",["任务","成功条件","通过数"],[
        ["有效输入","两期面板、零波动、改计数、行序变化、无增长均与预期相符。","6/6"],
        ["暂缓与并存","缺月、未完结、改名有原因。另查两表互斥，行数各自相符。","4/4"],
        ["拒绝输入","负数、错月、多列、反序区间、零名额、重复键均由三接口拒绝。","6/6"],
        ["纠正恢复","去重后得30分，补回缺月后原名单逐行恢复，服务均无需重启。","2/2"]
    ],[77,345,55],2.7)
    p("阶段二验证期前20名的顺序与得分全部复现。对照阶段三记录和独立复算结果，表4同时列出逐项一致数与界面归组数。归组只改变浏览方式，未入选或缺失的月份会中断连续段。")
    t("表4　两期独立复算与名单核对",["区间","评分及名次一致","入选","归组","导出","最长连续段"],[
       ["2023—2024年","144/144","20","10","20","债务催收，连续6个月"],
       ["2025年","72/72","10","6","10","汇款与货币服务，连续5个月"]],[84,88,42,40,40,183],3)
    p(f"同一服务核对六类清单，先验证后保留，各预热并串行测30次。P50为{v['p50_ms']:.2f}和{tst['p50_ms']:.2f}毫秒，P95为{v['p95_ms']:.2f}和{tst['p95_ms']:.2f}毫秒。均读624行，未分段计时，差异不能归因于评分数。")
    h("4.2　增加输入行数会怎样影响等待时间",True)
    p("另设规模实验，按轮次改变五档输入的顺序，均关闭清单核对。合成表固定100个标签、24个目标月和20个名额，只增加更早的历史，保持2,400项评分。每档预热后测30轮，升序第15、29个值为P50、P95，见图4的粗线终点与圆点。")
    fig(4,"四档合成输入的延迟与Python分配峰值。各档评分窗口相同",scale_plot(scale))
    p(f"合成表由5千行增至5万行，P95由{small:.2f}增至{large:.2f}毫秒。同期轮测的624行真实表P95为{actual:.2f}毫秒，因标签和评分较少而单列。五档均达到暂定目标。50,001行仅900,038字节，三接口均因行数超限拒绝，随后重试真实表成功。")
    p("计时覆盖分析、导出及响应解析。另以tracemalloc测同进程客户端与服务端的Python分配峰值。未计冷启动、渲染、待查下载和人工操作。30轮难以刻画极端延迟，结果不支持并发或接近2 MiB时的性能承诺。")

    a.new("历史缺口与名单稳定性")
    h("5　缺失数据如何改变复核决定")
    h("5.1　缺少一个历史月，暂缓还是填零",True)
    p("对六类产品和2022年12个历史月逐一做配对实验。每轮从完整表出发，代码3在同一位置分别删行和填零。固定验证期与20个名额。原名单至少一项退出就记为成员改变，仅名次互换不计。")
    a.code("代码3　同一产品月的配对扰动","scripts/phase4_gap_study.py",33,37)
    p("删去1月只影响2023年首月，删去12月影响全年，累计6×（1＋…＋12）＝468个窗口次。144份扰动排名均经独立复算。图5前两列统计名单改变的轮数，末列另列整类漏传的后果。")
    fig(5,"单月缺失使名单改变的轮数（左、中）与整类漏传使原名单退出的条数（右）",omission_plot(gaps,coverage))
    h("5.2　名单稳定能否排除评分偏差",True)
    p("暂缓使50轮名单改变，原入选的67项次转入待查。填零只改变19轮名单，却改动了253项次得分。图6把这两种变化交叉统计，入选成员相同的53轮中，有40轮共改动150项次得分。")
    fig(6,"误填零的72轮配对结果。百分比以轮为单位，改动按产品月累计",cross_plot(cross))
    p("支票或储蓄账户的12轮填零都保留了原名单，累计却有53项次改分。我们选择暂缓并保留原因。72次删行累计产生468条待查，一条补录可恢复多个窗口，不能据此推算人工核查次数。")
    h("5.3　整类产品漏传，待查为何仍为零",True)
    p("先固定完整面板的六类原名，再轮流删去一类的104行。每轮剩520行，验证期可评120项，仍选满20条。不传清单时六轮均无待查。传入清单后，六轮均指出所缺产品，各列24个待查月。将其余行全部标为完整，结果相同。")
    p("同一份删减表启用清单前后排名不变。与完整表相比，漏传债务催收使原名单退出7条。若用漏传车辆贷款后的五个原名反推清单，界面仍显示一致、零待查。清单须事先向上游确认。六轮结果不能估计真实漏传率。")

    a.new("交接实验与人工监督")
    h("6　从系统输出到人工复核")
    h("6.1　只收到一张名单，能核对哪些信息",True)
    p("按产品与月份配对两阶段验证期的20条记录。表5检验交接文件能直接提供哪些信息。每项只统计主表中可查且与参考值一致的行。")
    t("表5　对相同20条记录逐行核对，单元格为直接可查且与参考值一致的行数",["交付物","当月计数","得分","历史起止","连续组号","待查总数","输入指纹"],[
      ["阶段二","20","20","20","0","0","0"],["阶段四","20","20","20","20","20","20"]],[74,72,54,72,68,68,69],2.5)
    p("旧表重新排序也能识别连续月份。新表逐行给出组号与批次信息。20行来自同一批次，无法推算人工工时。范围指纹不能发现导出后改写的单元格，存疑时应从原表重新导出比对。")
    h("6.2　名额排满后，谁还在等复核",True)
    p("浏览器实测中，12个月均100条时，末月130条得30分，另传137条得37分。若重复提交末行，两项下载均停用。删掉重复行后以同名文件上传，下载恢复为30分。")
    p("删去车辆贷款或租赁2022年2月的741条计数后，144项中只剩142项可评分。2023年1月与2月原排第4和第11，均转为待查。汇款与货币服务2024年10月由第21升至第19，支票或储蓄账户2023年3月由第22升至第20。图7中主名单仍有20行，另有两项需要交接。")
    fig(7,"混合输入的实机界面。主名单与待核查表分别下载，右侧指出缺失的历史月","mixed.png",width=444)
    case=next(r for r in records(E/"mixed_case.csv") if r["product"]=="Vehicle loan or lease" and r["month"]=="2023-02")
    p(f"填零使车辆贷款2023年2月从{float(case['full_score']):.4f}降至{float(case['zero_score']):.4f}分，排名由{case['full_rank']}退至{case['zero_rank']}。两表需核对行数与范围指纹。指纹涵盖输入、区间、名额、模型和预期清单。同名重传完整面板，待查归零，原20行恢复。")
    h("6.3　故障模式与使用边界",True)
    p("按提示局限、支持纠错的原则[5]，表6定性列出风险。月结未确认或清单不符时，即使名额已满也不能结案。缺少客户总数和真实标签，不能据排名判定企业责任或消费者风险。",after=2)
    t("表6　故障、发现方法及处置",["故障或误用","可能性 / 后果","如何发现","系统与人工处置"],[
       ["缺月已补零","中 / 高","回查源表","已填零无法自动识别，核实后重新导入。"],
       ["重复或改名","中 / 高","行号、历史不足","重复键拒绝整表，更名分别积累历史。"],
       ["月份未完结","中 / 高","查月结日与声明","标0暂缓，空值拒绝，未声明先查月结。"],
       ["整类未导入","中 / 高","比对预期清单","缺类逐月待查，无清单须向上游核实。"],
       ["漏交待查表","中 / 高","核对待查数与指纹","接手者索取同批清单，补正后逐月核销。"],
       ["误并或判责","中 / 高","展开逐月轨迹","人工区分事件，结合渠道与业务变化复核。"],
       ["夹带个人信息","低 / 高","核对列名及产品名","拒绝多余列，导入前人工检查自由文本。"]
    ],[79,78,101,219],2.2,12.2)

    a.new("个人贡献与大模型协作")
    h("7　成员分工与大模型协作")
    p("表7列出我们在评分、输入与交接方面的分工。程序测试和浏览器走查均为自动执行。")
    t("表7　成员分工与交叉核对内容",["成员","负责的问题","对应工作与核对依据"],[
       ["孙永滔","接入后会算错吗？","确定窗口与名额，要求先冻结两期原结果。核对表4及216项复算记录，检验分数有误却排名不变的反例。"],
       ["孙永滔","输入放大会慢多少？","按图4比较固定评分量下的耗时与内存，复核超限后能否恢复，限定计时结论。"],
       ["孙永滔","暂缓评分是否值得？","据图5、图6比较两种处置的代价，区分40轮名单不变却改分与67项次原入选转待查。"],
       ["束琪遇","哪些能补查，哪些退回？","区分缺月、缺列、标0与非法值，对照表3和月结样例核查错误行与同名重传。"],
       ["束琪遇","归组会不会漏掉某个月？","按原标签复核债务催收连续6个月、学生贷款跨年5个月以及断月样例，对照组数和导出行数。"],
       ["束琪遇","两张表来自同一批吗？","按图7核对两表范围指纹与递补名次，用删类样例区分无清单和有清单的待查数。"]
    ],[57,132,288],2.4,12.2)
    p("我们在交接核对中发现，补数前后，债务催收2024年4月的得分相同且都排第一，组号却从4变为3。组号只在本批次内有效，跨批次要用产品原名和月份对齐。")
    h("7.1　从提问到可检查的结果",True)
    p("我们使用生成式AI辅助编程、操作开发环境、运行实验与整理图文。表8中的24条提示词按任务归纳，包含根据审阅意见补写的追问。复算只能检验实现，我们仍需判断假设是否合理。")
    prompts = [
      ["1","老师换一份CSV，怎么证明程序确实重算了？保留原表的校验，也让我能传自己的表。","保留固定面板校验，为新表单独检查格式。上传末月137条的新表，页面得分变为37。"],
      ["2","我的20个名额是两年合计。能把产品、月份和名次逐行对上吗？只数行数我不放心。","对照阶段二的20条原名单和阶段三两期216个评分与排名，表4列出逐项核对结果。"],
      ["3","前12个月都是100，现在变成130，分母为零怎么办？把怎么算的也显示出来。","保留尺度下限1，提示零波动。130条得30分。改回100条后得零分，不占名额。"],
      ["4","少了一个月和这个月真是零，页面能区分吗？误填零会让谁掉出前20名？","用同一历史月分别删行和填零。车辆贷款2023年2月在误填后从第11降至第25。"],
      ["5","暂缓反而让名单变动更频繁，还能说它更好吗？帮我算算原本入选的有多少要补查。","与完整表配对后发现67个原入选项次转待查。实际补查范围还包括原来未入选的月份。"],
      ["6","1月和3月入选，2月没进。程序会合并吗？故意合错一次，看检查能不能发现。","模拟跨过2月的错误归组。按相邻自然月重建连续段，验证程序检出了错误。"],
      ["7","20条变10组，会不会以为少了10条？在归组视图实际点一次下载。","切换到同组2月，核对8,772条后导出。下载文件仍有20条月度记录。"],
      ["8","故意让导出少写一行，测试还能全过吗？它到底核对哪些字段？","删掉末行，评估中止。正常流程核对原标签、月份、名次、计数、分数、组号和批次。"],
      ["9","名额从20改成5，没重算还能下载吗？请在页面上试一次。","改名额后清空旧结果并停用导出。重算得到5条。混合案例还检查了待查表按钮。"],
      ["10","别只挑最快一次。点击分析到拿到文件能全程计时吗？慢的几次也要留着。","逐轮记录接口耗时，报告P95。未计页面绘制、启动和人工操作，不能代替全程耗时。"],
      ["11","旧标签本月没记录，新标签又只有一个月，这两件事能一起提示吗？","保留两个标签，分别提示当月记录缺失和历史不足，避免把两个序列直接拼接。"],
      ["12","评分项数和输入行数混在一起，怎么判断是哪一项拖慢了计算？","两期均解析624行。另用合成表固定评分量、改变总行数，单独观察输入规模的影响。"],
      ["13","老师从哪找到每个数字的来源？把改名、缺月和重复行纠错的演示也写清楚。","将原表、程序与记录链接到固定版本，补充七份情境样例和附录A的演示步骤。"],
      ["14","你说能处理5万行，我们只测了624行，这个结论是不是太早了？分几个规模测时间和内存。",f"加入四档合成输入和一档超限输入。5万行P95为{large:.2f}毫秒，50,001行由三接口拒绝。"],
      ["15","有20条入选，另有2条不能评分。我把文件交给别人，他怎么知道还有2条没处理？","主表增加待查数，另可下载待查明细。浏览器逐项核对两表批次，补回源月再检查原名单。"],
      ["16","从20条变成10组就能证明效率提高吗？要怎样设计实验才有说服力？","按表5比较同一批记录的六项查阅任务。建议下一步交叉盲测漏查和用时，暂不推算工时。"],
      ["17","算错了但前20名刚好没变，原来的验收是不是发现不了？帮我查72轮里有多少次。","把得分变化与名单变化交叉统计，发现40轮成员不变却有150项次改分，见图6。"],
      ["18","请先别接受我的方案。假如你反对暂缓评分，能否从覆盖率和人工复核成本两方面质疑它？哪些质疑有实验依据？","反对意见有依据。暂缓改变50轮名单，补零为19轮。468条待查可按缺失源月合并核查。实际增加的工时仍需实测。"],
      ["19","如果老师现场拿来一份没见过的表，哪里最容易出问题？按风险给我设计几个能当场验证的测试。","先查缺月、改名和重复键，再把末月改为137条重传，确认得分随输入变化。"],
      ["20","程序和测试都由你写，假如你对需求理解错了，会不会两边一起错？我们怎样设计一套不依赖原评分代码的检查？","另用有理数复算，并把原程序尺度下限故意改为2。首名没变，仍检出30变15的错误。共同的规则误读还需要人工检查。"],
      ["21","我们一直查缺月，可如果整个产品都没导进来，程序怎么知道它应该存在？待查为0就能说明数据齐了？先查代码，再做反例。","原程序只检查已出现的产品。固定六类原名后逐类删除。无清单时六轮均无待查，有清单时每轮指出缺哪一类及受影响的24个月。"],
      ["22","我们用72轮说明不能随便补零，那没写complete凭什么默认完整？直接拒绝又跑不了旧表。两边怎么兼顾？","整列缺失时沿用旧表计算，页面与导出行注明“完整性未声明”。有列时空白或填2均退回并标行号。车贷2024年1月标0，验证期内12项暂缓。"],
      ["23","上次保留期只有72项，为什么P50反而更高？先核对顺序和计时范围，别猜是电脑的问题。",f"核对两次逐轮记录。本次先验证后保留，P50分别为{v['p50_ms']:.2f}和{tst['p50_ms']:.2f}毫秒。高低顺序改变，未分段测量，无法归因。"],
      ["24","这次改的是输入提示。先固定原结果，逐项对分数、名次、入选和组号。只要分数变了，哪怕名单没变也先停。","冻结两期输出和六份旧样例。216项逐项一致，20条和10条名单的顺序不变。旧样例原有结果均通过核对。"],
    ]
    head = ["编号","我们给AI的提示词","AI给出的建议或采取的行动"]
    t("表8　研究中的提问与核验（按任务归纳）",head,prompts[:11],[35,221,221],2.1,12.1)

    a.new("反例、协作记录与结论")
    t("续表8　对处置策略、覆盖范围和复算方法的追问",head,prompts[11:],[35,221,221],2,12.1)
    a.code("代码4　第20问采用的独立复算方法","scripts/phase4_independent.py",69,75)
    h("8　结论与下一阶段")
    p("两期216项复算相符，仍不足以证明输入完整。填零可能改变分数却不改变名单，漏传整类甚至可能留下零待查。交接时应分别核对产品清单、月结声明和待查明细。")
    p("阶段五由孙永滔实现缺口影响提示与计时，束琪遇准备未见案例及参考答案。待界面与答案固定，交替分配同难度任务，盲核漏查数、定位错误和用时。只有漏查减少且定位错误不增加，才采用新提示。")

    a.new("参考文献、修订与复现")
    h("参考文献")
    refs=(ROOT/"docs/phase3_report/报告3_可编辑稿.md").read_text(encoding="utf-8")
    for line in refs.splitlines():
        if re.match(r"^\[[123]\] ",line):
            n(re.sub(r"\[([^\]]+)\]\((https://[^)]+)\)",lambda m:link(m[1],m[2]),line))
    n("[4] Rubin D B. Inference and Missing Data. Biometrika, 1976, 63(3), 581–592.<br/>"+
      link("DOI 10.1093/biomet/63.3.581","https://doi.org/10.1093/biomet/63.3.581")+".")
    n("[5] Amershi S, Weld D, Vorvoreanu M, et al. Guidelines for Human-AI Interaction. CHI, 2019, 1–13. "+
      link("DOI 10.1145/3290605.3300233","https://doi.org/10.1145/3290605.3300233")+".")
    h("附录A　修订说明与复现路径")
    t("表A1　前期反馈与本次修订",["反馈来源与问题","采取的行动","证据位置","仍需验证"],[
      ["阶段一 · 题目与过程","明确研究题目，展示代码与提问。","代码1至4、表8","操作与理解。"],
      ["阶段二 · 产品月构建","以946条记录说明按原名汇总。","图1、第2.1节","分类能否合并。"],
      ["阶段三 · 反馈待定","保留原选型，暂不归纳教师意见。","第2.2节、表1","收到批阅后补录。"],
      ["自查 · 完整性","分查产品与月结，复算旧表。","第5.3节、表6","漏查与耗时。"]
    ],[110,172,99,96],3,12.5)
    h("A.1　图表与文件对照",True)
    n("下列文件按仓库目录列出。未另标目录的文件均在evidence_phase4/内。")
    for desc,folder,names in [
        ("第2节","evidence","full_run.json cross_tables.csv"),
        ("图1","evidence_phase2","panel.csv top20.csv metrics.json"),
        ("表1","evidence_phase3","summary.csv trials.csv decision.json"),
        ("图2","configs","phase4.json phase4_scale.json"),
        ("表2","docs","phase4_protocol.md phase4_independent.md phase4_coverage.md"),
        ("表3、4","evidence_phase4","run_log.txt tasks.csv comparison.csv groups.csv"),
        ("图3、4","evidence_phase4","workbench.png metrics.json latency.csv scale.csv scale_latency.csv"),
        ("图5、6","evidence_phase4","gaps.csv gap_cross.csv coverage.csv coverage.json completeness.csv"),
        ("表4、5","evidence_phase4","independent_scores.csv artifact_tasks.csv independent_gaps.csv"),
        ("图7","evidence_phase4","mixed_case.csv mixed_selected.csv mixed_pending.csv corrected_selected.csv"),
        ("表6、8","evidence_phase4","browser.json omitted.png mixed.png duplicate.png"),
        ("演示","data/phase4","normal.csv duplicate.csv mixed.csv omitted.csv")
    ]:
        prefix = "" if folder=="evidence_phase4" else folder+"/　"
        a.p(desc+"　"+prefix+"　".join(source(name,folder+"/"+name) for name in names.split()),
            10,12.6,False,after=2.0,color=GREY)
    prev=json.loads((E/"baseline/compatibility.json").read_bytes())["commit"]
    n("第23问　上次计时　"+link(prev[:7]+"/evidence_phase4/latency.csv",REPO+"/blob/"+prev+"/evidence_phase4/latency.csv")
      +"　　 第24问　"+source("baseline/compatibility.json","evidence_phase4/baseline/compatibility.json"))
    h("A.2　复现与演示",True)
    p("项目根目录使用Python 3.10及以上版本和标准库。启动后用Ctrl+C停止，再跑实验。末行核验复跑结果，省略路径可查提交记录。浏览器依赖见"+source("README.md","README.md")+"。")
    n("python -m complaints_analyzer.phase4_server<br/>python scripts/run_phase4.py<br/>python scripts/verify_phase4.py results/phase4")
    p("按图3归组并导出20行，按图7交接两表并补回缺月。再选“整类产品缺失”，分别启用和关闭参考清单重算。规模方案固定于"+link("cd00adc",REPO+"/tree/cd00adca695827ed310800b7bbefdbccbb1d09c5")+"，浏览器脚本为scripts/run_phase4_browser.py。")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir",type=Path,required=True)
    parser.add_argument("--fonts",type=Path,default=Path("C:/Windows/Fonts"))
    args=parser.parse_args()
    for family,file in [("CN2","simsun.ttc"),("CN2B","simhei.ttf"),("Mono","consola.ttf")]:
        pdfmetrics.registerFont(TTFont(family,str(args.fonts/file)))
    pdfmetrics.registerFontFamily("CN2",normal="CN2",bold="CN2B")
    paper=Paper(args.output_dir)
    article(paper)
    paper.finish()
