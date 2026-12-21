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
CODE = "d42378a90fbe05fc92203049ba1a2143ce8e0e5b"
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
        ("本机浏览器", "CSV、起止月与名额", "变更参数即清空结果"),
        ("请求校验", "字段、计数、重复键", "格式不合格返回400"),
        ("内存中的月历", "向前取12个完整月", "缺月转待核查"),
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
            c.setFont("Mono",9.2)
            assert pdfmetrics.stringWidth(line,"Mono",9.2)<WIDTH-34, line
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
    assert round(float(scale[4]["p95_ms"]),2)==299.48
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
    assert hashlib.sha256((ROOT/"evidence_phase2/panel.csv").read_bytes()).hexdigest()==m["panel_sha256"]
    assert "PYCHARM_HOSTED=1" in log and "Ran 75 tests" in log and "PHASE 4 COMPLETE" in log
    assert len(tasks)==18 and all(r["passed"]=="True" for r in tasks)
    assert len(groups)==16 and len(browser["cases"])==12 and not browser["faults"]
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
      +"　　提交标签　"+link("phase-4-submission-v2",REPO+"/tree/phase-4-submission-v2")
      +"<br/>系统与运行记录　"+link(CODE[:7],REPO+"/tree/"+CODE)
      +"　　阶段三方法与选型依据　"+link("phase-3-submission",REPO+"/tree/phase-3-submission"))
    p("<b>摘　要　</b>月度投诉排名用于分配复核名额。若历史记录缺失，名单不变能否说明计算可靠？我们将六类产品的624个产品月接入本地复核系统，独立复算两期216项评分与名次，均与系统一致。验证期20项归为10组，逐月导出仍有20行。在72轮历史缺月实验中，误填零后有53轮入选成员不变，其中40轮仍累计改变150项次得分。我们据此将依赖缺口的月份转入待核查表，并验证补正后可恢复原名单。系统对人工漏查率和工时的影响仍待交叉盲测。",10.5,14,False,before=3)
    p("<b>关键词　</b>金融投诉　产品月　滚动中位数绝对偏差　缺失数据　系统评估",10.3,14,False)
    h("1　引言")
    p("两份复核名单各有20行，复核人员能否据此确认所有产品都接受了同样的筛查？在我们构造的一个缺月案例中，原来排第4和第11的两个月份失去了评分依据，另外两项递补。若只把名单交给下一位复核人员，他很难知道还有哪些记录需要补查。")
    p("我们沿用阶段三选出的12个月滚动MAD，考察三个问题。模型接入浏览器后，能否逐项复现原评分和名次？相邻月份归组后，复核人员还能否追溯每条记录？历史数据有缺口时，如何识别名单背后发生的变化，并把未完成的任务交给下一位复核人员？")
    h("2　从原始投诉到可复核的产品月")
    p("教师提供的美国消费者金融保护局（CFPB）投诉快照共8,925,381,287字节，含16个字段、16,545,376条投诉。程序逐条读取，以收件日期的UTC年月和产品原标签为键计数。有无公开叙述均计入。每个产品在一个自然月的记录数形成一个产品月。图1以车辆贷款或租赁为例，2024年6月的946条记录汇为一行。")
    fig(1,"产品月的构建与相邻月份计数（单位为条）",grouping_figure(WIDTH,panel))
    h("2.1　产品分类变动与样本范围",True)
    p("2023年8月，月表同时记录了77,311条旧征信标签投诉和20,736条新标签投诉。若直接首尾拼接，就要解释该月如何处理，以及两类的覆盖范围是否等价。我们保留原标签分别计数，按完整月份筛选样本。新标签进入应用时也独立积累历史，避免把一次更名解释成当月突然增长。")
    p("2017年5月至2025年12月，六个原标签连续覆盖104个月，共1,698,605条投诉。验证期六类产品的452,936条仅占同期全库的11.25%。投诉库反映主动提交并进入记录的投诉[1–2]，排名用于安排核查顺序，结论适用于这里观察到的产品和时段。")

    a.new("选型依据与端到端架构")
    h("2.2　沿用阶段三的选型依据",True)
    p("前12个月用于积累历史，开发期截至2022年12月。表1沿用阶段三同位置、同复核比例的单点注入实验。每种方法在每期评估200次25%增长。验证期只保留与最高检出率相差不超过3个百分点的方法。仅滚动MAD入围，随后才评估2025年保留期。")
    prior = records(ROOT/"evidence_phase3/summary.csv")
    counts = {(r["split"],r["model"]):int(r["hits"]) for r in prior if float(r["fraction"])==.25}
    methods = [("mad","滚动MAD","核对当月计数与历史波动，逐项复算得分。"),
               ("seasonal","上年同月","依赖一年前的单点，需查参照月是否异常。"),
               ("iforest","孤立森林[3]","需要回查开发期拟合过程和输入特征。")]
    t("表1　25%模拟增长的检出次数及复核要求",["方法","验证期","保留期","复核时需要查看什么"],
      [[name,f"{counts['validation',key]}/200",f"{counts['test',key]}/200",why] for key,name,why in methods],
      [83,60,60,274],3)
    p("保留期滚动MAD与同比法只差3次命中，但有56次仅前者命中、53次仅后者命中。系统因此需要给出每条线索的参照月份和分值。6个月窗口在验证期曾命中117次，属于敏感性分析。本次集成沿用原选择，便于把系统差错和模型差异分开。")
    h("3　系统需求与架构")
    p("分析人员在月结后导入已汇总的月表，指定区间和名额，查看入选原因与历史缺口，再下载清单。验证期为2023至2024年，共20个名额。2025年保留期共10个名额。每月评分只参考过去，区间排名须等该期结束后才能确定，不能用作月中的实时预警。")
    fig(2,"从浏览器到本机服务的处理流程与三种输出",architecture())
    p("图2的三个接口共用同一份CSV及起止月、名额三个参数。表2列出正常响应。非法输入返回HTTP 400及原因。参数变更会清空旧结果并停用下载，导出时服务按同一输入重新计算。")
    t("表2　本机服务接口及接收方的核对依据",["POST路径","响应","接收方核对内容"],[
       ["/api/analyze","JSON","已评分数、入选数、待查数、历史值及原因。"],
       ["/api/export","主名单CSV","名次、分数、历史区间、组号及同批待查数。"],
       ["/api/pending","待核查CSV","原标签、目标月、阻塞原因及同批入选数。"]],[110,90,277],2.6)
    h("3.1　输入约束与验收条件",True)
    p("UTF-8月表须有month、product和count，可带split与完整性标记complete。上限为2 MiB、5万行、100类产品、36个复核月，名额1至100。冻结面板按文件指纹校验，新表另查字段与取值。")
    p("验收要求主名单与待查表互斥，各自行数与页面相符，纠正后可复算。考虑到分析人员会反复调整筛选条件，我们在新增规模实验前将分析加主名单导出的本机P95目标暂定为1秒。这是工程目标，尚未经过用户调研。")

    a.new("评分实现与独立复算")
    h("3.2　评分与逐月追溯",True)
    p("服务启动时读取版本化配置，按原标签建立月历。代码1检查当月和前12个月。缺失或未完结时只暂缓受影响的产品月。若同一产品月重复出现，整表退回并提示行号。")
    a.code("代码1　历史切片与暂缓分支","complaints_analyzer/phase4.py",140,146)
    p("历史中位数记为m，MAD为各月计数与m之差的绝对值的中位数。代码2取尺度max(1, 1.4826×MAD)。当月计数超出m的部分除以尺度即为得分，下降或持平记零。仅正分可入选，同分按月份、原标签升序排列。页面显示两位小数，排序用原精度。")
    a.code("代码2　复用阶段二的中位数与尺度下限","complaints_analyzer/phase2.py",83,85)
    fig(3,"验证期复核界面。按月查看入选项，右侧展示历史参照与同组月份","workbench.png",width=395)
    p("图3中，2024年4月债务催收12,912条，中位数5,721.5条，MAD为289.5条。7,190.5除以429.2127得16.75分，排名第一。切到2月，可查8,772条及对应的历史窗口。")
    h("3.3　评分与测试同时出错怎么办",True)
    p("我们独立编写月历、评分与分组逻辑，采用有理数复算，经过HTTP接口读取原系统结果。代码4给出关键步骤。评分的相对和绝对容差均为10的负12次方，名次与组号须相同。")
    p("我们把尺度下限临时改为2。历史12个月均为10、当月为40的样例仍排第一，得分从30降至15。参考程序检出了错误。仅核对首名会漏掉这一错误。")

    a.new("集成验证与规模实验")
    h("4　系统级评估")
    h("4.1　一次复核任务何时算成功",True)
    p("在Windows 11、Python 3.14.5下，我们通过PyCharm运行全项目75项回归测试，其中31项针对阶段四。另按表3完成18个HTTP场景，并在浏览器中走查12个场景。三组检查有重叠，分别报告。漏写末行、跨月误并和混用不同名额的待查表均能触发核对失败。")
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
    n("各期测30轮。P50与P95（毫秒）为验证期7.04、36.88，保留期15.69、31.86。")
    h("4.2　增加输入行数会怎样影响等待时间",True)
    p("我们另设规模实验。真实表有624行和6个标签。合成表固定100个标签、24个目标月和20个名额，逐档增加更早的完整历史，保持2,400项评分不变。每档预热一次，轮换顺序串行测30轮，取升序第15、29个值为P50、P95。图4的粗线至P50，圆点表示P95。")
    fig(4,"四档合成输入的延迟与Python分配峰值。各档评分窗口相同",scale_plot(scale))
    p("合成表由5千行增至5万行，P95由94.79增至299.48毫秒。真实表在同批轮测中的P95为33.44毫秒，因产品数和评分数不同，单列为参照。五档均达到暂定目标。50,001行仅900,038字节，三接口均因超出行数上限拒绝，随后重试真实表成功。")
    p("计时从发送分析请求到取得并解析主名单结束。峰值由tracemalloc另测一次，限于同进程客户端和服务端的Python分配。冷启动、页面绘制、待查下载与人工核对均未计入。30轮难以刻画极端延迟，本次结果也不支持多人并发或接近2 MiB时的性能承诺。")

    a.new("历史缺口与名单稳定性")
    h("5　缺失数据如何改变复核决定")
    h("5.1　同一处缺口，两种处置策略",True)
    p("暂缓评分会增加多少补查任务？我们逐一移除2022年六类产品的12个月记录，每轮从完整表重新开始。代码3在同一位置分别留空和填零。固定验证期、20个名额和排序规则。与原名单相比，只要一项退出就记作名单变化，成员相同但名次互换不计。")
    a.code("代码3　同一产品月的配对扰动","scripts/phase4_gap_study.py",33,37)
    p("删去1月影响2023年首月，删去12月影响全年，合计6×（1＋…＋12）＝468个窗口次。两种策略的144份排名均经独立复算。图5列出各产品缺月引起名单变化的轮数。")
    fig(5,"每类产品12轮对照中，验证期前20名成员改变的轮数",omission_plot(gaps))
    h("5.2　名单不变能否排除计算偏差",True)
    p("暂缓使50轮名单改变，共67个原入选项次转入待查。补零只改变19轮名单，却改变了253项次得分。图6分别统计每轮分数与入选成员的变化。只要有一项得分改变，该轮就计入改分轮次。")
    fig(6,"误填零的72轮结果。轮数按实验计，改动项次按得分变化的产品月计",cross_plot(cross))
    p("在成员不变的53轮中，有40轮得分发生变化，占全部72轮的55.56%，合计150项次。以支票或储蓄账户为例，12轮补零均保留原名单，分数却累计改变53次。补零把未知计数当作已知事实，连参照值也可能被改写。因此我们保留缺口，并要求复核时同时看到当前名单和暂缓原因。")
    p("补查的代价也要说明。实际使用时无法预知哪些暂缓项原本会入选，工作人员要检查全部待查项。67项次只能由完整表事后确定。72轮覆盖指定历史区间，同一产品月会重复出现，结果不能解释为真实误报率或独立事件发生概率。")

    a.new("交接实验与人工监督")
    h("6　从系统输出到人工复核")
    h("6.1　只收到一张名单，能核对哪些信息",True)
    p("我们按产品和月份配对两阶段验证期的20条记录。接手者只能读主表，直接可查且与独立依据相符才计入。表5前三项检验原有信息，后三项检验归组、补查和来源能否随表传递。")
    t("表5　对相同20条记录逐行核对，单元格为直接可查且与参考值一致的行数",["交付物","当月计数","得分","历史起止","连续组号","待查总数","输入指纹"],[
      ["阶段二","20","20","20","0","0","0"],["阶段四","20","20","20","20","20","20"]],[74,72,54,72,68,68,69],2.5)
    p("旧表也能通过重新排序找出连续月份。新表把组号直接交给接手者，待查总数和输入指纹随每行重复。这里测的是信息能否直接查到，无法据此推算人工正确率或节省的工时。")
    h("6.2　名额排满后，谁还在等复核",True)
    p("浏览器实测中，12个月均100条时，末月130条得30分，另传137条得37分。若重复提交末行，两项下载均停用。删掉重复行后以同名文件上传，下载恢复为30分。")
    p("删去车辆贷款或租赁2022年2月的741条计数后，144项中只剩142项可评分。2023年1月与2月原排第4和第11，均转为待查。汇款与货币服务2024年10月由第21升至第19，支票或储蓄账户2023年3月由第22升至第20。图7中主名单仍有20行，另有两项需要交接。")
    fig(7,"混合输入的实机界面。主名单与待核查表分别下载，右侧指出缺失的历史月","mixed.png")
    p("填零使车辆贷款2023年2月从5.6075降至2.7269分，排名由11退至25。交接须核对两表指纹、区间、名额、版本和行数。用完整面板模拟补正，同名重传后待查归零，原20行全部恢复。")
    h("6.3　故障模式与使用边界",True)
    p("表6按工作流程定性判断可能性与后果。系统仅供单机回顾筛查，缺少客户总数及真实事件标签，不能据此认定企业责任或消费者风险。",after=2)
    t("表6　故障、发现方法及处置",["故障或误用","可能性 / 后果","如何发现","系统与人工处置"],[
       ["缺月已补零","中 / 高","回查源表","已填零无法自动识别，核实后重新导入。"],
       ["重复或改名","中 / 高","行号、历史不足","重复键拒绝整表，更名分别积累历史。"],
       ["月份未完结","中 / 高","截数日、完整标记","标0暂缓。省略标记时由提供者确认。"],
       ["漏交待查表","中 / 高","核对待查数与指纹","接手者索取同批清单，补正后逐月核销。"],
       ["误并或判责","中 / 高","展开逐月轨迹","人工区分事件，结合渠道与业务变化复核。"],
       ["夹带个人信息","低 / 高","核对列名及产品名","拒绝多余列，导入前人工检查自由文本。"]
    ],[84,82,101,210],2.1,12.3)

    a.new("个人贡献与大模型协作")
    h("7　成员分工与大模型协作")
    p("我们把同一份复核任务拆为两个环节。第一步判断得分是否可信，第二步判断接手者能否发现仍需补查的记录。表7按成员列出负责的问题与可核对的项目成果。")
    t("表7　成员分工与交叉核对内容",["成员","负责的问题","对应工作与核对依据"],[
       ["孙永滔","原方法接入系统后会不会算错？","确定原窗口、预算与排序约束。用表4和独立复算明细核对216项结果，追查排名不变但分数错误的反例。"],
       ["孙永滔","输入放大后，响应能否满足要求？","区分行数与评分量，按图4复核轮换计时、分配峰值和超限恢复。区分接口速度与人工耗时。"],
       ["孙永滔","暂缓评分是否值得？","结合图5、图6比较两种处置方式，分开解释40轮隐性偏差、150项次改分与67项次转入待查。"],
       ["束琪遇","怎样区分要补查和要退回的输入？","按表3核对缺月、未完结、产品改名和重复键样例。核对错误行，检查同名重传后的恢复结果。"],
       ["束琪遇","归组会不会漏掉某个月？","按原标签复核债务催收连续6个月、学生贷款跨年5个月以及断月样例，对照组数和导出行数。"],
       ["束琪遇","怎样确认交接的是同一批数据？","按图7核对主名单与待查表的字段、指纹及两项递补，检查补数后原名次和待查状态。"]
    ],[57,132,288],3.0,12.5)
    h("7.1　从提问到可检查的结果",True)
    p("我们使用生成式AI辅助编写程序和页面、设计样例、操作开发环境、执行实验、整理图文及校对。图3与图7取自实际运行界面。表8用第一人称归纳任务与追问，包含事后整理的表述。第三列列出AI采取的行动或提出的建议，独立复算指采用不同实现，仍须由我们判断规则是否合理。")
    prompts = [
      ["1","老师换一份CSV，怎么证明程序确实重算了？保留原表的校验，也让我能传自己的表。","保留固定面板校验，为新表单独检查格式。上传末月137条的新表，页面得分变为37。"],
      ["2","我的20个名额是两年合计。能把产品、月份和名次逐行对上吗？只数行数我不放心。","对照阶段二的20条原名单和阶段三两期216个评分与排名，表4列出逐项核对结果。"],
      ["3","前12个月都是100，现在变成130，分母为零怎么办？把怎么算的也显示出来。","保留尺度下限1，提示零波动。130条得30分。改回100条后得零分，不占名额。"],
      ["4","少了一个月和这个月真是零，页面能区分吗？误填零会让谁掉出前20名？","用同一历史月分别删行和填零。车辆贷款2023年2月在误填后从第11降至第25。"],
      ["5","暂缓反而让名单变得更多，还能说它更好吗？帮我算算原本入选的有多少要补查。","与完整表配对后发现67个原入选项次转待查。实际补查范围还包括原来未入选的月份。"],
      ["6","1月和3月入选，2月没进。程序会合并吗？故意合错一次，看检查能不能发现。","模拟跨过2月的错误归组。按相邻自然月重建连续段，验证程序检出了错误。"],
      ["7","20条变10组，会不会以为少了10条？在归组视图实际点一次下载。","切换到同组2月，核对8,772条后导出。下载文件仍有20条月度记录。"],
      ["8","故意让导出少写一行，测试还能全过吗？它到底核对哪些字段？","删掉末行，评估中止。正常流程核对原标签、月份、名次、计数、分数、组号和批次。"],
      ["9","名额从20改成5，没重算还能下载吗？请在页面上试一次。","改名额后清空旧结果并停用导出。重算得到5条。混合案例还检查了待查表按钮。"],
      ["10","别只挑最快一次。能从点击分析到拿到文件都计时吗？慢的几次也要保留。","逐轮记录接口耗时，报告P95。未计页面绘制、启动和人工操作，不能代替全程耗时。"],
      ["11","旧标签本月没记录，新标签又只有一个月，这两件事能一起提示吗？","保留两个标签，分别提示当月记录缺失和历史不足，避免把两个序列直接拼接。"],
      ["12","144项变成72项，耗时怎么没减半？先查实际读了多少行，别猜原因。","两期均解析624行。另用合成表固定评分量、改变总行数，单独观察输入规模的影响。"],
      ["13","老师从哪找到每个数字的来源？把改名、缺月和重复行纠错的演示也写清楚。","将原表、程序与记录链接到固定版本，补充六份情境样例和附录A的演示步骤。"],
      ["14","你说能处理5万行，我们只测了624行，这个结论是不是太早了？分几个规模测时间和内存。","加入四档合成输入和一档超限输入。5万行P95为299.48毫秒，50,001行由三接口拒绝。"],
      ["15","有20条入选，另有2条不能评分。我把文件交给别人，他怎么知道还有2条没处理？","主表增加待查数，另可下载待查明细。浏览器逐项核对两表批次，补回源月再检查原名单。"],
      ["16","从20条变成10组就能证明效率提高吗？要怎样设计实验才有说服力？","按表5比较同一批记录的六项查阅任务。建议下一步交叉盲测漏查和用时，暂不推算工时。"],
      ["17","算错了但前20名刚好没变，原来的验收是不是发现不了？帮我查72轮里有多少次。","把得分变化与名单变化交叉统计，发现40轮成员不变却有150项次改分，见图6。"],
      ["18","请先别接受我的方案。假如你反对暂缓评分，能否从覆盖率和人工复核成本两方面质疑它？哪些质疑有实验依据？","反对意见有依据。暂缓改变50轮名单，补零为19轮。暂缓使468个窗口次需要补查，也保留了缺失原因。增加的工时仍需实测。"],
      ["19","如果老师现场拿来一份没见过的表，哪里最容易出问题？按风险给我设计几个能当场验证的测试。","先查缺月与改名会否改变参照，再测重复键。用137条的新样例验证重算。"],
      ["20","程序和测试都由你写，假如你对需求理解错了，会不会两边一起错？我们怎样设计一套不依赖原评分代码的检查？","另用有理数复算，并把原程序尺度下限故意改为2。首名没变，仍检出30变15的错误。共同的规则误读还需要人工检查。"],
    ]
    head = ["编号","我们给AI的提示词","AI给出的建议或采取的行动"]
    t("表8　研究中的提问与核验（按任务归纳）",head,prompts[:9],[35,221,221],2.6,12.3)

    a.new("反例、协作记录与结论")
    t("续表8　从界面检查到对处置策略和验证方法的质疑",head,prompts[9:],[35,221,221],2.2,12.1)
    h("7.2　哪两次追问改变了验收方法",True)
    p("第18问促使我们比较名单稳定性和补查代价。第20问引出了另一种复算方法。代码4取历史排序中间两项之和，得到两倍中位数。再将两倍绝对偏差排序，取中间两项之和得到四倍MAD。")
    a.code("代码4　独立参考中的整数与有理数计算","scripts/phase4_independent.py",69,75)
    h("8　结论与下一阶段")
    p("两期216个产品月的评分与名次均可复现。验证期20条线索可归为10组，逐月导出仍有20行。历史缺口对名单的影响容易被低估，72轮补零中有40轮改变得分却未更换入选成员。因此，系统同时保留逐月依据和待查清单。补正实验表明可以恢复原始结果，实际交接仍需要接手人核对两表。")
    p("下一阶段，孙永滔负责实现缺口影响提示与计时记录，束琪遇负责准备未见案例、核对答案并安排交叉走查。待两版界面与独立答案固定后，交替分配同难度任务，以漏查数为主要指标，并比较定位正确率和完成时间。若漏查未减少或定位错误增加，将保留现有版本并分析失败案例。")

    a.new("参考文献、修订与复现")
    h("参考文献")
    refs=(ROOT/"docs/phase3_report/报告3_可编辑稿.md").read_text(encoding="utf-8")
    for line in refs.splitlines():
        if re.match(r"^\[[123]\] ",line):
            n(re.sub(r"\[([^\]]+)\]\((https://[^)]+)\)",lambda m:link(m[1],m[2]),line))
    h("附录A　修订说明与复现路径")
    t("表A1　前期反馈与本次修订",["反馈来源与问题","采取的行动","证据位置","仍需验证"],[
      ["阶段一批阅 · 研究题目、代码和AI提问","沿用同一题目，正文给出评分、复算和扰动代码，按研究任务整理提问。","第1、3、5、7、8页","规则理解须复核。"],
      ["阶段二批阅 · 产品月构建与图示","从原始投诉逐条计数，用946条例子说明。区分原标签与改名后的新标签。","图1、第2.1节","新旧口径能否合并。"],
      ["本阶段自查 · 待查交接与容量界限","核对两表交接与补正，实测容量。另用有理数独立复算。","图4、图7及代码4","真人复核时间与漏查率。"]
    ],[106,171,103,97],3,12.5)
    h("A.1　按正文位置核对记录",True)
    for description,pairs in [
        ("图1与表1", [("产品月面板","evidence_phase2/panel.csv"),("原前20名","evidence_phase2/top20.csv"),("三方法汇总","evidence_phase3/summary.csv"),("选型决策","evidence_phase3/decision.json")]),
        ("图2、图3与表2", [("接口说明","docs/phase4_protocol.md"),("输入与评分","complaints_analyzer/phase4.py"),("服务端","complaints_analyzer/phase4_server.py"),("模型配置","configs/phase4.json")]),
        ("表3与表4", [("运行日志","evidence_phase4/run_log.txt"),("场景明细","evidence_phase4/tasks.csv"),("两期核对","evidence_phase4/comparison.csv"),("独立复算216项","evidence_phase4/independent_scores.csv")]),
        ("图4与原始计时", [("规模方案","configs/phase4_scale.json"),("分档统计","evidence_phase4/scale.csv"),("150轮计时","evidence_phase4/scale_latency.csv"),("两期计时","evidence_phase4/latency.csv")]),
        ("图5、图6与表5", [("缺月明细","evidence_phase4/gaps.csv"),("交叉统计","evidence_phase4/gap_cross.csv"),("同任务核对","evidence_phase4/artifact_tasks.csv"),("独立方法","docs/phase4_independent.md")]),
        ("图7与现场走查", [("名次变动","evidence_phase4/mixed_case.csv"),("主名单","evidence_phase4/mixed_selected.csv"),("待查表","evidence_phase4/mixed_pending.csv"),("补正结果","evidence_phase4/corrected_selected.csv"),("浏览器记录","evidence_phase4/browser.json")]),
    ]:
        n(description+"　　"+"　".join(source(label,path) for label,path in pairs))
    h("A.2　启动、测试与现场演示",True)
    p("在项目根目录使用Python 3.10或以上版本。以下三条命令依次用于启动本地服务、重新实验和核对已提交的结果。停止服务后再执行第二条。在PyCharm中可分别选择“阶段四：启动投诉复核台”和“阶段四：系统测试与评估”。核心程序与接口实验仅需标准库。")
    n("python -m complaints_analyzer.phase4_server<br/>python scripts/run_phase4.py<br/>python scripts/verify_phase4.py")
    p("先在验证期切换到连续归组并下载，核对20行。再选历史零波动，保持2024年1月和1个名额，把130改成137重传。最后选入选与待查并存，核对两表后上传完整面板。重复键样例如图A1，去掉末行后同名重传。独立浏览器脚本需Node.js、Playwright与Edge，操作见"+source("项目说明","README.md")+"。")
    fig("A1","重复键的退回提示（局部）。更正后以同名文件重传，重新下载得到30分","duplicate.png",width=320)
    n("规模实验方案提交于"+link("cd00adc",REPO+"/tree/cd00adca695827ed310800b7bbefdbccbb1d09c5")+"。首页系统版本含实测记录，修订标签另含论文和配图。")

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
