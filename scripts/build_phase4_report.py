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


ROOT = Path(__file__).resolve().parents[1]
E = ROOT / "evidence_phase4"
REPO = "https://github.com/Syt142/financial-complaints-analysis"
CODE = "609f8a9493bf322eb4ed025616afdc1b9618a4e7"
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
    d = Drawing(WIDTH, 123)
    nodes = [
        ("输入与校验", "汇总 CSV、月份、名额", "检查列、类型与重复键"),
        ("按标签建月历", "回看连续 12 个月", "核对缺口与完结标记"),
        ("评分与排序", "载入配置，滚动 MAD", "取正分前 K 名并归组"),
        ("人工复核", "浏览器展示月度依据", "CSV 导出原名单与组号"),
    ]
    boxw = (WIDTH - 3 * 16) / 4
    for i, (name, top, bottom) in enumerate(nodes):
        x = i * (boxw + 16)
        d.add(Rect(x, 54, boxw, 63, strokeColor=RULE, strokeWidth=.6,
                   fillColor=TINT if i == 2 else white))
        label(d, x + boxw/2, 100, name, 11, TEAL, "middle", True)
        label(d, x + boxw/2, 82, top, 9.3, INK, "middle")
        label(d, x + boxw/2, 67, bottom, 9.3, INK, "middle")
        if i < 3:
            edge = x + boxw
            stroke(d, edge, 86, edge + 12, 86, TEAL, 1)
            d.add(Polygon([edge+15,86,edge+10,89,edge+10,83],fillColor=TEAL,strokeColor=None))
    for i, text in enumerate(("无效文件 → 拒绝并定位", "历史不全 → 待核查",
                              "内存计算 → 记录耗时", "逐月追溯 → 人工判断")):
        x = (boxw + 16)*i + boxw/2
        stroke(d, x, 54, x, 43)
        label(d, x, 32, text, 9.5, OCHRE if i < 2 else GREY, "middle")
    stroke(d, 0, 24, WIDTH, 24)
    label(d, WIDTH/2, 8, "本机 HTTP 接口　　输入文件按次处理　　输出含输入指纹　　日志记录接口、状态码与耗时", 10, GREY, "middle")
    return d


def latency_plot(timings):
    d = Drawing(WIDTH, 147)
    x0, y0 = 37, 22
    for value in (0, 10, 20, 30, 40, 50):
        y = y0 + value * 1.91
        stroke(d, x0, y, WIDTH-7, y)
        label(d, x0 - 7, y-3, str(value), 9.6, GREY, "end")
    label(d, 0, 133, "分析与导出耗时（毫秒）", 10, INK)
    for top, split, name, col in [(0,"validation","验证期",TEAL),(1,"test","保留期",OCHRE)]:
        left = WIDTH - 143 + top*78
        stroke(d, left, 136, left+15, 136, col, 1.5)
        label(d, left+20, 133, name, color=col)
        last = None
        for item in (x for x in timings if x["split"] == split):
            i = int(item["repeat"])
            x = x0 + (i-1)*(WIDTH-45)/29
            y = y0 + float(item["elapsed_ms"])*1.91
            if last:
                stroke(d,*last,x,y,col,1)
            d.add(Circle(x,y,1.65,fillColor=col,strokeColor=None))
            last = (x,y)
            if not top and i in (1,5,10,15,20,25,30):
                label(d,x,7,str(i),9.5,GREY,"middle")
    return d


def omission_plot(gaps):
    names = [("Checking or savings account","支票或储蓄账户"),("Mortgage","房贷"),
             ("Vehicle loan or lease","车辆贷款或租赁"), ("Debt collection","债务催收"),
             ("Student loan","学生贷款"),("Money transfer, virtual currency, or money service","汇款与货币服务")]
    d = Drawing(WIDTH, 157)
    label(d,0,143,"各产品分别移除 12 个历史月中的一个",10,INK)
    for j, (key, title, col) in enumerate([("guarded_replacements","暂停相关评分",TEAL),
                                           ("zero_replacements","误填零",OCHRE)]):
        start = 109 + j*183
        label(d, start+68, 122, title+"（轮）",10,col,"middle",True)
        for i,(product,name) in enumerate(names):
            rows = [r for r in gaps if r["product"] == product]
            assert len(rows) == 12
            count = sum(int(r[key]) > 0 for r in rows)
            y = 105-i*18
            if not j:
                label(d,4,y-3,name)
            d.add(Rect(start,y-4,134,8,fillColor=TINT,strokeColor=None))
            d.add(Rect(start,y-4,134*count/12,8,fillColor=col,strokeColor=None))
            label(d,start+143,y-3,f"{count}/12",10,col)
    stroke(d, 0, 4, WIDTH, 4)
    return d


