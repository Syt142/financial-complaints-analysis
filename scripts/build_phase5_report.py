"""A4 individual report. Rebuild from Git-tracked aggregates, audit and live UI records."""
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

ROOT=Path(__file__).resolve().parents[1]
E=ROOT/"evidence_phase5"
REPO="https://github.com/Syt142/financial-complaints-analysis"
CODE="8eb61774a56b16ccfdf7a812a531db7dc6064ecb"
PLAN="7f72ff89a05a38d25d32e4307c5680a2884d1f9f"
TAG="phase-5-submission"
NAME="85263225孙永滔_phase5_report.pdf"
TITLE="金融产品月度投诉量的异常增长识别研究"
SUB="多月缺失时，复核提示能否一次列全待补月份？"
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
        self.doc.setSubject("阶段五　创新、部署与最终综合")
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

    def p(self,s,size=S,lead=LINE,indent=True,before=0,after=6,bold=False,color=INK,center=False,prefix=""):
        style=ParagraphStyle("text",fontName="Hei" if bold else "Song",fontSize=size,leading=lead,
                             wordWrap="CJK",firstLineIndent=(size*2 if indent else 0),rightIndent=0 if center else 8,
                             alignment=1 if center else 0,textColor=color)
        item=Paragraph(s,style)
        self.y-=item.wrap(B,1000)[1]+before
        item.drawOn(self.doc,L,self.y)
        self.y-=after
        self.md.append(prefix+md(s))

    def h(self,s,sub=False):
        self.p(s,12 if sub else 14.3,15 if sub else 18,False,before=6 if self.y<H-65 else 0,
               after=6,bold=True,color=T if sub else INK,prefix="### " if sub else "## ")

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
        self.y-=7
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
        ("分开交接","可评项按分数排序","待查项追溯源月")]):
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


def triangle(cases):
    d=Drawing(B,183)
    cells={}
    for r in cases:
        if r["horizon"]=="3" and r["gaps"]=="2":
            a,b=(int(m[-2:]) for m in r["deleted"].split("|"))
            cells.setdefault((a,b),[]).append(int(r["first_exact"]))
    assert len(cells)==66 and all(len(v)==12 and len(set(v))==1 for v in cells.values())
    txt(d,0,170,"较早缺月",S,GRAY)
    txt(d,132,170,"较晚缺月（上年月份）",S,GRAY,"middle")
    for j in range(2,13):
        txt(d,55+(j-2)*17,153,j,S,INK,"middle")
    for i in range(1,12):
        y=140-(i-1)*13.1
        txt(d,33,y-4,i,S,INK,"end")
        for j in range(i+1,13):
            x=55+(j-2)*17
            ok=cells[i,j][0]
            box(d,x-7.5,y-5.7,15,11.4,T if ok else HexColor("#F4DED0"))
            if not ok:
                line(d,x-3,y,x+3,y,RED,1)
    line(d,254,4,254,178)
    txt(d,270,159,"每个产品、每个年份各有66种组合",S,INK,"start",True)
    for i,(title,sub,c) in enumerate([
        ("21种　原提示就能列全","1月有11种后续搭配，2月有10种。",T),
        ("45种　原提示漏掉较晚月","较早月份在3月或之后，两个缺口","")]):
        y=131-i*52
        box(d,270,y-2,11,10,c or HexColor("#F4DED0"))
        if not c:
            line(d,272,y+3,279,y+3,RED,1)
        txt(d,288,y,title,S,c or RED,"start",True)
        txt(d,270,y-17,sub)
    txt(d,270,47,"在第一季度始终同时进入历史窗口。")
    txt(d,270,17,"新解释与月历差集均找全66种。",S,T,"start",True)
    return d


