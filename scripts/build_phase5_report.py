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
from phase5_single_repair import export as export_repairs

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
    repairs=export_repairs(a.out/"single_repair.csv")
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
    a.start("研究问题与个人贡献")
    p(TITLE,19.4,25,False,after=4,bold=True,center=True,prefix="# ")
    p("——"+SUB,13,17,False,after=7,center=True)
    p("孙永滔　　85263225　　2026年12月28日",11.4,15,False,bold=True,after=8,center=True)
    n("项目仓库　"+link("github.com/Syt142/financial-complaints-analysis",REPO)
      +"　　提交标签　"+link(TAG,REPO+"/tree/"+TAG)
      +"<br/>阶段五　创新、部署与最终综合　　 实验方案　"+link(PLAN[:7],REPO+"/tree/"+PLAN)
      +"　　 程序与原始实测　"+link(CODE[:7],REPO+"/tree/"+CODE))
    p("<b>摘　要　</b>本研究考察如何识别投诉量的异常增长，以及如何避免把缺失数据误当作没有增长。在六类产品中注入25%模拟增长，滚动MAD在验证期、保留期分别命中94/200和96/200次。216项独立复算一致，但误填零后有40轮名单不变而得分改变。季度双缺月时，首次列全率由252/792升至792/792，与月历差集持平。逐月关联还指出哪些评分可先恢复。结果限于指定缺失情形，不能据此推断真实风险。",indent=False,before=4,after=7)
    p("<b>关键词　</b>金融投诉　异常增长　滚动中位数绝对偏差　缺失数据　人工复核",indent=False)
    h("1　项目总结与个人贡献")
    p("一份排满20项的复核名单也可能漏掉重要月份。车辆贷款或租赁的2023年1月、2月原排验证期第4、第11。删掉2022年2月的一行历史数据后，这两个候选月都从名单消失，交出的表却仍有20行。")
    p("我最初关心一台电脑能否读完原始文件。这个例子让我把验收范围扩大到每个候选月份，尤其是那些没有出现在名单里的月份。表1列出了我的判断依据。")
    p("<b>核心主张。</b>在已知产品清单、复核第一季度且同一产品上年缺两个月时，把逐月提示从首个缺口扩展到全部缺口，能提高首次列全率，同时保持原得分和名次。")
    t("表1　五个阶段的研究问题、结果与个人贡献",["阶段","研究问题","关键结果","我的决定与核验方式"],[
        ["一","普通电脑能否处理整份文件？","8.93 GB快照含16列、16,545,376条记录。","我在PyCharm运行20项测试，追问小样例与全量读取分别能证明什么。"],
        ["二","一个复核名额对应什么？","6类产品覆盖104个月，形成624个产品月。","我确定按产品月排序、验证期取前20项，要求从原始记录说明构建过程。"],
        ["三","怎样公平选择模型？","验证期200次模拟中，三种方法命中94、37、60次。","我确认三种方法共用注入位置和名额，要求核查选型依据与仓库版本。"],
        ["四","名单相同能否说明结果相同？","72轮中误填零累计改变253项次得分。","我要求分别核对名次和得分，再检查缺月、整类漏传和月结声明。"],
        ["五","接手者能否一次找到待补月份？","季度双缺月共792例，首次列全净增540例。","我要求补算单补效果，并区分缺口数、恢复的评分数和新增收益。"]
    ],[35,93,146,203],4.3,centers=(0,),accent=(5,))
    n("表1说明，验收一份名单还需要追查原始数据、排序规则和未评分的原因。")
    h("1.1　个人贡献与共同成果的界限",True)
    p("我负责研究范围、比较条件和技术验收。数据整理、产品月面板和复核系统属于前四阶段的共同项目成果。本阶段，我要求用同一批逐案记录回答两个问题。一次能否把缺口列全？如果只能先补一行，应当补哪一行？")
    p("我把直接核对月历作为判断新增功能是否必要的对照。应交月份固定时，从月历中划去已收到的月份就能找到缺行。若要分批补数，还需要知道每一行影响哪些评分。第4节检验这两项任务是否总能同时完成。")
    p("阶段三我要求核对仓库标签。冻结方法时还没有结果文件，单凭当时的提交号无法复算。因此我在首页分列实验方案、实测记录与提交标签，最后一项还包含本次补算。")
    p("我把不改变原评分列为验收前提。自动化记录显示，99项测试通过。在包括单缺月和不同复核跨度的3,312例对照中，开启“缺口分析”前后的得分、排名和入选状态逐案一致。")
    n("数据 "+src("full_run.json","evidence/full_run.json")+"　面板 "+src("panel.csv","evidence_phase2/panel.csv")+"　复算 "+src("independent_scores.csv","evidence_phase4/independent_scores.csv")+"　运行 "+ev("run_log.txt"))

    a.start("数据口径与模型选择")
    h("2　方法与结果　产品月构建和增长检出")
    h("2.1　阶段一、二　确认每行数字代表什么",True)
    p("样例测试通过无法证明程序读完了整个文件。我在PyCharm运行20项测试后，追问怎样核实全量处理。样例能检验换行和重复编号，数据规模还要查运行日志和交叉表。")
    p("课程数据来自美国消费者金融保护局（CFPB）投诉快照[1]。程序流式读取CSV，按收件时间的UTC年月和产品原名分组，每条投诉计一次。不同公司、有无公开叙述都计入同一组。图1给出一个实例。")
    f(1,"投诉聚合与复核分流。同一产品同月的投诉只形成一个候选项",flow())
    p("2023年8月新旧征信标签并存，分别有20,736条和77,311条。为避免把分类变化当成增长，我将主分析限于2017年5月至2025年12月连续出现的六类原标签。")
    p("房贷、助学贷款、债务催收、支票或储蓄账户、车辆贷款或租赁、汇款与虚拟货币等货币服务合计1,698,605条。624个产品月与交叉表逐行相符。六类在2023至2024年验证期仅覆盖同期投诉的11.25%，因此结论不能外推至全部产品。")
    h("2.2　阶段二　用手算检查增长得分",True)
    p("历史没有波动时也要能算出有限的得分。我要求用手算检查这一点。取目标月之前12个月的中位数作基准，以中位数绝对偏差（MAD）衡量波动。若历史每月均为100条，当月升至130条，代码1把尺度下限设为1，故得分为30。测试还改动了未来月份，核对过去的得分是否保持不变。")
    a.code(1,"增长得分的计算与零波动保护","complaints_analyzer/phase2.py",83,88)
    h("2.3　阶段三　把选型和事后解释分开",True)
    p("只有滚动MAD符合预设的选型条件。阶段二按四档增幅各模拟200次。表2取其中最小的25%增幅比较三种方法。同一期共用面板和注入位置，每次只增加一个产品月的计数，该位置入选即命中。验证期取前20项，2025年保留期取前10项。")
    t("表2　同一时期各方法的配对检出结果",["比较方法","验证期命中","保留期命中","复核得分所需信息"],
      [[name,str(hits["validation",k])+"/200",str(hits["test",k])+"/200",reason] for k,name,reason in [
          ("mad","滚动MAD","近12个月的计数与波动"),
          ("seasonal","上年同月","一年前同月的计数"),
          ("iforest","孤立森林[2]","开发期拟合的模型及特征")]],
      [101,89,89,198],3.1,centers=(1,2),accent=(1,))
    p("表2显示滚动MAD验证期检出率为47%，另两种均落在预设的3个百分点容差之外。选定方法后才核验保留期。6个月窗口虽命中117次，仅作敏感性分析。要改用它，需另取独立时段检验。")
    p("我尤其关注94次命中里有多少是新增发现。27次注入落在本来就会入选的位置，剩下173次里新增入选67次，比例为38.7%。只引述47%会掩盖这个区别。")
    n("构建 "+src("cross_tables.csv","evidence/cross_tables.csv")+"　注入 "+src("injection_summary.csv","evidence_phase2/injection_summary.csv")+"　比较 "+src("summary.csv","evidence_phase3/summary.csv")+"　选型 "+src("decision.json","evidence_phase3/decision.json"))


    a.start("输入完整性与交接设计")
    h("3　系统验收与缺失数据的影响")
    h("3.1　阶段四　检验一份看起来正常的名单",True)
    p("完整输入下，216项独立复算的得分与名次全部一致。我将验收分为两步，先逐项比对验证期144项和保留期72项，再只改一行，观察系统如何解释差异。")
    p("第二步回到开头的例子。2022年2月，车辆贷款或租赁有741条投诉。删去这一行，2023年1月和2月因为缺少历史而转入待查，3月的历史从上年3月开始，仍能评分。原排名第21和第22的两个产品月顺次进入第19、第20位。若只检查输出是否有20行，这一变化便不会被发现。")
    p("我把缺行与确实没有投诉分开处理。填零等于对缺失的原因作出假设[3]。将六类产品与2022年的12个月交叉组合，每轮从完整表中删一行。表3对照了误填零与保留原值两种结果。")
    t("表3　单月缺失被误填为零时，名单和得分的变化",
      ["入选成员","得分","轮数","改变的得分（项次）","验收含义"],[
       ["不变","不变","13","0","两项检查均未发现差异"],
       ["不变","变化","40","150","单看名单会漏掉改分"],
       ["变化","变化","19","103","复核对象随之改变"],
       ["合计","—","72","253","每个产品月按轮次累计"]],[80,68,48,121,160],3.3,(1,2,3),(2,))
    p("表3中，名单不变的53轮里有40轮发生改分。若保留缺口并暂缓评分，72轮累计有468项次待查，其中67项次原本会入选。我的取舍是把受影响的月份单独列出，交接时同时给出主名单和待查表。这样做的代价是接手者需要再查多个窗口。")
    h("3.2　从缺行检查到缺口解释",True)
    p("零待查也不能证明输入完整。每轮移除一个产品的全部104行，若不提供应有产品清单，六轮均显示零待查。提供六类清单后，每轮均指出缺失的产品及24个待查月。因此我把产品范围和月结状态列为使用名单前的两项检查。")
    p("我沿用阶段四的缺口提示方案，把需补的月份称为源月，把受影响的评分月份称为目标月。每个目标依赖当月及之前12个月。代码2汇总同一源月影响的全部目标，只有某个目标仅受这一项阻塞时，才把它加入可单独恢复的列表。")
    a.code(2,"按源月记录受影响目标以及单补即可恢复的目标","complaints_analyzer/phase5.py",32,38)
    f(2,"缺口与评分窗口的关系。两处缺口同时影响三个目标，单补任一行都无法恢复评分",dependency(example))
    p("图2中，车辆贷款或租赁漏传了2022年5月与9月，应补两行，受阻的是次年第一季度三次评分，关联表则有六行。若把每条关联当成一项补录任务，就会把同一行数据重复索取三次。")
    n("填零 "+src("gap_cross.csv","evidence_phase4/gap_cross.csv")+"　缺类 "+src("coverage.csv","evidence_phase4/coverage.csv")+"　输入 "+src("double.csv","data/phase5/double.csv")+"　界面截图 "+ev("impact.png"))

    a.start("季度双缺月的受控比较")
    h("4　阶段五的创新扩展与受控评估")
    h("4.1　同一张残表，三种方法能否首次列全",True)
    p("汇总全部缺口提高了首次列全率。我按一份补数请求验收。复核2023年或2025年第一季度时，六类产品共用5个名额。对一个产品，任删上年12个月中的两行。每组66种组合，六类、两年共792例。产品和源月须与删行记录完全相同，多报或漏报均判失败。")
    p("原提示组允许读完整张待查表，将各目标指出的首个缺月合并去重。扩展组汇总所有关联。月历差集组用应有月份减掉实收月份。前两组各按首次结果补回原行、重新评分。表4的待查数按目标月累计，月历差集只比较定位结果。")
    t("表4　第一季度双缺月实验。每例删除两个源月，共1,584个",
      ["比较方法","首次列全（例）","找到源月（个）","多报（个）","补后待查（项次）"],
      [[name,primary[k+"_exact"]+"/792",f"{int(primary[k+'_hits']):,}/1,584",primary[k+"_extra"],last]
       for name,k,last in [("原提示","first","1,620"),("缺口分析","map","0"),("月历差集","calendar","未另行补录")]],
      [84,103,108,73,109],3.4,centers=(1,2,3,4),accent=(2,))
    p("首次列全率由31.82%升至100%，相差68.18个百分点。两种提示逐案对照，扩展多列全540例，反向为0例。月历差集也能全部找齐，新增功能还能提供什么？")
    h("4.2　逐案补算唯一阻塞的价值",True)
    p("能先恢复部分评分的252例，全都要先补较晚月。每个待查目标有一个或两个缺口，仅受一处阻塞的目标数等于待查数的两倍减去关联数。分别只补较早或较晚月，1,584种补法对应144份不同输入，重算结果与提示逐项相符。")
    f(3,"格内为单补较晚月恢复的目标数。只有较早缺月在1月或2月时才有恢复机会",triangle(repairs))
    p("设上年缺月为i、j且i＜j。次年第t月仍需上年第t月至12月，故仅在i＜t≤j时可通过单补j恢复。若上年1月、3月漏传，单补3月可恢复次年2月和3月。图3合计恢复372项次，单补较早月均无效。")
    p("这252例恰是原提示已列全的案例。另540例虽多发现一个缺口，却必须两行都补才有用。372项次不能算作扩展新增的收益。已知月历和窗口也能推算同样的关系，扩展把这一步直接呈现在交接表中。")
    h("4.3　增益边界和运行成本",True)
    p("只缺一个月或复核全年时，扩展没有列全率优势。前者两组均列全144例。双缺月复核1、6、12个月时，原提示列全0、540、792例，扩展均为792例。相同日历结构在12组中重复出现，枚举结果不能按792个独立样本推断现实中缺月的频率。")
    p(f"本机对622行输入交替测60对，开启后接口耗时的配对增量中位数为{cost['delta_median_ms']:.2f}毫秒，P95由{cost['off_p95_ms']:.2f}升至{cost['on_p95_ms']:.2f}毫秒，单次测得的Python分配峰值由{cost['off_peak_kib']:.1f}升至{cost['on_peak_kib']:.1f} KiB，均不含人工操作。")
    n("方案 "+src("phase5.json","configs/phase5.json")+"　逐案 "+ev("cases.csv")+"　补算 "+revised("single_repair.csv","docs/phase5_report/single_repair.csv")+"　汇总 "+ev("comparison.csv")+"　计时 "+ev("cost.json"))


    a.start("适用边界与运行取舍")
    h("5　责任审计、部署与监控")
    h("5.1　有记录也可能不能用",True)
    p("有记录也可能尚未月结。图4中，车辆贷款或租赁的2022年2月缺行，2023年1月有记录却未结。月历差集只会报告前者，无法说明先补哪一行有用。")
    f(4,"缺行与未结并存时，从同一份输入出发，只有先补齐当年1月才能恢复3月评分",mixed())
    p("月结字段complete为0表示未完结，留空按行号退回。旧表无此列时允许回放，页面、主名单和待查表的非空行注明“完整性未声明”。关联表须与同批待查表合读。")
    p("历史窗口早于产品首次出现时，须先核实启用日期。21项接口审计均通过，覆盖顺序打乱、连续未结和错误后恢复。连续13个源月未结会产生36条关联，实际只有三个待查目标。")
    h("5.2　监控指标也会有盲区",True)
    p("产品构成监控会漏掉同比例增长。我以2022年六类共150,426条为参照，将当季各类份额与参照份额之差取绝对值，求和后除以2，得到总变差距离TV。单季达0.10先关注，连续两个完整季度达线才复评。图5按实际计数回放12季，假定各月已完结。")
    f(5,"六类产品构成的季度变化。按试行规则，2024年第二季度首次触发复评",trend(replay))
    p("2024年前两季TV为0.117、0.168。阈值若改为0.15或0.20，首次复评分别推至2024年第三季度或2025年第一季度。删去2024年5月一行后，第二季度暂停，第四季度才重新满足条件。")
    p("最值得警惕的是没有报警的对照。把2023年第一季度六类计数同时翻倍，总量从48,173增至96,346，TV仍为0.076。只把催收量乘四，TV升至0.299。因此我会并看总量、产品名和待查比例，先查数据来源再决定是否调整模型。")
    h("5.3　我的启用与回退条件",True)
    p("我只建议在本机用聚合表试运行。Python 3.10及以上版本仅需标准库。输入上限为2 MiB、5万行和100类产品。保存配置和输入摘要，日志只记路径、状态与耗时。按支持修正错误的设计原则[4]，复核人按批次、产品和月份提出异议，由数据提供者核对原表。争议未解时暂停结案。")
    p("解释与下载不符时关闭解释。原评分改变则停服并回退到阶段四标签。若误传个人信息，隔离输出并更正。恢复前我会复查输入范围、排名和图4的两种补法。")
    n("审计 "+ev("audit.csv")+"　回放 "+ev("monitor.csv")+"　阈值 "+ev("audit.json")+"　运行和回退 "+src("phase5_operations.md","docs/phase5_operations.md"))

    a.start("个人总结、结论与反思")
    h("6　个人总结、局限与反思")
    h("6.1　我如何检验生成式AI给出的答案",True)
    p("我最看重的追问是“出现什么结果时，我就应该放弃原来的判断？”我负责确定问题、审阅结果并限定结论。生成式AI协助编程、运行实验、核对数据与排版。表5按任务重述我的要求和修订中形成的追问，含事后归纳。")
    t("表5　提示词与核验结果（按研究过程整理）",["编号","我给AI的提示词","AI给出的建议或采取的行动"],[
        ["1","20项测试都通过了，怎样知道程序真的读完了近9 GB的文件？","区分样例测试与全量日志，再核对行数、产品月交叉表和面板计数。"],
        ["2","增长25%时命中94次。里面有多少次原本就在前20名？","按原名单拆分。原有27次入选，另外173次中新增67次。"],
        ["3","只核对名单会漏掉什么？把得分和入选成员的变化分开列。","交叉核对72轮结果，发现40轮名单未变，累计却有150项次得分变化。"],
        ["4","核对月历也能找全缺行。多一张关联表，具体能解决哪个问题？","比较图4的两种补法，说明存在未结记录时，哪些评分能先恢复。"],
        ["5","能先恢复的案例，和新找到缺口的案例，是不是同一批？","逐案匹配，能先恢复的252例都在原提示已列全的组内，与新增540例无交集。"],
        ["6","六类投诉一起翻倍，系统会提醒吗？","对照总量和构成，发现总量翻倍时TV不变，建议分别监控。"]
    ],[35,218,224],2.7,centers=(0,),accent=(5,))
    p("表5第5问揭示两组案例没有交集。表6回顾我如何界定研究对象并检查它的来源。")
    t("表6　前两阶段的研究问题与处理",["阶段与问题","我的处理","核对位置及边界"],[
        ["一　研究对象与输出","我确定按产品月筛查，说明排序规则和复核名额。","第1、2节。名次只表示复核次序。"],
        ["二　产品月如何构建","我要求按收件年月和产品原名核对计数。","图1。只保留连续的六类产品。"]
    ],[120,191,166],3.1)
    n("两处修订使我能把每个复核名额追溯到一个产品、一个月份和一项原始计数。")
    h("6.2　结论、局限与个人反思",True)
    p("<b>增长检出。</b>对25%模拟增长，滚动MAD在验证期、保留期分别命中94/200和96/200次。验证期增长100%时命中190/200次。大幅增长容易检出，轻微变化却常被漏掉。没有真实异常标签，这些比例不能解释为真实风险识别准确率。")
    p("<b>缺失数据。</b>216项复算一致只能确认完整输入下的结果。72轮删行后，误填零改变253项次得分，暂缓评分使67项次原入选记录转入待查。我选择保留待查原因和原始范围，因为缺失会改变谁得到复核机会。仍无法从一个合法的0识别上游误填。")
    p("<b>交接完整性。</b>季度双缺月的首次列全率由252/792升至792/792，月历差集同样找全。只查缺行用月历即可，分批补正时再用关联表。后续可通过真人试做检验漏查和用时。")
    p("我现在会追问每一项为何入选或消失。开头的20个名额始终排满，原来排第4、第11的月份却消失了。最后的540例中，系统多找到了缺口，先补哪一行却都无法恢复评分。再遇到这类任务，我会先问“哪些行必须一起补”，再安排补录顺序。")
    h("参考文献",True)
    for s in [
        '[1] CFPB. '+link("Consumer Complaint Database","https://www.consumerfinance.gov/data-research/consumer-complaints/")+' [DB/OL]. [2026-12-28].',
        '[2] Liu F T, Ting K M, Zhou Z H. '+link("Isolation Forest","https://doi.org/10.1109/ICDM.2008.17")+' [C]//ICDM. IEEE, 2008, 413–422.',
        '[3] Rubin D B. '+link("Inference and Missing Data","https://doi.org/10.1093/biomet/63.3.581")+' [J]. Biometrika, 1976, 63(3), 581–592.',
        '[4] Amershi S, et al. '+link("Guidelines for Human-AI Interaction","https://doi.org/10.1145/3290605.3300233")+' [C]//CHI. ACM, 2019, 1–13.'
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