class Paper:
    def __init__(self, out):
        self.out = out
        out.mkdir(parents=True, exist_ok=True)
        self.pdf = Canvas(str(out/FILE), pagesize=A4, invariant=1)
        self.pdf.setTitle(TITLE + "——投诉复核系统的集成与评估")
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
        c.setFont("CN2",9)
        c.drawString(LEFT,H-42,TITLE if self.page>1 else "孙永滔　束琪遇")
        c.drawRightString(W-LEFT,H-42,"阶段四　集成系统与评估")
        c.setStrokeColor(RULE)
        c.setLineWidth(.55)
        c.line(LEFT,H-50,W-LEFT,H-50)
        c.drawCentredString(W/2,33,str(self.page))

    def p(self, text, size=10.8, lead=15, indent=True, before=0, after=5,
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
            c.setFont("Mono",9)
            c.drawRightString(LEFT+23,ypos,str(first+i))
            c.setFillColor(INK)
            c.setFont("Mono",10)
            assert pdfmetrics.stringWidth(line,"Mono",10)<WIDTH-34, line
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
    m = json.loads((E/"metrics.json").read_bytes())
    gaps = records(E/"gaps.csv")
    times = records(E/"latency.csv")
    tasks = records(E/"tasks.csv")
    groups = records(E/"groups.csv")
    log = (E/"run_log.txt").read_text(encoding="utf-8")
    browser = json.loads((E/"browser.json").read_bytes())
    panel = {(r["month"],r["product"]): int(r["count"]) for r in records(ROOT/"evidence_phase2/panel.csv")}
    assert len(panel)==624 and sum(panel.values())==1698605
    assert hashlib.sha256((ROOT/"evidence_phase2/panel.csv").read_bytes()).hexdigest()==m["panel_sha256"]
    assert "PYCHARM_HOSTED=1" in log and "Ran 60 tests" in log and "PHASE 4 COMPLETE" in log
    assert len(tasks)==16 and all(r["passed"]=="True" for r in tasks)
    assert len(groups)==16 and len(browser["cases"])==9 and not browser["faults"]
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
    p("阶段四　集成系统与评估　　　2026年12月20日",10.4,14,False,after=7,align=1,color=GREY)
    n("项目仓库　"+link("github.com/Syt142/financial-complaints-analysis",REPO)
      +"　　提交标签　"+link("phase-4-submission",REPO+"/tree/phase-4-submission")
      +"<br/>系统与运行记录　"+link(CODE[:7],REPO+"/tree/"+CODE)
      +"　　阶段三方法与选型依据　"+link("phase-3-submission",REPO+"/tree/phase-3-submission"))
    p("<b>摘　要　</b>金融投诉按月排名时，缺失记录会改变历史参照，持续增长也可能占用多个复核名额。我们将六类产品的624个产品月接入本地复核系统，检验评分、归组与导出的一致性。系统复现了此前216个产品月的评分和排名，验证期20条线索归为10组。逐次删去一个历史月的72轮对照中，补零有19轮改变前20名，暂缓相关评分有50轮改变名单。我们据此将缺口单列待查，保留逐月明细。真实事件边界与人工复核时间仍待现场评估。",10.5,14,False,before=3)
    p("<b>关键词　</b>金融投诉　产品月　滚动中位数绝对偏差　缺失数据　系统评估",10.3,14,False)
    h("1　引言")
    p("2024年1月至6月，债务催收连续六个月进入同一份复核名单。逐月打开六条记录，容易忽略持续增长的过程。若把它们合成一次事件，又可能掩盖不同成因。另一个更隐蔽的问题是，某个月恰好少了一行，程序还能否给出有依据的分数？")
    p("我们沿用阶段三选出的12个月滚动MAD，将研究推进到人工复核环节。本文考察三个问题。接入浏览器后，评分和名单能否逐项复现？相邻月份能否一起查看且保留原始线索？历史缺月时，系统应当给出什么结果，复核人员又会失去哪些信息？")
    h("2　从原始投诉到可复核的产品月")
    p("教师提供的快照共8,925,381,287字节，含16个字段、16,545,376条投诉。程序逐条读取，以收件日期的UTC年月和产品原标签为键计数。有无公开叙述均计入。每个产品在一个自然月的记录数形成一个产品月。图1以车辆贷款或租赁为例，2024年6月的946条记录汇为一行。")
    fig(1,"产品月的构建与相邻月份计数（单位为条）",grouping_figure(WIDTH,panel))
    h("2.1　产品更名后，历史还能接着用吗",True)
    p("2023年8月，月表同时记录了77,311条旧征信标签投诉和20,736条新标签投诉。若直接首尾拼接，就要解释该月如何处理，以及两类的覆盖范围是否等价。我们保留原标签分别计数，按完整月份筛选样本。新标签进入应用时也独立积累历史，避免把一次更名解释成当月突然增长。")
    p("2017年5月至2025年12月，六个原标签连续覆盖104个月，共1,698,605条投诉。验证期六类产品的452,936条仅占同期全库的11.25%。投诉库反映主动提交并进入记录的投诉[1–2]，排名用于安排核查顺序，结论适用于这里观察到的产品和时段。")

    a.new("选型依据与端到端架构")
    h("2.2　沿用阶段三的选型依据",True)
    p("2017年5月至2018年4月用于积累历史，之后至2022年12月为开发期。表1沿用阶段三同位置、同复核比例的单点注入实验。每种方法在每期评估200次25%增长。验证期按检出率距最佳值3个百分点以内确定候选，只有滚动MAD入围。随后才评估2025年保留期。")
    prior = records(ROOT/"evidence_phase3/summary.csv")
    counts = {(r["split"],r["model"]):int(r["hits"]) for r in prior if float(r["fraction"])==.25}
    methods = [("mad","滚动MAD","核对当月计数与历史波动，逐项复算得分。"),
               ("seasonal","上年同月","依赖一年前的单点，需查参照月是否异常。"),
               ("iforest","孤立森林[3]","依赖开发期拟合与多项特征，解释需回查输入。")]
    t("表1　25%模拟增长的检出次数及复核要求",["方法","验证期","保留期","复核时需要查看什么"],
      [[name,f"{counts['validation',key]}/200",f"{counts['test',key]}/200",why] for key,name,why in methods],
      [83,60,60,274],3)
    p("保留期滚动MAD与同比法只差3次命中，但有56次仅前者命中、53次仅后者命中。系统因此需要给出每条线索的参照月份和分值。6个月窗口在验证期曾命中117次，属于敏感性分析。本次集成沿用原选择，便于把系统差错和模型差异分开。")
    h("3　系统需求与架构")
    p("我们把目标用户设为需要分配有限复核名额的分析人员。用户导入已汇总的月表，选择区间与名额，检查入选原因和缺口，最后下载名单。验证期名额20覆盖整个24个月，保留期名额10覆盖整个12个月。各月分数只取过去数据，最终排名要等所选区间结束后才能确定。")
    fig(2,"本机复核系统的数据流、处理分支与人工复核位置",architecture())
    p("图2中的两个接口分别返回分析结果和导出文件。浏览器以同一份CSV字节和起止月、名额调用两者。分析结果按可评分记录、待核查记录和汇总数组织，导出时重算并保留原标签、月、名次、分值、组号与输入指纹。参数一改，界面清空旧结果并停用下载，重算成功后再开放。")
    h("3.1　新文件进入系统时的约束",True)
    p("阶段三用文件指纹保证所有方法读取相同面板。演示时老师可能换一份表，因此新增独立导入入口，对新文件检查列名、重复键和数值。旧面板的指纹校验仍用于基准核对。系统只接收UTF-8月表，必填字段为month、product和count，兼容split及完整性标记complete。")
    p("我们将一次导入限制在2 MiB、5万行和100类产品内，单次评估至多36个月，名额1至100。服务只在本机接收请求，原始上传内容在内存中处理。程序记录接口、状态码和耗时。性能测量覆盖624行样本，上述输入上限仍需专项压力测试。")
    p("我们把跨模块的一致性作为验收条件。给定同一份表和同一组参数，下载行数应等于入选数，每行原标签、月份、名次、计数、分数与组号应能在分析结果中找到。即使本次运行没有候选，网页也应清楚区分“没有增长”和“历史不足”。")

    a.new("评分实现与交互案例")
    h("3.2　评分、解释与逐月追溯",True)
    p("复核台启动时读取版本化配置，按原标签建立完整月历。代码1检查当月与前12个月。缺口会影响后续历史窗口，只有满足完整性要求的产品月才进入评分。遇到重复键时，系统无法确定应该采用哪一行计数，会指出错误行并要求修正。")
    a.code("代码1　按月检查历史，记录暂缓原因","complaints_analyzer/phase4.py",140,146)
    p("设历史中位数为m，MAD为历史计数与m之差的绝对值的中位数。代码2取波动尺度为1与1.4826倍MAD中的较大者。分数取当月计数超过m的部分除以该尺度。仅保留正分，平分依次按月份和原标签排序，页面显示两位小数，排序使用原始精度。")
    a.code("代码2　复用前期基线的历史参照与尺度下限","complaints_analyzer/phase2.py",83,85)
    fig(3,"验证期实机界面。左侧为复核名单，右侧可切换同组月份并检查计算依据","workbench.png")
    p("图3中，2024年4月债务催收共12,912条，历史中位数5,721.5条，MAD为289.5条。由此得到尺度429.2127，正向偏差7,190.5条，得分约16.75，在144个产品月中排第一。点击同组2月可查到8,772条。虚线给出所选月自己的历史参照，切换月份时窗口随之移动。")

    a.new("系统验收与性能")
    h("4　系统级评估")
    h("4.1　怎样判断一次任务成功",True)
    p("我们将一次有效任务定义为读入指定数据、得到预期分数或名单，并核对下载文件。暂缓场景必须指出缺口且不得给相关月份打分。格式错误要求分析和导出两个接口同时拒绝。恢复场景要求在同一服务中更正文件后能重新得到正确结果。表2按预期行为分别计数。")
    labels=[("valid","有效输入","两期真实面板、零波动、改计数、打乱行序、无增长"),
            ("abstain","暂缓评分","历史缺月、当月未完结、原标签更名"),
            ("reject","拒绝请求","负数、月份13、额外列、区间反序、名额为零、重复键"),
            ("recovery","纠正后恢复","重复键被拒后重新上传正确样例，得分恢复为30")]
    t("表2　端到端接口任务的预期与观测",["任务","验证内容","通过数 / 总数"],
      [[name,detail,f"{m['checks'][k]['passed']} / {m['checks'][k]['total']}"] for k,name,detail in labels],
      [75,315,87],3.5)
    p("在Windows 11的PyCharm项目环境中，Python 3.14.5运行60项自动化测试，全部通过。表2的16个场景另经本机HTTP接口验证。我们还故意制造两种错误：下载文件少一行、把同一产品的1月与3月跨过2月归在一起。核验程序分别识别了这两种错误，第一种错误还会阻止成功指标的发布。")
    h("4.2　延迟、重复性与资源占用",True)
    p("每期先预热，再串行测量30轮。计时从发送分析请求开始，到导出完成并解析JSON和CSV为止。每次响应均与该期首次结果核对。按升序第15、29个值报告P50、P95。另用tracemalloc单测一次同进程客户端和服务端的Python分配峰值。表3与图4汇总实测结果。")
    lat=m["latency"]
    t("表3　两期完整请求的本机性能",["区间","评分数","导出行","P50（ms）","P95（ms）","分配峰值（KiB）"],
      [[name,str(m["comparison"][k]["scored"]),str(m["comparison"][k]["exported"]),
        f"{lat[k]['p50_ms']:.2f}",f"{lat[k]['p95_ms']:.2f}",f"{lat[k]['peak_kib']:.1f}"]
       for k,name in (("validation","验证期"),("test","保留期"))],[68,62,62,82,82,121],3)
    fig(4,"串行请求的逐轮耗时。横轴为运行次序，纵轴为毫秒",latency_plot(times))
    p("验证期多数轮次接近7毫秒，第1、7轮均超过43毫秒。若只报中位数，读者会看不到这些较慢的请求。30轮足以描述本次观测，尚难稳定估计更极端的尾部耗时。这里的计时不含启动、页面绘制与人工判断，分配峰值也只覆盖受跟踪的Python对象。")
    p("保留期的评分数减半，耗时却没有同比减半。两期都要解析同一份624行面板，固定开销可能解释一部分差异。各环节占比还需要分段计时才能确定。")

    a.new("历史缺月的配对对照")
    h("4.3　少一条历史记录，谁会退出前20名",True)
    p("在界面上给缺月加一句提示很容易。更难回答的是，如果我们让程序继续算，原来的复核决定还能否成立？我们从完整面板出发，每次只移除2022年一个产品的一个月。六类产品各做12轮，共72轮。每轮都从完整面板重新开始，保持验证期、名额、排序和其余计数一致。")
    p("代码3把同一个缺口分别交给两种处理流程。第一种保留缺失，暂缓所有依赖该月的评分。第二种在实验副本中把它填成零，模拟把缺失误认作没有投诉。两份前20名分别与完整面板比较。只要原名单有一项退出，就把该轮记为名单变动。名次互换且成员相同的轮次不计入。")
    a.code("代码3　同一位置配对生成缺行和补零副本","scripts/phase4_gap_study.py",33,37)
    p("删去2022年1月只影响2023年1月的历史参照，删去12月会影响2023年全年。每个产品有1至12个窗口依次受影响，六类合计468个窗口次。同一个产品月可能在不同轮次反复出现。未依赖缺口的所有窗口都保留了原分数。图5按产品列出名单发生变化的轮数。")
    fig(5,"单个历史月缺失后，验证期前20名成员发生变化的轮数",omission_plot(gaps))
    h("4.4　名单更稳定就更可靠吗",True)
    p("误填零在468个受影响窗口次中改变253个得分，只有19轮改变名单成员。暂缓评分则有50轮改变名单，共有67个原入选项次被移至待核查。两种策略在名单稳定性和计算依据上有明显取舍。若仅按名单相似度验收，补零反而表现更好，复核人员却难以知道参照已经被改写。")
    p("例如，车辆贷款或租赁在2022年2月实际有741条。把它改成零，2023年2月的得分由5.6075降至2.7269，退出原名单，2024年10月的汇款与货币服务进入。若留下缺口，2023年1月和2月都需补查。同一处录入问题最终影响了其他产品能否获得复核名额。")
    p("图5中的支票或储蓄账户提供了相反的例子。12次补零都保留了原名单，但受影响的分数累计改变53次。单看导出名单，会漏掉这些变化。为此，验收脚本既核对前20名，也要核对未入选的分数，才能发现尚未越过入选门槛的偏移。")
    p("我们选择保留缺口，同时把暂缓原因交给人工处理。名单内依然会有其他候选递补，因此只看导出的20行可能低估待查工作量。72轮是对指定历史区间的穷举扰动，结果描述政策对缺口的敏感性，不能换算成真实误报率。")

    a.new("复核负担、演示与风险")
    h("5　从评分结果到复核任务")
    h("5.1　连续月份怎样占用名额",True)
    p("阶段二验证期前20名的顺序与得分全部复现。进一步核对阶段三，两期合计216个产品月的计数、参照、得分、排名与入选状态均一致。我们先固定名单，再按同一标签的相邻自然月归组。代码4遇到未入选或缺失月份便中断连续段，表4给出界面归组与实际导出的差别。")
    a.code("代码4　相邻入选月归组，断月后另起一组","complaints_analyzer/phase4.py",119,125)
    t("表4　固定入选名单后的呈现方式对照",["区间","逐月条数","归组数","导出行数","最长连续段"],
      [["2023—2024年","20","10","20","债务催收，2024年1—6月"],
       ["2025年","10","6","10","汇款与货币服务，1—5月"]],[91,67,60,70,189],3)
    p("验证期的10组中，债务催收连续6个月、学生贷款连续5个月、车辆贷款或租赁连续2个月，其余7组各有1个月。视图减少了10个顶层条目，原始20行仍可展开核查。归组后不再加入第21名。一次持续增长可能涉及多件事，组数不能直接换算为事件数或节省的工时。")
    h("5.2　用新输入检验交互",True)
    p("我们在Edge中走查了从导入到下载的操作。正常案例中，切换到归组视图后导出仍有20行。困难样例的前12个月都为100条，当月130条，历史波动为零，尺度下限1使分数为30。把末月改为137后另存为新表，重新导入得到37分。这个分值随新增条数变化，不能解释为概率。")
    p("图6显示暂缓评分时的提示。移除2023年6月后，界面指出具体缺月。我们还检查了改名、未完结、修改名额后清除旧结果，以及390像素宽度下选择记录查看详情。")
    fig(6,"缺月样例的待核查提示。目标月为2024年1月","missing.png",331)
    p("图7的第15行重复提交同一产品月，程序无法判断两行能否相加，整表退回并停用下载。更正后重新上传，服务无需重启。")
    fig(7,"同一产品月重复时的错误行提示（局部）","duplicate.png",331)
    p("接口评估检查分数和下载字段，浏览器脚本检查页面与按钮状态。实际复核人员在时间限制下能否发现缺口，仍需单独测量。")

    a.new("故障分析与成员分工")
    h("6　故障、人工监督与使用边界")
    p("系统服务于月结后的回顾性筛查。公开投诉数据缺少活跃客户总数、未投诉人群和真实事件标签。数据公开、分类口径与消费者提交意愿都可能改变计数。我们将可定位的数据问题和需要人工解释的业务问题列在表5中。可能性与严重度是基于工作流程的定性判断，尚无线上发生频率。")
    t("表5　故障模式、发现方式与处置",["故障或误用","可能性 / 后果","如何发现","系统与复核人员怎样处理"],[
      ["缺月被填成零","中 / 高","对照原始月表和完整月历","保留缺口时暂缓相关评分。若已填零，须人工回查来源。"],
      ["同一键重复","中 / 高","导入时检查产品与月份","指出行号并整表拒绝。核实重复原因后重新导入。"],
      ["分类名称改变","中 / 中","旧标签缺月，新标签历史不足","分别提示，核对分类说明，确认口径后再处理。"],
      ["月份尚未完结","中 / 高","检查complete标记及截数日期","值为0时暂缓。省略标记即默认完整，需由提供者确认。"],
      ["连续增长被当成同一事件","中 / 高","展开每个月检查变化轨迹","保留月度下载和组号，人工区分起因，必要时拆开复核。"],
      ["误传原文或滥用排名","低 / 高","核对表头与报告用途","拒绝多余字段。人工检查产品名内容及导出文件去向，避免据此判责。"]
    ],[93,82,111,191],3.5)
    p("只限制列名无法保证单元格内容合规。产品名属于用户提供的自由文本，需在导入前检查。当前原型面向单机使用，没有多用户权限体系。复核人员发现突增后还需核对接收渠道、产品分类和业务变化，再决定是否发起调查。")
    h("7　成员分工与大模型协作")
    p("我们沿用上一阶段的分工，把验收拆成可以相互核对的问题。孙永滔侧重系统接入、评估设计和结果解释，束琪遇侧重输入口径、边界样例与导出核对。表6按责任归纳项目产物，程序实现、运行和排版中的AI参与见表7。")
    t("表6　个人分工与交叉核对内容",["成员","要解决的问题","本阶段对应工作与核对依据"],[
      ["孙永滔","接入后怎样确认沿用了原方法？","确定保留12个月窗口、整段预算和稳定排序的要求。对照表1及表4，检查216个评分与原前20名。"],
      ["孙永滔","怎样判断提示和归组是否有价值？","把缺月处理拆成配对对照，区分分数变化和名单变化。结合图5解释暂缓代价，明确归组后保留月明细。"],
      ["束琪遇","什么输入应当暂缓，什么要退回？","按产品、月份、计数与完结标记核对样例。用缺月、改名、重复键区分局部暂缓和文件拒绝。"],
      ["束琪遇","导出和界面是否说的是同一件事？","按月份检查连续段，核对6个月债务催收与跨年学生贷款。对照原标签、组号和导出行数，检查遗漏。"]
    ],[58,134,285],3.5)
    p("我们用同一道验收题检查两个环节。假如切换归组后只下载了10行，界面上的组数看似正确，复核人员却找不到其余月份。孙永滔负责明确“组数可以变化、原名单逐行保留”的判据，束琪遇负责按原标签和月份核对导出项。漏行测试正是为检查这种情况而设。")

    a.new("研究提问、验证与结论")
    h("7.1　我们如何把问题变成验收条件",True)
    p("我们使用Codex辅助编写Python与页面代码、构造对照实验、操作PyCharm、运行浏览器检查并整理图文。界面草图由图像生成工具辅助设计，图3、图6和图7取自运行中的程序。表7用第一人称按实际研究过程归纳提问，包含事后整理的追问。第三列记录可复查的操作与结果。")
    prompts=[
      ["1","老师换一份CSV，怎么证明程序重新算了？请保留原来的复现入口，再给新表一个能检查格式的入口。","AI保留冻结面板校验，为新表增加独立校验。浏览器上传末月137条的新表，得到37分。"],
      ["2","我说的20个名额是两年合计。能不能把接入前后的产品、月份和名次逐行对上？只看条数一样我不放心。","AI核对阶段二前20名，并将两期216项评分和名次与阶段三逐项比较，结果一致。"],
      ["3","前12个月都是100，突然变成130，分母为零怎么办？把处理办法和数字一起显示出来。","AI复用尺度下限1，显示零波动提示。把当月改回100后得0分，名单留空。"],
      ["4","少一个月和这个月确实为零，页面能区分吗？再做一组补零对照，看看谁会掉出前20名。","AI逐次移除2022年的72个产品月。补零改变19轮名单，暂缓改变50轮，图5分产品列示。"],
      ["5","暂缓反而让名单变化更多，还能说它更好吗？帮我把原本能入选、现在要补查的数量算出来。","AI对照完整表，得到67个原入选项次。正文同时列出可追溯性和暂时损失的覆盖。"],
      ["6","以前把1月和3月都选了，如果2月没进去，它们会不会被误合并？故意合错一次，看测试能否发现。","AI把1月和3月放进同一组，核验程序发现了错误。正常运行时，缺失或未入选的月份会中断归组。"],
      ["7","名单从20条变成10组，老师会不会以为我们删掉了10条？请在归组视图实际点一次导出。","AI在浏览器切换归组，打开2月并下载，确认仍有20行。表4列出归组和导出两种计数。"],
      ["8","如果程序少写一行，评估脚本还能全绿吗？我想知道它到底检查了哪些字段。","AI临时模拟漏写末行，脚本识别数量差异并阻止成功指标发布。正常任务另核对分数、组号和输入指纹。"],
      ["9","我把名额从20改成5，还没点重算，能不能把旧名单导出去？这一步也请在界面上测。","AI让输入变更立即清空旧结果并停用下载。浏览器确认重算后只显示5条。"],
      ["10","别只挑最快一次。能不能从点分析到拿到CSV都计时，把慢的几次也画出来？","AI在本机接口连续测量两期各30轮。图4保留逐轮波动，表3另列P95，并写明未计入的页面与人工时间。"],
      ["11","旧标签本月没记录，新标签又只有一个月。能不能把这两个问题一起告诉我？","AI保留两个原标签。改名样例出现两项待核查，分别说明当月缺失和新标签历史不足。"],
      ["12","验证期144个产品月，保留期只有72个，时间怎么没减半？先检查两次到底各读了多少行，别猜原因。","AI核实两次请求都读取624行。表3按区间列出耗时，正文说明尚缺分段计时。"],
      ["13","从论文怎么找到每个数字的来源？把改名、缺月和纠正重复行的演示步骤也写清楚，我要能当场复现。","AI链接固定版本的代码与记录，在仓库中放入五份样例、启动配置、接口说明和演示步骤。"]
    ]
    t("表7　研究任务、提示词与验证结果（按实际工作整理）",["编号","我们给AI的提示词","AI给出的建议或采取的行动"],prompts,[35,218,224],3,12)
    h("8　结论与下一阶段")
    p("滚动MAD接入复核台后，原评分和名单得以复现。归组保留月度细节，历史缺口则会把一部分原入选项转入待查。下一阶段，孙永滔负责增加缺口影响提示，束琪遇负责准备盲测案例和复核表。待获得独立复核记录后，我们将固定输入和名额，交叉比较两版界面的漏查数量、正确定位率及完成时间，再判断提示是否值得保留。")

    a.new("参考文献与修订说明")
    h("参考文献")
    refs=(ROOT/"docs/phase3_report/报告3_可编辑稿.md").read_text(encoding="utf-8")
    for line in refs.splitlines():
        if re.match(r"^\[[123]\] ",line):
            n(re.sub(r"\[([^\]]+)\]\((https://[^)]+)\)",lambda m:link(m[1],m[2]),line))
    h("附录　累积修订与复现索引")
    p("阶段二批阅提出产品月的构建和图示问题。本文第2节保留按收件月与原标签汇总的步骤和946条例子。阶段三确定模型后，第3至5节把原先关于缺月、连续入选与名单导出的计划转化为可运行的界面和实测对照。首页将本阶段最终标签与实验版本分别列明。")
    h("A.1　从报告找到运行记录",True)
    for description, pairs in [
        ("数据与前期选择", [("产品月面板","evidence_phase2/panel.csv"),("阶段二名单","evidence_phase2/top20.csv"),("三方法汇总","evidence_phase3/summary.csv"),("选型决策","evidence_phase3/decision.json")]),
        ("原型实现", [("输入与评分","complaints_analyzer/phase4.py"),("本机接口","complaints_analyzer/phase4_server.py"),("界面逻辑","complaints_analyzer/phase4_web/app.js"),("模型配置","configs/phase4.json")]),
        ("图3、图6–7和表2", [("浏览器走查","evidence_phase4/browser.json"),("真实截图","evidence_phase4/workbench.png"),("逐项预期","evidence_phase4/tasks.csv"),("PyCharm日志","evidence_phase4/run_log.txt")]),
        ("表3、表4和图4", [("逐轮计时","evidence_phase4/latency.csv"),("性能汇总","evidence_phase4/metrics.json"),("名单对照","evidence_phase4/comparison.csv"),("连续段","evidence_phase4/groups.csv")]),
        ("图5与负面测试", [("缺月实验","scripts/phase4_gap_study.py"),("72轮明细","evidence_phase4/gaps.csv"),("评估自检","tests/test_phase4_eval.py")]),
    ]:
        n(description+"　　"+"　".join(source(name,path) for name,path in pairs))
    h("A.2　复现与现场演示",True)
    p("在项目根目录使用Python 3.10及以上版本。应用、测试和接口评估只依赖标准库。以下第一条命令启动本机服务并打开浏览器。停止服务后可执行第二条命令，完成测试、接口评估和缺月实验。PyCharm对应的运行配置为“阶段四：启动投诉复核台”和“阶段四：系统测试与评估”。")
    n("python -m complaints_analyzer.phase4_server<br/>python scripts/run_phase4.py")
    p("现场可先载入验证期并切换归组，导出后检查行数。接着选择“历史零波动”，保持起止月均为2024年1月、名额1，导入自改末月计数的文件。最后切换到重复键样例，纠正后重试。"+source("接口文档与浏览器走查说明","docs/phase4_protocol.md")+"列有字段约束、启动参数和独立复核方法。")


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