def mixed():
    d=Drawing(B,100)
    centers=(245,335,425)
    txt(d,2,86,"待补数据与单项补正效果",S,GRAY)
    for x,m in zip(centers,("2023年1月","2月","3月")):
        txt(d,x,86,m,S,GRAY,"middle")
    for i,(title,vals) in enumerate([("上年2月缺行",("阻塞","阻塞","已移出窗口")),
             ("当年1月尚未完结",("阻塞","阻塞","阻塞")),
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
    a.start("研究问题与个人贡献")
    p(TITLE,19.4,25,False,after=4,bold=True,center=True,prefix="# ")
    p("——"+SUB,13,17,False,after=7,center=True)
    p("孙永滔　　85263225　　2026年12月28日",11.4,15,False,bold=True,after=8,center=True)
    n("项目仓库　"+link("github.com/Syt142/financial-complaints-analysis",REPO)
      +"　　提交标签　"+link(TAG,REPO+"/tree/"+TAG)
      +"<br/>阶段五　创新、部署与最终综合　　 实验方案　"+link(PLAN[:7],REPO+"/tree/"+PLAN)
      +"　　 程序与实测记录　"+link(CODE[:7],REPO+"/tree/"+CODE))
    p("<b>摘　要　</b>金融投诉月表缺行时，复核系统可以暂停评分，却未必告诉接手者要补齐哪些行。我在原有滚动MAD系统上研究源月与复核月的对应关系，比较首次提示能否列全缺口。在六类产品、两个年份的792个双缺月季度案例中，原提示列全252例，扩展和直接核对月历均列全792例。按提示补回原行后，扩展组不再有待查项。新功能还指出单独补回某月可恢复哪些评分。全年复核时三种方法持平。实验衡量程序披露的信息，真人漏查与用时仍须交叉试做。",indent=False,before=4,after=7)
    p("<b>关键词　</b>金融投诉　滚动中位数绝对偏差　缺失数据　可解释性　人工复核",indent=False)
    h("1　从一份补数请求说起")
    p("车辆贷款或租赁在2022年5月和9月分别有593条、740条投诉。若这两行都没有随表送达，原系统会暂停次年第一季度的三次评分。复核人员打开三个待查月份，看到的却都是“历史缺少2022-05”。即使把593条原数补对，三个月仍然无法评分。")
    p("我把交接是否成功具体化为一个问题。接手者拿到第一次分析结果后，能否一次说清需要补哪几行？我的主张是，当同一产品上年漏传两个月、次年只复核第一季度时，汇总全部缺口能提高首次列全率，同时保持原评分、名次和入选状态不变。")
    h("1.1　数据如何成为可复核的产品月",True)
    p("我沿用前四阶段共同项目的数据，取自教师提供的美国消费者金融保护局（CFPB）投诉快照[1]。程序流式读取16个字段，按收件日期的UTC年月和产品原名计数。有无公开叙述均计入，同月同产品的不同公司记录合并。图1给出从原始记录到两类输出的过程。")
    f(1,"产品月的构建与分流。评分名单和待查记录分别交接",flow())
    p("2023年8月新旧征信标签同时出现，分别有20,736和77,311条。直接拼接会掩盖分类变化。我保留连续覆盖2017年5月至2025年12月的六类产品，涉及房贷、助学贷款、债务催收、支票或储蓄账户、车辆贷款或租赁，以及汇款、虚拟货币或货币服务，共1,698,605条投诉。六类只占2023至2024年同期投诉的11.25%，结果不能外推到全部金融产品。")
    h("1.2　我的工作及其边界",True)
    p("我负责界定问题与提出验收要求。前期我在PyCharm运行20项测试后，追问通过这些测试能否证明程序确实读了近9 GB原表。测试用的是构造样例，数据规模必须另查全量运行日志。这使我在后续报告中把“程序按预期工作”和“本次用了哪些数据”分开核对。")
    p("在报告迭代中，我要求用图说明产品月的构建，核对每张图的计数。阶段三我又要求核对提交号与仓库标签，区分冻结方法的代码和后来加入结果的提交。现在我保留实验方案、实测记录和完整报告三个入口，读者可以从表格追到逐案数据。")
    p("本阶段，我以待补月份的集合来验收一次交接。开头的例子有两个月要补、三个目标月待查，二者构成六条关联。如果仅用待查行数衡量工作量，就会把两次补数误计为三次。我还把直接核对月历列为对照，用它判断哪些事无需新功能也能做到。")
    n("原始统计见 "+src("full_run.json","evidence/full_run.json")+"、"+src("cross_tables.csv","evidence/cross_tables.csv")
      +"。面板与覆盖率见 "+src("panel.csv","evidence_phase2/panel.csv")+"、"+src("metrics.json","evidence_phase2/metrics.json")+"。")

    a.start("滚动评分与缺口解释")
    h("2　怎样把待查月份追溯到缺失源月")
    h("2.1　保留原评分，改变交接信息",True)
    p("对每个产品，取目标月之前12个月的计数中位数m，再取各计数与m之差的绝对值的中位数MAD。将当月计数超过m的部分除以max(1, 1.4826×MAD)得到增长分。未增长记零，尺度下限避免历史完全相同时除零。仅正分入选，同分按月份和原标签升序排列。区间排名须到期末才能确定。")
    prior=rows(ROOT/"evidence_phase3/summary.csv")
    hits={(r["split"],r["model"]):int(r["hits"]) for r in prior if float(r["fraction"])==.25}
    t("表1　沿用阶段三的选型依据。各期同位置注入25%增长200次",
      ["比较方法","验证期命中","保留期命中","接手者需要核对的依据"],
      [[name,str(hits["validation",k])+"/200",str(hits["test",k])+"/200",reason] for k,name,reason in [
          ("mad","滚动MAD","近12个月计数及波动尺度"),
          ("seasonal","上年同月","一年前同月的单点计数"),
          ("iforest","孤立森林[2]","开发期拟合过程及特征")]],
      [95,83,83,216],centers=(1,2))
    p("表1将注入增长的产品月进入复核名单记为命中。2023至2024年验证期共20个名额，2025年保留期10个。按预设规则，仅保留验证期检出率距最高值不超过3个百分点的方法。滚动MAD以47%单独入围，随后才核对保留期。6个月窗口仅供验证期敏感性分析，虽命中117次，未参与选型。模拟命中率无法衡量真实风险识别准确率。")
    p("阶段四的72轮单月实验中，填零有40轮未改变入选成员，却改变了150项次得分。缺失值的解释取决于假设[3]。因此，扩展保留缺口，只解释原有待查项，不替缺失行补数。")
    h("2.2　从第一个原因到全部依赖",True)
    p("我把需要补录的月份称为源月，把正在判断能否评分的月份称为目标月。每个目标月都需要当月与前12个月。对历史起点明确的标签，程序先找出窗口内所有缺行和未完结月份，再按代码1逐一记录关联。合法计数0不计入缺口。")
    a.code(1,"按源月汇总受阻目标，并标出唯一阻塞项","complaints_analyzer/phase5.py",32,38)
    p("当窗口只有一处缺口，单独补齐这行便能恢复该目标月的评分。两个源月同时阻塞时，补任意一个仍不够。图2中的两处缺口各关联3个月，去重后仍是3个目标月。最右栏均为“无”，表明单补一行还不能恢复评分。")
    f(2,"同一产品双缺月的实际界面。补齐后可以评分，是否入选仍由分数决定","impact.png")
    p("界面开启“缺口分析”时，分析请求增加explain=1。服务复用原响应，仅在出现待查项时再解析输入。关联表按产品、源月、目标月导出，附原输入与范围指纹。整类未传或窗口早于首条观测时，先请提供者确认产品范围和历史起点，不推断未知月份。")
    p("月结字段complete为0表示未完结，有列却留空须按行号退回。整列缺少时可复现旧表。页面及主名单、待查表的非空行注明“完整性未声明”。关联表不含月结声明，须与同批待查表合读。")
    n("选型见 "+src("summary.csv","evidence_phase3/summary.csv")+"、"+src("decision.json","evidence_phase3/decision.json")
      +"。填零对照见 "+src("gap_cross.csv","evidence_phase4/gap_cross.csv")+"。示例输入见 "+src("double.csv","data/phase5/double.csv")+"。")


    a.start("配对实验与日历推导")
    h("3　同一份残表，三种方法各能看见什么")
    h("3.1　固定删除位置，再比较首次结果",True)
    p("从2023年和2025年的1月分别起算，每次复核3个月，最多入选5项。在同一产品上一自然年的12行中，任取两行删除，其余记录不变。每次都从原表重建，六个产品、两个年份各66种组合，共792例。另做144个单缺月案例。每次都给出事先固定的六类原名。")
    p("原提示组汇总所有目标月明示的缺口并去重，允许后续目标月补充线索。扩展组读取源月清单。第三种方法直接从应有的12个月中减去实收月份，只用既定范围和残表。三者都与删除记录逐案比对。首次列全要求产品和月份完全相同，多报或漏报一项均判失败。")
    p("主实验的936份输入各请求两次分析接口，开关各一次。代码2按两组提示补回对应原行，调用同一评分核心，检查是否仍有待查。只有模拟实验能直接取回原数，实际须向上游核实。")
    a.code(2,"按首次披露的源月补回原值并重算","scripts/phase5_study.py",108,111)
    t("表2　季度双缺月配对结果。每例删除两个源月，合计1,584个",
      ["比较方法","首次列全（例）","找对源月（个）","多报（个）","补后待查（项次）"],
      [[name,r["first_exact"]+"/792",f"{int(r['first_hits']):,}/1,584",r["first_extra"],f"{int(r['first_left']):,}"]
       for name,r in [("原提示",primary)]]+
      [[name,primary[k+"_exact"]+"/792",f"{int(primary[k+'_hits']):,}/1,584",primary[k+"_extra"],last]
       for name,k,last in [("缺口分析","map","0"),("月历差集","calendar","未另行补录")]],
      [84,103,108,73,109],3.5,centers=(1,2,3,4),accent=(2,))
    p("表2中，扩展比原提示多列全540例，反向为0例，首次列全率从31.82%升至100%，相差68.18个百分点。原提示漏掉540个源月，补录后仍有1,620项次待查。月历差集也能找全纯缺行，新增功能的价值在于同时指出影响和补录顺序的后果。")
    h("3.2　为什么原提示恰好列全252例",True)
    p("设上年两处缺月为i、j，且i＜j。次年第t月仍要查上年第t月至12月。仅当i＜t≤j，较早缺月移出窗口、较晚缺月仍在，原提示才会显示第二个原因。第一季度t最大为3，故i只能是1或2。图3逐格对照实测结果。")
    f(3,"双缺月位置与原提示的列全情况。每格对应一种位置，在六类产品、两个年份重复核对",triangle(cases))
    p("每个产品每年均列全11＋10＝21例，合计21×6×2＝252。图中的同一格在12轮上结果一致，差异来自日历结构。这里已枚举指定范围的全部位置，按792个独立样本计算置信区间会夸大证据。")
    n("实验方案 "+src("phase5.json","configs/phase5.json")+"　逐案数据 "+ev("cases.csv")+"　分组汇总 "+ev("comparison.csv")+"　复算 "+src("verify_phase5.py","scripts/verify_phase5.py"))

    a.start("敏感性、开销与责任审计")
    h("4　增益在哪里消失，系统又付出了什么代价")
    h("4.1　复核跨度决定原提示能否暴露第二处缺口",True)
    p("我保留相同删除位置和1月起点，只改变观察到第几个月。表3中1、6、12个月的对照直接调用核心函数，共2,376例。加上接口主实验，共3,312个案例。去掉新增解释后，两个条件下的分数、名次、分组、待查原因等原字段逐案相同。")
    grid=[]
    for size,span in [(1,3),(2,1),(2,3),(2,6),(2,12)]:
        r=summary[size,span]
        grid.append([str(size)+"个月",str(span)+"个月",r["trials"],r["first_exact"],r["map_exact"],
                     f"{100*int(r['map_wins'])/int(r['trials']):.2f}"])
    t("表3　相同起点下的首次列全案例数与列全率差值",
      ["删除数","复核跨度","案例数","原提示","缺口分析","差值（百分点）"],grid,
      [68,80,70,73,79,107],3.1,(0,1,2,3,4,5),(3,))
    p("只缺一个月时，没有第二个原因会被遮住。复核全年时，较早缺月最迟为11月，12月已能看到另一个。此时两种方法都列全。若只需要查缺行且手边有应有月份清单，月历差集已经足够。若缺口相互重叠，接手者还需知道补哪一项能先恢复评分。")
    h("4.2　单独补一项的效果可以检验",True)
    p("在车辆贷款或租赁样例中，删除2022年2月一行，同时把2023年1月标为未完结。前者只影响次年1月和2月，后者还影响3月。图4的五条依赖指向三个目标。即使月历上有1月这一行，仍须确认实际月结状态。")
    f(4,"两种缺口同时出现时的逐月判断。单独确认并补齐当年1月可先恢复3月",mixed())
    p("21项接口审计全部符合预期。连续13个源月标为未完结时，三个目标合计36条关联。整类漏传但未给清单时，系统只能提示范围未核对。若上游已把缺行写成合法的0，程序无法区分真零与误填零。这些情形须回查源表。")
    p("核验时，我采用相反的推算方向。系统从待查目标回看历史，核验程序从被删源月向后数，逐一检查距离是否在1至12个月内。这条规则只用于上年删行实验。测试再故意漏掉一条关联、重复一条关联，或把共同阻塞伪造成唯一阻塞，三种错误都被检出。")
    h("4.3　解释需要额外计算",True)
    lo,hi=min(cost["block_median_ms"]),max(cost["block_median_ms"])
    p(f"在同一台Windows 11电脑上，用622行双缺月表预热3对，再交替先后顺序测60对。计时覆盖本机HTTP分析和JSON解析，未含绘图、下载与人工操作。关闭与开启时P50为{cost['off_p50_ms']:.2f}和{cost['on_p50_ms']:.2f}毫秒，P95为{cost['off_p95_ms']:.2f}和{cost['on_p95_ms']:.2f}毫秒，均低于1秒的工程目标。两项分位数分别取各组升序第30和第57个值。")
    p(f"开启后，逐对耗时增加的中位数为{cost['delta_median_ms']:.2f}毫秒。按顺序分六组，每组10对，组内中位增量为{lo:.2f}至{hi:.2f}毫秒。响应增加{cost['on_bytes']-cost['off_bytes']}字节。另测一次同进程Python分配峰值，由{cost['off_peak_kib']:.1f}升至{cost['on_peak_kib']:.1f} KiB。结果仅适用于该样例和单机环境。")
    p("分派补数任务时，应按产品原名和源月去重，并保留关联表。若全表均可评分，服务直接返回空解释，省去再次读取月表的开销。")
    n("审计 "+ev("audit.csv")+"　　 逐对耗时 "+ev("latency.csv")+"　　 成本汇总 "+ev("cost.json")+"　　 界面走查 "+ev("browser.json"))


    a.start("监控、部署与最终发布计划")
    h("5　从离线回放到本机部署")
    h("5.1　产品构成改变时，何时应当复评",True)
    p("即使程序没有算错，产品构成改变也可能让有限名额流向不同业务。我以2022年六类产品合计150,426条投诉为参照，计算每类当季份额与参照份额之差的绝对值，六项相加后除以2，得到总变差距离TV。TV为0表示份额相同。")
    p("按实验方案，单季TV达到0.10先关注，连续两个完整季度均达线则交人工复评。该阈值是试行规则。旧表缺少月结声明，图5在副本中假定已完结，按真实计数回放12个季度。未获得确认的实际批次应暂停。")
    f(5,"六类投诉构成相对2022年的变化。水平线表示关注阈值，实心橙点表示首次复评",trend(replay))
    p("2024年第一、二季度的TV分别为0.117、0.168，首次复评落在第二季度。阈值改为0.15或0.20，首次复评分别推至2024年第三季度、2025年第一季度。若删去2024年5月的车辆贷款记录，第二季度暂停，连续计数中断，直到第四季度才再次满足条件。")
    p("监控也会漏掉重要变化。把2023年第一季度六类计数同时翻倍，总量从48,173升至96,346，TV仍为0.076。仅把催收量乘四，TV升至0.299。因此还要并看总量、原始产品名和待查占比。构成变化本身无法证明模型失效或企业存在过错。")
    h("5.2　运行、异议与回退",True)
    p("候选系统使用Python 3.10及以上版本的标准库，在127.0.0.1运行，无外部模型调用费用。按提交标签保存模型配置、输入摘要和依赖。只收聚合表，限制2 MiB、5万行和100类产品。运行日志仅记路径、状态与耗时，导入前仍须排查产品名夹带的个人信息。")
    t("表4　从提示到处置的责任分配",["信号","当批处置","何时可以恢复"],[
      ["月结或清单存疑","复核人暂停结案，请提供者查原表。","确认产品范围与月结，补正后重算。"],
      ["解释与下载不符","停发关联表，关闭解释，逐项核查。","重导同一批次，对齐源月与目标月。"],
      ["评分改变或误传隐私","停止服务，隔离输出，通知负责人。","恢复阶段四标签，复测后撤换旧表。"],
      ["连续漂移或持续漏查","先核查标签、渠道及样本覆盖。","用未调参时期复评，审定后再换模型。"]
    ],[108,182,187],3.8)
    p("表4为拟议流程。接手者按批次、产品和月份提出异议，提供者回查源表，复核人保留更正依据。指纹无法检测导出后的改写。争议未解时暂缓，禁止自动判责。")
    h("5.3　候选发布与答辩",True)
    p("答辩前，我计划先在另一台电脑复跑，再按第6节组织自愿试做，把个人配对差值、失败样例及是否启用的理由写入终稿。若漏查未减少或错报增加，就保留原流程。演示时先重现双缺月、单项补正和完整恢复，再展示全年无增益与监控漏报。")
    n("回放 "+ev("monitor.csv")+"　阈值对照 "+ev("audit.json")+"　运行与恢复 "+src("phase5_operations.md","docs/phase5_operations.md"))

    a.start("个人贡献、协作记录与结论")
    h("6　个人贡献与研究反思")
    p("表5按研究任务重述我的要求，并把审阅与实现过程中形成的追问整理成第一人称，包含事后归纳。生成式AI协助拟定实验、编程、操作PyCharm、执行走查及整理图文。自动化记录用于说明程序实际执行了什么，不能代替我本人的试做。")
    t("表5　我给AI的提示词与核验结果（按任务整理）",["编号","我给AI的提示词","AI给出的建议或采取的行动"],[
        ["1","老师问产品月是怎么构建的。能从一行数字反查它来自哪些记录吗？","按收件年月和产品原名解释汇总，核对图1中车辆贷款946条与前期交叉表。"],
        ["2","名单没变，分数也没变吗？把填零前后的结果逐项对一遍。","对照72轮实验，其中40轮名单不变，分数却累计改变150项次。"],
        ["3","三条待查都写缺5月。我补回5月为什么还算不出来？用原数试一下。","重现5月和9月同时漏传的样例。仅补593条后三项仍待查，补齐后全部恢复。"],
        ["4","别只看第一条提示。把原系统整张待查表读完，还会漏掉第二个月吗？","合并所有已明示的源月，原系统列全252例。图3给出按月份手算的独立核对。"],
        ["5","直接拿月历做差也能找到缺行，新增功能到底多做了什么？","加入月历对照，并用缺行与未结并存的例子核查单补一项的效果。"],
        ["6","能不能主动找个新方法没有优势的场景？不要只放好看的结果。","把复核跨度延至全年，两种提示均列全792例，单缺月时也持平。"],
        ["7","程序和答案都由你生成，怎样知道它真的查得出错误？","故意漏掉或重复一条关联，再伪造唯一阻塞项。三种错误均被核验程序检出。"],
        ["8","六类投诉一起翻倍，监控会报警吗？我需要知道它漏掉什么。","回放同比例放大的副本，构成指标不变。建议同时检查总量与产品名。"],
        ["9","界面测试通过了，就能说人查得更快吗？怎样设计一次公平的试做？","设计8道题，两种提示都配月历。用两种顺序分别记录漏查、错报和用时。"],
        ["10","老师从标签打开的代码，能对上报告的数据吗？别只核对主分支。","区分方案提交、实验提交和正式标签。为14份实测材料建立文件摘要清单。"]
    ],[35,215,227],3.25,centers=(0,),accent=(4,5))
    h("6.1　反馈、局限与结论",True)
    p("表6记录教师意见和具体修改。99项程序测试和两轮浏览器走查（18项、12项）均通过，三者有重叠。实际效果仍需按支持纠错的设计原则[4]开展真人对照。")
    t("表6　前期反馈及本次处理",["来源与意见","采取的行动","位置与后续核对"],[
        ["阶段一　题目、代码、提问","明确题目，呈现关键实现与追问。","首页、代码1和2、表5"],
        ["阶段二　产品月构建、图示","补充原始记录到月份的例子。","图1、数据文件"],
        ["阶段三、四　评语待定","沿用已核验结果，未推定教师意见。","收到批阅后逐项补录。"]
    ],[142,183,152],3.2)
    p("在季度双缺月实验中，经过一轮补录，扩展组792例全部解除待查，原提示组为252例，净增540例。对我而言，增加这张表的理由是让接手者知道哪些评分能先恢复。若只查缺行，我会选更简单的月历差集。尚无真人数据，不能据此推断人工漏查率或节省的工时。")
    n("验收 "+ev("run_log.txt")+"　　试做 "+src("phase5_pilot.md","docs/phase5_pilot.md")+"　　复现 "+src("README.md","README.md")+"　　清单 "+ev("manifest.json"))
    h("参考文献",True)
    for s in [
        '[1] Consumer Financial Protection Bureau. '+link("Consumer Complaint Database","https://www.consumerfinance.gov/data-research/consumer-complaints/")+'. 2026-12-28访问。',
        '[2] Liu F T, Ting K M, Zhou Z H. '+link("Isolation Forest","https://doi.org/10.1109/ICDM.2008.17")+'. ICDM, 2008, 413–422.',
        '[3] Rubin D B. '+link("Inference and Missing Data","https://doi.org/10.1093/biomet/63.3.581")+'. Biometrika, 1976, 63(3), 581–592.',
        '[4] Amershi S, et al. '+link("Guidelines for Human-AI Interaction","https://doi.org/10.1145/3290605.3300233")+'. CHI, 2019, 1–13.'
    ]:
        p(s,indent=False,after=2.5,color=GRAY)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir",type=Path,required=True)
    parser.add_argument("--fonts",type=Path,default=Path("C:/Windows/Fonts"))
    args=parser.parse_args()
    for name,filename in [("Song","simsun.ttc"),("Hei","simhei.ttf"),("Mono","consola.ttf")]:
        pdfmetrics.registerFont(TTFont(name,str(args.fonts/filename)))
    pdfmetrics.registerFontFamily("Song",normal="Song",bold="Hei")
    paper=Paper(args.output_dir)
    article(paper)
    paper.finish()
