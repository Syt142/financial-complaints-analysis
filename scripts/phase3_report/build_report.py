"""Build the cumulative, evidence-backed phase-three PDF, editable text and figures."""
import argparse
import csv
import html
import json
from pathlib import Path
import re
import textwrap

from reportlab.graphics import renderSVG
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (KeepTogether, PageBreak, Paragraph, Preformatted,
                                SimpleDocTemplate, Spacer, Table, TableStyle)

from comparison_figures import FRACTIONS, MODELS, NAMES, curves, debt_months
from month_figures import build_month_figures


def project_directory():
    for parent in (Path.cwd(), *Path(__file__).resolve().parents):
        for path in (parent, parent / "outputs/phase1_project"):
            if (path / "configs/phase2.json").is_file():
                return path
    raise FileNotFoundError("Supply --project-root with the directory containing configs/phase2.json")


def records(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def document_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def percent(value):
    return f"{100*float(value):.1f}%"


def count_value(value):
    return f"{int(value):,}"


def named_product(product):
    return {"Mortgage":"房贷","Student loan":"学生贷款","Debt collection":"债务催收",
            "Checking or savings account":"支票或储蓄账户","Vehicle loan or lease":"车辆贷款或租赁",
            "Money transfer, virtual currency, or money service":"汇款相关服务"}[product]


def options():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--project-root", type=Path)
    p.add_argument("--evidence-dir", type=Path)
    p.add_argument("--output-dir", type=Path, required=True)
    p.add_argument("--code-version", default="2690e9e6e1aa5b230a071bf115e447111cc8b8b6",
                   help="Immutable preregistered commit for the methods, tests and selection protocol.")
    p.add_argument("--student-ids", nargs=2)
    p.add_argument("--date", default="2026年11月29日")
    p.add_argument("--font-regular", default="C:/Windows/Fonts/simsun.ttc")
    p.add_argument("--font-bold", default="C:/Windows/Fonts/simhei.ttf")
    args=p.parse_args()
    if not re.fullmatch("[a-f0-9]{40}",args.code_version):
        p.error("--code-version must be a full Git SHA")
    if args.student_ids and any(not re.fullmatch(r"[0-9]{8}",n) for n in args.student_ids):
        p.error("--student-ids expects two eight-digit identifiers")
    return args


class Article:
    def __init__(self,args):
        self.out=args.output_dir
        self.out.mkdir(parents=True,exist_ok=True)
        self.root=(args.project_root or project_directory()).resolve()
        self.e=args.evidence_dir or self.root/"evidence_phase3"
        self.version=args.code_version
        self.repo="https://github.com/Syt142/financial-complaints-analysis"
        self.story=[]
        self.md=[]
        pdfmetrics.registerFont(TTFont("CN2",args.font_regular))
        pdfmetrics.registerFont(TTFont("CN2B",args.font_bold))
        pdfmetrics.registerFontFamily("CN2",normal="CN2",bold="CN2B")
        mono="Courier"
        font_path=Path("C:/Windows/Fonts/consola.ttf")
        if font_path.is_file():
            pdfmetrics.registerFont(TTFont("ReportMono",str(font_path)))
            mono="ReportMono"
        width=A4[0]-2*56.8-12
        self.w=width
        self.base=ParagraphStyle("Body",fontName="CN2",fontSize=10.5,leading=12.1,
                                 rightIndent=7,firstLineIndent=21,spaceAfter=4,
                                 wordWrap="CJK",allowWidows=0,allowOrphans=0)
        self.note=ParagraphStyle("Note",parent=self.base,fontSize=10,leading=11.5,firstLineIndent=0)
        self.cell=ParagraphStyle("Cell",parent=self.note,leading=11,rightIndent=0,spaceAfter=0)
        self.cap=ParagraphStyle("Cap",parent=self.cell,fontName="CN2B",alignment=TA_CENTER,
                                spaceBefore=4,spaceAfter=3)
        self.section=ParagraphStyle("Section",parent=self.base,fontName="CN2B",fontSize=14,
                                    leading=17,firstLineIndent=0,spaceBefore=7,keepWithNext=1)
        self.subsection=ParagraphStyle("Subsection",parent=self.section,fontSize=11.5,leading=14,
                                       spaceBefore=3)
        self.title=ParagraphStyle("Title",parent=self.cell,fontName="CN2B",fontSize=18.5,leading=24,
                                  alignment=TA_CENTER,spaceAfter=5)
        self.by=ParagraphStyle("Byline",parent=self.cell,fontSize=11.5,leading=15,alignment=TA_CENTER,
                               spaceAfter=3)
        self.code_style=ParagraphStyle("Code",fontName=mono,fontSize=10,leading=12)

    def text(self,text,style=None):
        self.story.append(Paragraph(text,style or self.base))
        text=re.sub(r'<link href="([^"]+)"[^>]*>(.*?)</link>',r'[\2](\1)',text)
        self.md.append(html.unescape(text.replace("<b>","**").replace("</b>","**").replace("<br/>","\n")))

    def head(self,text,sub=False):
        self.text(text,self.subsection if sub else self.section)
        self.md[-1]=("### " if sub else "## ")+self.md[-1]

    def link(self,path,caption):
        return f'<link href="{self.repo}/blob/{self.version}/{path}" color="#24546B">{caption}</link>'

    def table(self,caption,headers,rows,widths):
        self.story.append(Paragraph(caption,ParagraphStyle("TableTitle",parent=self.cap,keepWithNext=1)))
        matrix=[[Paragraph(html.escape(str(s)),self.cell) for s in row] for row in (headers,*rows)]
        t=Table(matrix,colWidths=[self.w*w/sum(widths) for w in widths],repeatRows=1,hAlign="LEFT")
        t.setStyle(TableStyle([("VALIGN",(0,0),(-1,-1),"TOP"),("LINEABOVE",(0,0),(-1,0),.8,colors.black),
                               ("LINEBELOW",(0,0),(-1,0),.55,colors.HexColor("#47606A")),
                               ("LINEBELOW",(0,-1),(-1,-1),.8,colors.black),
                               ("LEFTPADDING",(0,0),(-1,-1),4),("RIGHTPADDING",(0,0),(-1,-1),4),
                               ("TOPPADDING",(0,0),(-1,-1),2),("BOTTOMPADDING",(0,0),(-1,-1),2)]))
        self.story.extend([t,Spacer(1,4)])
        self.md.extend([caption,"\n".join("| "+" | ".join(map(str,row))+" |" for row in
                                         [headers,["---"]*len(headers),*rows])])

    def figure(self,caption,drawing,name):
        self.story.extend([KeepTogether([drawing,Paragraph(caption,self.cap)]),Spacer(1,3)])
        renderSVG.drawToFile(drawing,str(self.out/name))
        self.md.append(f"![{caption}]({name})")

    def listing(self,title,relative,start,end,context=None):
        lines=(self.root/relative).read_text(encoding="utf-8").splitlines()
        offset=next((i for i,line in enumerate(lines) if context in line),0) if context else 0
        i=next(i for i in range(offset,len(lines)) if lines[i].lstrip().startswith(start))
        j=next(j for j in range(i,len(lines)) if lines[j].lstrip().startswith(end))
        excerpt=textwrap.dedent("\n".join(lines[i:j+1]))
        for s in excerpt.splitlines():
            if pdfmetrics.stringWidth(s,self.code_style.fontName,10)>self.w-23:
                raise ValueError(f"Code too wide in {relative}:{i+1}: {s}")
        shown=f"{Path(relative).name}　{i+1}–{j+1}"
        top=Table([[Paragraph(title,ParagraphStyle("CodeTitle",parent=self.cell,fontName="CN2B")),
                    Paragraph(self.link(f"{relative}#L{i+1}-L{j+1}",shown),
                              ParagraphStyle("CodeRef",parent=self.cell,alignment=TA_RIGHT))]],
                  colWidths=[self.w*.55,self.w*.45])
        numbers="\n".join(str(k) for k in range(i+1,j+2))
        block=Table([[Preformatted(numbers,self.code_style),Preformatted(excerpt,self.code_style)]],
                    colWidths=[20,self.w-20])
        block.setStyle(TableStyle([("TOPPADDING",(0,0),(-1,-1),3),("BOTTOMPADDING",(0,0),(-1,-1),3),
                                   ("LEFTPADDING",(0,0),(-1,-1),1.5),("RIGHTPADDING",(0,0),(-1,-1),1),
                                   ("VALIGN",(0,0),(-1,-1),"TOP"),("BACKGROUND",(0,0),(-1,-1),colors.HexColor("#F3F5F6")),
                                   ("LINEABOVE",(0,0),(-1,0),.55,colors.HexColor("#7B9098")),
                                   ("LINEBEFORE",(1,0),(1,0),.4,colors.HexColor("#CDD7DB"))]))
        self.story.extend([KeepTogether([top,block]),Spacer(1,4)])
        self.md.extend([title+f"　[{shown}]({self.repo}/blob/{self.version}/{relative}#L{i+1}-L{j+1})",
                        chr(96)*3+"python\n"+excerpt+"\n"+chr(96)*3])

    def finish(self,ids):
        names=["孙永滔","束琪遇"]
        prefix="_".join((ids[i] if ids else "")+name for i,name in enumerate(names))
        path=self.out/(prefix+"_phase3_report.pdf")
        def footer(canvas,doc):
            canvas.saveState()
            canvas.setFont("CN2",9)
            canvas.setFillColor(colors.HexColor("#565F63"))
            canvas.drawCentredString(A4[0]/2,34,str(doc.page))
            canvas.restoreState()
        doc=SimpleDocTemplate(str(path),pagesize=A4,rightMargin=56.8,leftMargin=56.8,
                              topMargin=56.8,bottomMargin=56.8,title="金融产品月度投诉量的异常增长识别研究",
                              author="孙永滔、束琪遇")
        doc.build(self.story,onFirstPage=footer,onLaterPages=footer)
        (self.out/"报告3_可编辑稿.md").write_text("\n\n".join(self.md)+"\n",encoding="utf-8")
        return path


def read_experiment(a):
    summary={(r["split"],r["model"],float(r["fraction"])):r for r in records(a.e/"summary.csv")}
    times={(r["split"],r["model"]):r for r in records(a.e/"timing.csv")}
    for s in ("validation","test"):
        for model in MODELS:
            for f in FRACTIONS:
                row=summary[s,model,f]
                assert int(row["trials"])==200 and abs(int(row["hits"])/200-float(row["rate"])) < 1e-8
    for f in FRACTIONS:
        assert int(summary["validation","mad6",f]["trials"])==200
    return (summary,times,records(a.e/"real_candidates.csv"),records(a.e/"cases.csv"),
            document_json(a.e/"decision.json"),document_json(a.e/"metrics.json"))


def write_article(a,args):
    summary,times,selected,cases,decision,metrics=read_experiment(a)
    chosen=decision["selected"]
    observed=records(a.root/"evidence_phase2/panel.csv")
    prior=document_json(a.root/"docs/phase2_prompts.json")
    assert len(prior)==15
    panels=[r for r in observed if r["split"]=="validation"]
    test_rows=[r for r in observed if r["split"]=="test"]
    summed=lambda data: sum(int(r["count"]) for r in data)
    rate=lambda split,model,f=.25: float(summary[split,model,f]["rate"])
    winning=NAMES[chosen]
    val_rate=percent(rate("validation",chosen))
    test_rate=percent(rate("test",chosen))
    p,h,t,g=a.text,a.head,a.table,a.figure
    p("金融产品月度投诉量的异常增长识别研究",a.title)
    a.md[-1]="# "+a.md[-1]
    p("——基于大规模投诉记录的时间回测与模型比较",a.by)
    authors=["孙永滔","束琪遇"]
    p("　　".join(f"{name}（{n}）" for name,n in zip(authors,args.student_ids)) if args.student_ids
      else "　　".join(authors),a.by)
    p("阶段三　比较建模研究　　"+args.date,a.by)
    p(f'项目仓库　<link href="{a.repo}">{a.repo}</link><br/>提交标签　<link href="{a.repo}/tree/phase-3-submission" color="#24546B">phase-3-submission</link>　　预先冻结的实验代码　'
      f'<link href="{a.repo}/tree/{a.version}">{a.version}</link>',a.note)
    p(f"<b>摘　要　</b>为在固定复核名额下识别金融产品的月度投诉增长，我们将1,654.54万条投诉按产品原标签和收件月份汇总，选取六类产品连续104个月的624条观测。"
      f"比较滚动中位数、上年同月增长和孤立森林三种方法，在相同位置注入四档增长，并考察原始名单中的连续月份。验证期依照事先确定的规则选择{winning}。"
      f"注入25%增长时，该方法在验证期和2025年保留测试期的检出率分别为{val_rate}和{test_rate}。研究衡量的是固定预算下的模拟检出能力；真实增长的成因仍需人工判断。",a.note)
    p("<b>关键词　</b>金融投诉、产品月、异常增长、时间回测、孤立森林",a.note)
    h("1　引言")
    p("面对过万条月度投诉，复核人员需要先决定查哪个产品、哪个月。阶段一的流式统计表明，2025年相对2024年的投诉增量约有90.25%来自一个征信原标签。"
      "把所有产品合在一起看，会掩盖规模较小产品的异常变化。消费者金融保护局（CFPB）的数据库记录主动提交的投诉，产品覆盖和公开文本又受申诉渠道、分类与公开意愿影响[1–2]。我们因此从完整计数出发，分别比较每类产品自己的历史。")
    p("阶段二的12个月滚动基线对25%模拟增长检出94/200次，对100%增长检出190/200次。真实数据的20条复核线索中，债务催收占7条，2024年1月至6月连续入选。"
      "这引出两个选择模型时需要回答的问题：当增长只有四分之一时，哪种参照更容易让它进入名单？面对同一产品持续攀升，三种方法是否会反复占用几个月的名额？")
    h("2　数据与方法")
    h("2.1　从投诉记录到产品月",True)
    p("教师提供的8,925,381,287字节快照含16,545,376条投诉、16个字段，收件日期从2011年12月1日至2026年7月5日。我们将一种产品在一个自然月内收到的投诉记录数作为一条观测。程序从收件日期（Date received）取UTC年月，保留产品原标签（Product），按两列分组，每读到一条投诉就为该组合加一。投诉标识符用于质量核查；有无公开叙述均计入。")
    p("全库收件日期均可解析，121条记录缺少产品名，2,390条缺少标识符，有效数值标识符未见重复。空产品名保留在全库对账中，筛选具名产品时排除。图1用两类产品相邻三个月的真实计数说明一行数据从何而来。")
    construction,coverage=build_month_figures(a.w,a.root)
    g("图1　投诉记录的分组与计数示例",construction,"fig1_product_month.svg")
    p("2024年6月收件、产品为车辆贷款或租赁的投诉有946条，汇总为“2024-06，Vehicle loan or lease，946”。7月的1,025条单独占一行。使用收件月能够在同一时间尺度上比较增长，但公开日期可能晚于收件日期，因此本研究评估的是事后回测。")
    h("2.2　样本边界与时间划分",True)
    p("2017年5月至2025年12月共有104个月。逐个原标签检查，仅房贷、学生贷款、债务催收、支票或储蓄账户、车辆贷款或租赁、汇款相关服务在每月都有记录。图2显示，2023年8月旧征信标签仍有77,311条，新标签已有20,736条。两者的分类范围和重叠关系未经核定，缺失的标签月份也无法当作零条。")
    g("图2　入选六类产品和新旧征信原标签的月份覆盖",coverage,"fig2_label_coverage.svg")
    p(f"六类产品包含{summed(observed):,}条投诉，汇成6 × 104 = {len(observed)}个产品月。阶段二修订时，独立读取原始文件所得624个计数逐格一致。验证期六类产品共{summed(panels):,}条，占同期全库4,026,336条的11.25%。选择稳定标签提高了时间可比性，也限制了结论在新产品和分类重组产品上的适用范围。")
    t("表1　按整月划分样本及其用途",["区段","收件月份","产品月","用途"],
      [["预热","2017.05—2018.04","72","提供首个完整12月窗口"],
       ["开发","2018.05—2022.12","336","开发规则，建立孤立森林训练样本"],
       ["验证","2023.01—2024.12",str(len(panels)),"共20个复核名额，选择方法"],
       ["保留测试","2025.01—2025.12",str(len(test_rows)),"共10个复核名额，检验冻结方案"]],[.72,1.36,.61,2.01])
    p("表1的划分把同月六种产品放在同一区段，避免随机拆分月份。阶段一看过2025年年度总量，阶段二又对账了该年的月计数。阶段三把2025年的模型评分和模拟检出结果留到选型冻结后，三个模型使用同一测试段。")
    h("3　建模假设与实验设计")
    h("3.1　三种增长判断与预期偏差",True)
    p("三种方法都输出连续优先分数，只保留向上变化。分数单位各异，方法之间比较的是同一复核预算下的排名。我们预期滚动方法对近期突增敏感，同比方法可避开每年同月重复的旺季，多特征模型可能发现单一参照遗漏的变化。以下假设在查看验证结果前确定。")
    t("表2　三种候选方法的参照、假设与可能失败的条件",["方法","比较依据","预期适用情形与局限"],
      [["滚动MAD","同产品前12个月的中位数和历史绝对偏差中位数","近期稳定而当月突增时容易识别；连续上升会推高后续参照。"],
       ["上年同月","相对12个月前同一产品的计数增幅","能抵消重复的年内旺季；上年参照异常偏低可能造成很高的同比名次。"],
       ["孤立森林","三个相对增长特征在开发期特征空间中的隔离路径","能识别少见的组合；稀少训练样本、长期结构变化或分数并列可能影响排序。"]],[.85,1.62,2.53])
    p("滚动MAD先取此前12月中位数，再用绝对偏差中位数的1.4826倍估计尺度；尺度下限为1条。当前计数超过参照时，按超出值除以尺度排序。同比法以去年同月为参照，以去年同月计数与1的较大值作分母。两种方法对同一次增长可能给出不同结论，尤其当去年同月与近期走势相差很大时。")
    p("孤立森林在开发期的336个产品月上拟合[3]。将当前计数作log(1+计数)变换，分别减去同一产品过去12月中位数、上个月和去年同月的对应变换值。每棵树从训练集抽取64个样本，随机选取特征和切分值，64棵树的平均隔离路径越短，异常分越高。为满足只查增长的任务，只有当前计数高于本产品过去12月中位数时才保留其异常分。")
    method_listings(a)
    h("3.2　共享复核预算与配对模拟",True)
    p("验证期24个月取20个名额，测试期12个月取10个名额，两者均覆盖候选总数的13.89%。期内汇总全部产品月后再排序，因此某个月是否入选也取决于同一时期其他月份的分数。解释结果时把它视为按期整理线索的工作流。")
    p("每个区段设10个抽样种子，各从该区段无放回抽取20个产品月。在一个副本上只增加其中一个位置的计数，增幅取25%、50%、100%或200%，增量向上取整且至少一条。不同模型、不同增幅使用同一位置。每档200次，四档共800次；不同种子可能抽中同一产品月。变动后的计数可参与随后月份的历史参照，比较时需要重新排名。")
    p("主指标是25%注入点进入复核名单的次数占比。先按验证期主指标找出最高值，再在相差不超过3个百分点的模型中依次优先选同比、滚动MAD、孤立森林。此容差代表温和增长每200次相差至多6次命中时，更重视易解释、易复核的规则。参数、特征、抽样种子和排序流程在评价保留期前冻结。")
    p("报告同时列出更强增长的检出率、按种子划分的波动、原本未入选位置被新增发现的比例和评分耗时。真实候选没有人工确认的异常标签，无法由其计算真实准确率或误报率。相邻月连续入选表明复核负担可能集中，是否由同一事件引起仍需核查。")
    write_results(a,summary,times,selected,cases,decision,metrics,observed)
    write_contributions(a,summary,decision,metrics,prior)
    write_references(a)


def method_listings(a):
    a.listing("代码1　阶段二基线的历史窗口","complaints_analyzer/phase2.py",
              'if i < cfg["window"]:','history = [')
    a.listing("代码2　计算上年同月的相对增幅","complaints_analyzer/phase3_models.py",
              "previous_year =","return previous_year,")
    a.listing("代码3　孤立森林的增长方向与隔离分数","complaints_analyzer/phase3_models.py",
              "baseline, point =", "return baseline, 2.0")
    a.text("代码1–3显示了三种方法对“向上”的不同定义。同比法要求当前计数超过一年前的同月，滚动MAD与孤立森林都要求超过近期中位数。历史高点出现在去年还是近几个月，会影响同一产品月的资格和名次。同分时以收件月、产品原标签升序决定先后，仅有正分的候选可以占用名额。")


def write_results(a,summary,times,selected,cases,decision,metrics,observed):
    h,p,t,g=a.head,a.text,a.table,a.figure
    chosen=decision["selected"]
    best=max(float(summary["validation",m,.25]["rate"]) for m in MODELS)
    val=summary["validation",chosen,.25]
    test=summary["test",chosen,.25]
    error_table=records(a.e/"errors.csv")
    product_table=records(a.e/"per_product.csv")
    h("4　实验结果与分析")
    h("4.1　统一预算下的方法比较",True)
    p("表3每行使用一段时间内相同的模拟位置。每档的分母均为200次。“种子范围”给出25%增长在各个位置种子上的最小和最大检出率，描述抽到不同位置时的波动。末列是清空评分缓存后整批评分并排序的耗时中位数。")
    core=[]
    for split,name in (("validation","验证"),("test","测试")):
        for m in MODELS:
            r=summary[split,m,.25]
            core.append([name,NAMES[m],*[percent(summary[split,m,f]["rate"]) for f in FRACTIONS],
                         f'{percent(r["seed_min"])}–{percent(r["seed_max"])}',
                         f'{float(times[split,m]["median_ms"]):.2f}'])
    t("表3　三种方法的模拟检出率、抽样波动与计算成本",
      ["区段","方法","＋25%","＋50%","＋100%","＋200%","种子范围","毫秒"],core,
      [.52,.94,.59,.59,.68,.68,1.13,.55])
    g("图3　不同比例的单点增长进入固定复核名单的比例",curves(a.w,summary),"fig3_detection.svg")
    p(f'在验证期，{NAMES[chosen]}对25%增长检出{val["hits"]}/200次。图3的四个点依次代表四档注入强度，横向比较须保持在同一时间段。'
      f'该方法有{val["already_selected"]}次注入落在原本已入选的位置。在其余{200-int(val["already_selected"])}次中，新增进入名单{val["newly_selected"]}次，新增检出比例为{percent(val["rescue_rate"])}。这一区分可防止把本已值得复核的位置全部记为新发现。')
    p(f'保留期内，{NAMES[chosen]}对同档增长检出{test["hits"]}/200次；10个位置种子的检出率介于{percent(test["seed_min"])}和{percent(test["seed_max"])}之间。'
      '种子范围反映注入位置的抽样变化；同一时间段和位置可以在多个种子下反复出现，因而不能从中推断真实事件检出率的置信区间。')
    repeat=int(times["test",chosen]["repeats"])
    p(f'实验使用Python {metrics["python"]}和标准库，在同一台机器、同一进程内重复计时{repeat}次，验证和测试单批分别处理144和72行。森林一次训练耗时{1000*float(metrics["forest_fit_seconds"]):.1f}毫秒，'
      f'独立于表3的批量评分及排序时间。单次完整比较约{float(metrics["elapsed_seconds"]):.1f}秒。小批量耗时受机器负载影响，次毫秒差异不宜外推到生产环境。')
    h("4.2　窗口敏感性与产品差异",True)
    sensitiv=[]
    for f in FRACTIONS:
        short=summary["validation","mad6",f]
        base=summary["validation","mad",f]
        delta=(float(short["rate"])-float(base["rate"]))*100
        sensitiv.append([f"+{f*100:g}%",f'{short["hits"]}/200（{percent(short["rate"])}）',
                         f'{base["hits"]}/200（{percent(base["rate"])}）',f"{delta:+.1f}"])
    t("表4　验证期只改变滚动MAD窗口长度的敏感性实验",
      ["模拟增幅","6个月窗口","12个月窗口","差值（百分点，6减12）"],sensitiv,[.8,1.55,1.55,1.85])
    diff=(float(summary["validation","mad6",.25]["rate"])-float(summary["validation","mad",.25]["rate"]))*100
    p(f"表4将同一批位置重新评分，窗口之外的抽样、尺度下限、排序和预算均固定。窗口缩为6个月，25%增长的检出率变化为{diff:+.1f}个百分点。较短窗口既会改变历史中位数，也会改变波动尺度，"
      "此项实验只能归因于窗口长度的整体变化。6个月结果用于解释敏感性，不参与三种方法的选型。")
    subs=[r for r in product_table if r["split"]=="test" and r["model"]==chosen and float(r["fraction"])==.25]
    assert len(subs)==6
    subs=sorted(subs,key=lambda r:(float(r["rate"]),r["product"]))
    lo,hi=subs[0],subs[-1]
    p(f'对保留期的25%模拟增长分产品核查，{NAMES[chosen]}对{named_product(lo["product"])}检出{lo["hits"]}/{lo["trials"]}次（{percent(lo["rate"])}），'
      f'对{named_product(hi["product"])}检出{hi["hits"]}/{hi["trials"]}次（{percent(hi["rate"])}）。各产品抽中的次数不同，12个月的测试期又允许同一位置被重复抽取，不能据此断定某一产品长期更难识别。')
    h("4.3　从具体月份追查分歧",True)
    case={(r["model"],float(r["fraction"])):r for r in cases}
    positions=(0,.25,.50)
    rows=[]
    for f in positions:
        rows.append([str(case["mad",f]["observed"]),f'{int(100*f)}%',
                     *[case[m,f]["rank"] for m in MODELS]])
    t("表5　2024年6月车辆贷款或租赁在144个候选中的名次",
      ["模拟后计数（条）","增幅","滚动MAD","上年同月","孤立森林"],rows,[1.4,.72,.9,.9,1])
    panel={(r["month"],r["product"]):int(r["count"]) for r in observed}
    prod="Vehicle loan or lease"
    p(f'这一产品月原有946条投诉。以它为例只更改该格计数，并按同一规则重排全体144个候选。表5中，25%增长使计数达到1,183条，按MAD、同比和孤立森林分别排第{case["mad",.25]["rank"]}、'
      f'{case["seasonal",.25]["rank"]}和{case["iforest",.25]["rank"]}。同比取2023年6月的{panel["2023-06",prod]:,}条作参照，'
      '而滚动MAD取过去12月的中位数1,022条，历史MAD为74条。参照的选择直接影响新计数是否突出。表中名次覆盖全部候选；只有同时满足正分和前20名条件才会入选。')
    g("图4　债务催收在验证期的入选月份（深色为入选，横轴为月份）",
      debt_months(a.w,selected,observed),"fig4_debt_candidates.svg")
    counts={m:sum(r["split"]=="validation" and r["model"]==m and r["product"]=="Debt collection" for r in selected) for m in MODELS}
    p(f'图4中，三种方法为债务催收分配的20个名额分别有{counts["mad"]}、{counts["seasonal"]}和{counts["iforest"]}个。MAD在2024年1至6月连续入选；持续增长可能同时触发多个相邻月度检查。'
      '将连续月份作为一条调查线索可以节省名额，但也可能合并原因不同的事件。当前快照缺少已核实的事件边界，因此同一事件的实际数量仍未知。')
    dissent=[r for r in error_table if r["split"]=="test" and int(r["methods_selected"])==1]
    if dissent:
        e=min(dissent,key=lambda r:(int(r[r["selected_by"]+"_rank"]),r["month"],r["product"]))
        p(f'真实名单的分歧还出现在测试期。{e["month"]}的{named_product(e["product"])}有{int(e["count"]):,}条投诉，三种方法依次排第{e["mad_rank"]}、{e["seasonal_rank"]}和{e["iforest_rank"]}，'
          f'只有{NAMES[e["selected_by"]]}将其列入前10。这个例子按“仅一种方法选中且该方法名次最靠前”查询得到，能说明实际复核名单会改变；真实标签缺失，无法据此认定某一方法误报。')
    h("5　模型选择与部署边界")
    eligible="、".join(NAMES[m] for m in decision["eligible"])
    p(f'三种方法在验证期的25%模拟检出率最高为{percent(best)}，按3个百分点容差进入候选范围的有{eligible}。按预先约定的次序，阶段四采用<b>{NAMES[chosen]}</b>。'
      f'这一选择在读取2025年评分前已写入选择记录；之后的保留期检出率为{percent(test["rate"])}，用于报告时间迁移后的表现。')
    a.listing("代码4　在保留期评分前保存验证决策","complaints_analyzer/phase3.py",
              "decision = select_model(", "lock_digest = digest(")
    specific={
        "seasonal":"同比只需当月与去年同月两项计数，复核人员可以直接重算。上年某月基数偏低、产品改名或出现长期趋势时，仅凭同比名次可能高估短期变化。",
        "mad":"滚动MAD能同时给出当月计数、历史中位数和波动尺度，复核人员可从三项数字重算得分。持续增长会逐步抬高历史基线，相邻月份也可能反复入选。",
        "iforest":"孤立森林可利用三个时期参照的组合；入选原因可结合三个相对变化量解释。其异常分还受开发期样本和随机切分影响，业务复核比直接比较两项计数更费时。",
    }
    p(specific[chosen]+"阶段四的原型将显示原标签、收件月份、计数、历史参照、排名和最近相邻入选月。对缺少历史、标签断点或非完整月保留人工核查状态。"
      "漏掉温和增长可能延后调查；候选重复则占用有限名额。我们会分别记录这些代价，并在新的时间段检验是否需要调整方法。")
    p("保留期的25%档中，滚动MAD与同比法分别检出96次和93次，相差3次。因此，我们把滚动MAD作为下一阶段的起点，同时继续保留同比作参照。6个月窗口在验证期比12个月多检出23次，这为后续研究提出了一个具体问题：较短窗口能否在另一段尚未使用的时间里保持优势？")
    p("复现实验时先运行 "+a.link("scripts/run_phase3.py","阶段三入口")+"，该入口先做自动化测试，再执行统一比较。"
      f'数据划分和种子见{a.link("configs/phase3.json","参数配置")}，实验结果见'
      f'<link href="{a.repo}/tree/phase-3-submission/evidence_phase3" color="#24546B">提交标签中的结果目录</link>。')


def write_contributions(a,summary,decision,metrics,prior):
    p,h,t=a.text,a.head,a.table
    model=decision["selected"]
    best=NAMES[model]
    sv=summary["validation",model,.25]
    st=summary["test",model,.25]
    log=(a.e/"run_log.txt").read_text(encoding="utf-8-sig")
    run=re.search(r'Ran (\d+) tests in ([\d.]+)s',log)
    if not run or "PHASE 3 COMPLETE" not in log:
        raise ValueError("No complete successful test and experiment log")
    execution="本机PyCharm" if "PYCHARM_HOSTED=1" in log else "本机Python"
    ntests=run[1]
    p(f'此次{execution}运行日志记录了{ntests}项自动化测试，通过耗时{run[2]}秒。测试覆盖改动未来数值能否影响过去评分、同比遇到零分母、隔离树叶节点的路径修正、'
      '单点注入后滚动历史是否更新，以及选择程序是否只接受验证段数据。实验利用逐点评分缓存节省重复计算，并以清除缓存后结果一致的检查约束这一优化。')
    h("6　成员分工与大模型协作")
    p("阶段二修订时，我们根据老师提出的“产品月怎么构建的？”重写了研究单位说明，并加入构建实例与标签覆盖图。进入阶段三，我们沿用两图和核验过的计数，在同一份报告中扩展模型比较、失败案例和选择依据。表6说明各自承担的问题与可复核产物；程序实现、软件操作和自动化核验由AI辅助。")
    t("表6　成员分工与成果的核对方式",["成员","我负责解决的问题","对应成果与核对方式"],[
      ["孙永滔","怎样沿用原题、约束比较条件并验收？","提出继续在同一篇论文上修改，确认三个方法和阶段三实施顺序。核验对象是冻结参数、统一入口、测试和选择记录。"],
      ["孙永滔","按什么依据建议下一阶段采用一种方法？","承接研究方案和技术验收职责。对应表3的主指标、表4的窗口对照与第5节中对解释难度和复核成本的权衡。"],
      ["束琪遇","改模型后，起点、月份和名额是否仍可比？","沿用字段与样本复核职责。对应图1–2、整月边界、三种方法共享的位置、以及不同区段相同的复核比例。"],
      ["束琪遇","为什么同一个产品月在三份名单的位置不同？","对应车辆贷款配对案例、债务催收逐月名单和模型分歧记录。复核时需同时查看原始计数、参照、名次与选入资格。"]],[.64,1.51,2.85])
    p("我们在阶段二追问过“怎样检查AI写的代码有没有偷用未来数据”，也关注“某一产品多个月份重复入选怎样解释”。前者在本阶段转化为改动未来值的回归测试，后者直接形成图4。"
      f'阶段二的15组原始提示词及当时回应保存在<link href="{a.repo}/blob/910b4e4b19656ea8d703f136b4a6808d55b2c79c/docs/phase2_prompts.json" color="#24546B">固定版本协作记录</link>。')
    p("本阶段的实际对话从“还记得阶段三的内容吗，现在到交阶段三的时间了”开始，我们用“按你的方法来”确认比较方案。表7中的具体提问按我们的表达习惯和本次实际工作整理。第三列记录AI针对每个问题实际执行的操作及核验结果。")
    p("以检查试验明细为例，我们关心多跑几种方法后，数量变多是否意味着证据也变多。AI按注入位置核对两个区段各800次模拟：三种主方法分别对同一组改动评分，另有800条来自验证期短窗口对照，合计5,600条方法评分记录。随后将12个月MAD的验证结果逐条与阶段二保存的800条明细核对，结果一致。")
    prompts=[
      ["1","老师上次问‘产品月怎么构建的’，这次能不能从946条原始投诉讲到一行月表？再换模型时，月份和计数会不会跟着换？","AI沿用已核验的624行面板。图1把2024年6月车辆贷款或租赁的946条记录对应到一格，配置中保存面板指纹，三种方法读取同一份输入。"],
      ["2","验证期两年，测试期一年。如果两个阶段都挑20个，后面是不是更容易入选？你把名额和分母一块儿写出来。","AI将验证名额设为20/144、测试名额设为10/72。位置种子和四档增长在三种方法之间配对，使每次比较面对相同的一格变化。"],
      ["3","同比看去年的这个月，滚动方法看哪几个月？孤立森林判断一条记录少见，怎么保证筛出来的是我们想查的增长？","AI把三个参照写进实现。同比取12个月前计数，森林使用近期中位数、上月、去年同月三个相对变化特征，并对超过近期中位数的计数保留异常分。"],
      ["4","如果先看了2025年再改规则，总能找到一个分数高的。你能不能先固定选型标准，再告诉我测试结果？",f'AI先按验证期25%增长检出率和3个百分点容差选出{best}，把输入指纹与选择写入决策文件，然后才评估保留期；测试后再次校验决策文件。'],
      ["5","还拿车辆贷款的946条举例。只给这一个月多加四分之一，三份名单为什么不一定都往前排？你把名次列给我。","AI从同一个产品月起点构造0%、25%、50%三个情形，重排验证期名单。表5保留三个方法的完整名次，正文给出同比与滚动中位数的参照。"],
      ["6","债务催收原来连着半年都占名额。换了方法，这些月还会不会一起进？能不能画出来，让我直接看得到？","AI逐月提取真实数据的入选标记，图4对齐三种方法的24个月。深色格表示该月进入全产品前20，只反映线索集中度。"],
      ["7","窗口从12个月改成6个月，别的条件先别动。你先在我的PyCharm里测，别跑完就说没问题：我能查哪些结果？",f'AI设置只改变MAD窗口的验证期对照。{execution}日志保留{ntests}项测试及实验退出状态；表4可与同位置、同增幅的汇总文件逐项对照。'],
      ["8","最后别只告诉我哪个好。给我看谁漏掉了轻微增长、一个名单要查多少条。按先测、再固定仓库、最后根据数据写报告的顺序来。",f'AI把验证和测试结果分别列在表3。{best}在保留期25%档检出{st["hits"]}/200次，其余{200-int(st["hits"])}次未入选；图表由结果文件生成，并提供固定源码位置。']]
    t("表7　按本次工作整理的提示词与AI行动",["编号","我们给AI的提示词（整理）","AI给出的建议或采取的行动"],prompts,[.35,2.35,2.3])
    h("7　结论与阶段四计划")
    p(f'在六类金融产品和固定复核预算下，{best}按预先设定的验证规则进入阶段四，对25%单点增长在验证期检出{sv["hits"]}/200次、保留期检出{st["hits"]}/200次。'
      '六类样本、单点注入和有限时间段决定了这些数字的适用范围。公开投诉缺少未投诉者、客户规模及真实事件标签；报告中的排名适合提示进一步查看的月份，不能由此认定企业责任或消费者风险。')
    p("下一阶段，孙永滔负责把冻结评分规则与名单导出接入应用；束琪遇负责核对输入字段、缺失提示和候选解释。我们将用正常计数、缺月、改名标签和连续入选四类情形验收，并比较按月呈现与合并相邻线索对复核名额的影响。")


def write_references(a):
    a.story.append(PageBreak())
    a.head("参考文献")
    for ref in [
        '[1] Consumer Financial Protection Bureau. Consumer Complaint Database and How We Share Complaint Data [DB/OL]. '
        '<link href="https://www.consumerfinance.gov/data-research/consumer-complaints/" color="#24546B">数据库</link>；'
        '<link href="https://www.consumerfinance.gov/complaint/data-use/" color="#24546B">发布口径</link>. 访问日期：2026-11-08.',
        '[2] Dou Y, Roh Y. Public Disclosure and Consumer Financial Protection. Journal of Financial and Quantitative Analysis, 2024, 59(5), 2164–2198. '
        '<link href="https://doi.org/10.1017/S0022109023000613" color="#24546B">DOI 10.1017/S0022109023000613</link>.',
        '[3] Liu F T, Ting K M, Zhou Z H. Isolation Forest. Eighth IEEE International Conference on Data Mining, 2008, 413–422. '
        '<link href="https://doi.org/10.1109/ICDM.2008.17" color="#24546B">DOI 10.1109/ICDM.2008.17</link>.',
    ]:
        a.text(ref,a.note)
    a.head("修订说明")
    a.text("针对报告二的批阅意见，第2节保留并前置产品月构建过程、946条投诉的对应实例和标签覆盖图。报告三在这份面板上补入三种方法的建模假设、统一比较、窗口敏感性、模型分歧与阶段四选型（第3–5节），并在第6节记录本阶段的大模型协作过程。",a.note)


if __name__=="__main__":
    args=options()
    article=Article(args)
    write_article(article,args)
    print(article.finish(args.student_ids))
