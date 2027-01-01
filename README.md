# 金融产品月度投诉量的异常增长识别研究

## 阶段五 · 孙永滔个人报告与复核工具

[个人报告 PDF](docs/phase5_report/85263225孙永滔_phase5_report.pdf) · [可编辑稿与配图](docs/phase5_report/报告5_可编辑稿.md)

本报告基于前四阶段的共同项目成果，回顾产品月构建、模型选择、系统验收与补数交接。阶段五检验同一产品的历史同时漏掉两个月时，第一次收到的提示能否列全缺口，以及先补哪一行可以恢复评分。

- [正式提交](https://github.com/Syt142/financial-complaints-analysis/tree/phase-5-submission) · [实验设计与逐案复现](docs/phase5_study.md) · [审计、漂移与恢复](docs/phase5_operations.md) · [单月补录复算明细](docs/phase5_report/single_repair.csv) · [界面原图](evidence_phase5/impact.png)
- [原始聚合面板](evidence_phase2/panel.csv) · [逐案结果](evidence_phase5/cases.csv) · [比较汇总](evidence_phase5/comparison.csv) · [21项审计](evidence_phase5/audit.csv) · [逐季回放](evidence_phase5/monitor.csv) · [正式运行日志](evidence_phase5/run_log.txt)

使用 Python 3.10 或以上版本。主体只需标准库。PyCharm 打开整个项目，选“阶段五：启动投诉复核台”或“阶段五：受控实验与审计”。也可在项目根目录执行以下命令。

```text
python -m complaints_analyzer.phase4_server
```

选择“同一产品双缺月”，切换“缺口分析”，查看2022年5月和9月如何同时影响次年第一季度。先核对三张下载表，再上传完整面板复算。关闭开关可查看原有首个原因。结束服务用 Ctrl+C。下列命令分别核验提交记录、重新运行完整实验、检查新记录。

```text
python scripts/verify_phase5.py
python scripts/run_phase5.py
python scripts/verify_phase5.py results/phase5
```

两种条件使用同一份输入。792个季度双缺月案例中，旧提示找全252个，扩展与直接核对月历均找全792个。程序能给出补录前后的评分资格，不能据此推算实际节省的人工时间。

[同机复跑与耗时比较](docs/phase5_acceptance/README.md)列出两轮开关对照的原始数据与计算方法。两轮的逐案结果相同，耗时有波动。报告第 5.3 节同时保留两次测量。

### 单月补录复算

在 PyCharm 选择“阶段五：单月补录复算”，或运行 `python scripts/phase5_single_repair.py`。该脚本仅需标准库，读取原始逐案数据，校验文件摘要并复算图3。输出为 `results/phase5_supplement/single_repair.csv`，与原实验记录分开。已提交的相同明细见 [single_repair.csv](docs/phase5_report/single_repair.csv)。

每例分别补回较早、较晚的原始行。1,584种操作留下144份不同的单缺月输入，相同输入复用一次评分结果。脚本逐例核对恢复的目标集合、系统提示和独立月历推导。仅在本次每个待查目标有一或两处缺口的设计下，单项阻塞数等于待查目标数的两倍减去关联数。

按仅补较晚月时能恢复的目标数分组，540例恢复0项、132例恢复1项、120例恢复2项。补较早月均不能提前恢复。合计372项次都落在旧提示已列全的252例里，不能算作相对旧提示多恢复的项次。补算未用于重新选择模型，也未修改原始实验和耗时记录。

### 第 3 节与第 4 节的独立核对

以下两条命令只用 Python 标准库。默认输出位于 `results/phase5_supplement/`，不覆盖原始实验。

```text
python scripts/phase5_rank_check.py
python scripts/phase5_window_proof.py
```

- [入选成员与名次核对](docs/phase5_report/rank_check.csv)按有理数重算了 72 轮误填零，并用月份和产品原名处理同分。前 20 名成员未变而得分改变的 40 轮中，19 轮内部次序改变，21 轮次序未变。第 3.1 节的例子对应 `Checking or savings account`、缺月 `2022-01`，该产品 2023 年 1 月由第 2 降至第 4。
- [首次列全推导与实测对照](docs/phase5_report/window_proof.csv)中，H 表示从 1 月起复核的月数，历史窗口固定为 12 个月。仅删除上年两月 i < j 且其余记录完整时，原提示在 1 月报 i，到第 i+1 月才报 j。故仅当 i < H 时能列全。每个产品每年列全的组合数为 `N(H) = 66 - (13-H)(12-H)/2`。脚本用逐月日历枚举核对 H 为 1 至 12 的恒等式，只有 1、3、6、12 个月四档有系统实测，共 3,168 例，逐案无差异。季度 792 例还逐一核对了单补可恢复的目标集合与原提示的列全集合关系。

### 复现论文排版（可选）

运行实验和阅读现有 PDF 均无需安装排版工具。重新生成论文时，请在有宋体、黑体和 Consolas 的 Windows 环境中执行以下命令。脚本从源码提取两个片段，输出六页 PDF、Markdown 稿、配图及三份补算表。

```text
python -m pip install -r requirements-phase5-report.txt
python scripts/build_phase5_report.py --output-dir results/phase5_report
```

脚本在排版前核对交叉表与全部 624 个产品月。请按上方命令正常运行，保留 Python 断言。以下三处可从原始记录复查。

| 报告位置 | 核对方法 |
| --- | --- |
| 表 2 与第 3.1 节 | [注入明细](evidence_phase3/trials.csv)按种子和试验编号配对，再按产品与月份去重。用[独立复算表](evidence_phase4/independent_scores.csv)的精确分数重排名次。浮点得分用相对与绝对容差各 `1e-12` 比较。 |
| 表 4 与图 3 | [逐案记录](evidence_phase5/cases.csv)筛选双缺月、跨度三个月，按产品和年份分为 12 组。分别核对首次列全、首次补后待查和单补恢复，三者分母不同。 |
| 图 5 和中断实验 | [季度回放](evidence_phase5/monitor.csv)中的 `replay` 是图 5 的序列。`interruption` 单独演练缺行和恢复。第三季输入恢复完整，连续计数重新开始，第四季才触发复评。 |

六张表和五幅图在 PDF 中均可选取文字。图 2 按实际案例的依赖关系绘制，原界面见上方链接。原方案与实测链接分别固定到 `7f72ff8` 和 `8eb6177`。完整手稿、补算脚本和明细位于 `phase-5-submission`。若仅编辑 Markdown 稿，重新运行排版脚本不会读取这些改动。要复现修订后的版面，请同步修改脚本内的对应段落。

## 阶段四 · 投诉复核台

[阶段四论文（PDF）](docs/phase4_report/85263225孙永滔_85263224束琪遇_phase4_report.pdf) · [可编辑稿与配图](docs/phase4_report/报告4_可编辑稿.md) · [阶段四正式提交](https://github.com/Syt142/financial-complaints-analysis/tree/phase-4-submission)

正式标签同时包含系统、实测记录和报告。论文另标出代码与实验记录的固定提交，方便直接核查。两期评分与名单均对照[修订前的冻结结果](evidence_phase4/baseline)核查。[规模实验方案](configs/phase4_scale.json)在测量前确定。

使用 Python 3.10 或以上版本。在 PyCharm 打开整个项目，选中 **阶段四：启动投诉复核台**，点击运行，浏览器会打开本机页面。也可以在项目根目录运行下列命令。应用和系统评估只使用标准库，压缩包内含演示所需的聚合数据。

```text
python -m complaints_analyzer.phase4_server
```

1. 默认载入 2023–2024 年验证期，首行是 2024 年 4 月债务催收。点击“连续归组”，从 4 月切到 2 月，查看 8,772 条的计算依据。导出保留 20 行月度明细。
2. 选择“历史零波动”，查看 100 增至 130 的得分。把 [normal.csv](data/phase4/normal.csv) 另存一份，把末行改成 137，导入后应得到 37 分。上传沿用当前起止月与名额，本例均用 2024-01，名额 1。
3. 选择“入选与待查并存”。去掉车辆贷款或租赁在 2022 年 2 月的一行后，142 个产品月可评分，仍有 20 条入选，另有 2 条待查。下载主名单及待核查表，检查两表的输入指纹、区间、名额和模型版本。补回该行的 741 条后重新导入，或直接上传[完整面板](evidence_phase2/panel.csv)。核对恢复的 144 个评分和原名单，待查应归零。
4. 选择“产品月重复”查看错误行。用[重复样例](data/phase4/duplicate.csv)的副本上传，确认两项导出均停用，删除副本末行后以同名文件重传，核对下载分数 30。
5. 选“整类产品缺失”，对同一份 [omitted.csv](data/phase4/omitted.csv) 分别用“参考六类”和“无清单”复核。应分别显示 24 和 0 条待查，两个结果均选出相同的 20 条。只有预先知道要收哪六类，才能指出漏传了车辆贷款。按 Ctrl+C 或 PyCharm 停止按钮关闭服务。

旧表没有 `complete` 整列时会提示“完整性未声明”，请核实月结状态后再使用。若有该列，每行只能填 0 或 1，空白会报错。[产品覆盖与月度完整性对照](docs/phase4_coverage.md)可核对这两个问题的区别。

**阶段四：系统测试与评估** 对应以下一键入口。它依次运行全项目 83 项回归测试（阶段四 39 项）、18 个 HTTP 场景、两期各 30 轮计时、72 个缺月对照、独立复算、整类缺失与完整性对照及分规模实验。成功结果写入 `results/phase4/`。实测时间随设备和系统负载变化。浏览器走查单独运行，不与上述测试累加。

```text
python scripts/run_phase4.py
python scripts/verify_phase4.py results/phase4
```

直接核查提交版记录可用 `python scripts/verify_phase4.py`，会从逐轮记录重算分位数，并核对 5 份冻结结果、缺月对照、整类缺失、完整性声明、交接清单和配置指纹。命令不会启动新实验。

[接口、边界和复现说明](docs/phase4_protocol.md) · [运行日志](evidence_phase4/run_log.txt) · [逐项验收](evidence_phase4/tasks.csv) · [缺月对照](evidence_phase4/gaps.csv) · [运行配置](configs/phase4.json)

[独立复算方法](docs/phase4_independent.md) · [交叉统计](evidence_phase4/gap_cross.csv) · [逐项对照](evidence_phase4/artifact_tasks.csv) · [规模实验方案](configs/phase4_scale.json) · [规模结果](evidence_phase4/scale.csv) · [浏览器记录](evidence_phase4/browser.json)

可选的 18 项浏览器走查需 Node.js、可加载的 Playwright 和 Edge，执行 `python scripts/run_phase4_browser.py`。重建论文可在装有 `requirements-report.txt` 依赖的 Windows Python 环境执行 `python scripts/build_phase4_report.py --output-dir results/phase4_paper`。默认读取已入库的实测记录和浏览器截图，使用 Windows 字体 SimSun、SimHei 和 Consolas。

## 阶段三 · 三种方法的比较与模型选择

阅读[阶段三报告（PDF）](docs/phase3_report/85263225孙永滔_85263224束琪遇_phase3_report.pdf)。[可编辑稿](docs/phase3_report/报告3_可编辑稿.md)含四幅配图，[表 4 配对统计](docs/phase3_report/表4_配对命中统计.csv)列出同一次模拟中各方法的命中与漏选次数。

用 PyCharm 打开本项目，选择共享运行配置 **阶段三：测试与模型比较**。在终端使用以下等价入口，均从项目根目录运行，Python 3.10 及以上即可。

```text
python scripts/run_phase3.py
python scripts/audit_phase3.py --dir results/phase3
```

程序先跑全部测试，再读取已核验的624行产品月面板。三种方法使用相同的候选和注入位置。程序先把验证期选型写入 `decision.json`，然后评估2025年保留期。新运行的控制台记录、逐次明细、原始名单、分组结果和计时在 `results/phase3/`。阶段三提交时的结果位于 [evidence_phase3](evidence_phase3)，可以运行 `python scripts/audit_phase3.py --dir evidence_phase3` 逐项核对。算法与测试只依赖标准库。

实验规则见[阶段三方案](docs/phase3_protocol.md)。`phase-3-submission` 标签用于定位报告引用的冻结实验代码和结果。

三种主方法在+25%模拟增长下的验证期/保留期命中数分别为：12个月滚动MAD为94/96，上年同月为37/93，孤立森林为60/63，每个数字的分母均为200次。验证期选出的12个月滚动MAD进入下一阶段。6个月MAD在验证期命中117次，作为单独的窗口敏感性对照。结果记录了人工注入的增长在同一复核预算下能否进入名单，真实候选需另外核查。

需要重建报告与四张矢量图时，另用装有 `requirements-report.txt` 依赖的 Python 执行以下命令。可用 `--student-ids` 指定两个署名学号，或用 `--font-regular`、`--font-bold` 指定本机可用的中文字体文件。

```text
python scripts/phase3_report/build_report.py --output-dir results/phase3_paper
```

## 阶段二：直接运行，不需要8GB原文件

在项目根目录，Python 3.10及以上：

```text
python scripts/run_phase2.py
python scripts/verify_evidence.py evidence_phase2
```

统一入口依次执行手算例、全部32项测试、历史9项哈希和真实聚合基线；失败立即停止。结果在`results/phase2/`，已保存的本次输出在`evidence_phase2/`，其7项产物哈希可单独核验。核心无第三方依赖。

PyCharm打开本项目后，选择已共享的 **阶段二：样例、测试与基线** 运行项。若未显示，打开`scripts/run_phase2.py`并运行，解释器用本项目`.venv`，工作目录用项目根目录。其他电脑无需沿用本机解释器路径。不要直接运行`phase2.py`文件；独立基线也可用`python -m complaints_analyzer.phase2`。

数据字典见`docs/phase2_data_card.md`；时间划分、分数、预算及模拟含义见`docs/phase2_protocol.md`。主实验为六类原标签，624个产品月，验证144个，保留测试不评分。无真实异常标签，模拟检出率不是真实准确率。完整15条提示词与AI实际行动在`docs/phase2_prompts.json`及论文正文第4节表6。

报告重建：安装`requirements-report.txt`后，`python scripts/build_phase2_report.py --output-dir reports`。默认Windows中文字体，可用`--font-regular`与`--font-bold`指定其他字体。生成6页正文、参考文献页、可编辑Markdown及图1 SVG。源码片段自动来自实际实现。

生成本地提交版时，可用 `--student-ids <孙永滔学号> <束琪遇学号>` 设置首页署名。PDF 代码清单的函数名链接到对应提交的源码行。

本次AI操作PyCharm的解释器为Python3.14.5；不是成员自行运行的日志。两位成员职责和可核实参与范围在正文第4节表5；AI协作说明不代替个人实际操作记录。

以下保留阶段一使用及历史证据说明：

阶段一原型。输入老师提供的约 8.93 GB CSV，逐条处理逻辑记录，输出聚合统计、质量诊断、统计口径和校验结果。未训练 AI 模型，不作因果推断，不预测消费者赔付。数据文件不随仓库或压缩包分发。

## 仓库与阶段一提交版本

仓库地址：[Syt142/financial-complaints-analysis](https://github.com/Syt142/financial-complaints-analysis)。仓库于 2026-10-13 以私有方式创建，2026-10-18 按团队要求改为公开，教师可直接查看和克隆，无需协作者邀请。

阶段一正式代码版本使用 [`phase-1-submission` 标签](https://github.com/Syt142/financial-complaints-analysis/tree/phase-1-submission)。本次提交前补齐团队信息并同步标签，原版本另行保留。报告引用本版标签及其对应的提交号；提交后冻结该版本，后续开发继续在 `main` 上进行。

教师可直接执行：

```powershell
git clone https://github.com/Syt142/financial-complaints-analysis.git
cd financial-complaints-analysis
git checkout phase-1-submission
python scripts/verify_evidence.py
python -m unittest discover -s tests -v
python -m complaints_analyzer data/synthetic_complaints.csv --outdir results/demo
```

检出标签用于复现，不用于日常开发。在 PyCharm 继续修改项目时，先确认当前分支为 `main`；检查变更后通过 Git 菜单的“提交”和“推送”保存并上传，Windows 默认快捷键分别为 `Ctrl+K`、`Ctrl+Shift+K`。提交前检查文件清单，避免添加原始数据、本机环境或运行结果。

## 环境

- Python 3.10 或以上；已在 Windows 与 Python 3.12.14 实测。
- 核心程序、示例和自动测试仅使用 Python 标准库，无需 pandas 或显卡。
- `requirements.txt` 说明可选的报告生成依赖；生成 PDF 才需要 reportlab 4.4.9。
- 在解压后的项目根目录执行以下命令。将 `python` 换成你机器的 Python 可执行文件路径即可。

## 最短复现路径

```powershell
python scripts/verify_evidence.py
python -m unittest discover -s tests -v
python scripts/make_demo.py
python -m complaints_analyzer data/synthetic_complaints.csv --outdir results/demo
```

合成示例应有 12 条记录、9 条及时回应、6 条有文本、3 条金钱救济。示例文本明确写着 SYNTHETIC，不能用作真实实验数据。

证据校验预期输出 `Evidence SHA-256: 9/9 passed`；缺失、改动或清单错误均以非零退出码结束。`.gitattributes` 对 `evidence/**` 禁用 Git 换行转换，保留历史原始字节。该检查验证随包文件与清单一致，不能替代重扫原始数据或认证历史执行者。历史运行未直接记录 Git 提交号，不能把本次提交号倒填为当时的执行版本；具体批次及修复说明见 [核验与复现记录](docs/verification_records.md)。

## 分析老师的真实文件

```powershell
python -m complaints_analyzer "E:/QQ/complaints.csv/complaints.csv" --outdir results/full --batch-size 500000
```

第一次调试可增加 `--limit 10000`。输出中的 `run.complete_file=false` 会明确说明该次不是全量。`--batch-size` 只控制进度输出间隔，不代表将整批记录载入内存。文件必须按 UTF-8/UTF-8 BOM 编码；格式错误时停止并说明位置，不静默跳行。

预期字段为老师文件中的 16 列。允许列重新排序和新增列，缺少必需列、重复列名、行字段数不匹配或引号损坏均报错。程序将源文件以只读方式打开，输出目标不能覆盖输入。

## 输出

| 文件 | 内容 |
| --- | --- |
| `analysis.md` | 可阅读的自动分析报告与统计口径 |
| `summary.json` | 完整聚合值、缺失、指标分子分母、运行环境、校验 |
| `frequencies.csv` | 年/月、产品、问题、公司、地区、渠道和回应频数 |
| `cross_tables.csv` | 年×产品、月×产品、年×回应、年×文本等交叉计数 |
| `quality.csv` | 各字段空值和日期、ID质量诊断 |
| `manifest.json` | 上述产物的 SHA-256，便于检查文件是否改变 |

原始叙述不进入输出。默认输出目录放入 `.gitignore`，避免意外提交大文件。`evidence/` 中是本次真实运行的选定证据，`data/` 中仅有合成样本。

原始投诉数据不上传到任何 Git 仓库，无论仓库是公开还是私有；也不提交 `.venv/` 和 `.idea/` 等本机环境与 IDE 工作区配置。老师可先运行随包的合成样例，进行全量复现时再指定其持有的原始 CSV 路径。

可选的独立复算（需要 `requirements-reference.txt` 中的 pandas/numpy）及报告重建：

```powershell
python -m pip install -r requirements-reference.txt
python scripts/reference_pandas.py "PATH_TO_COMPLAINTS.csv" --outdir results/reference
python -m pip install -r requirements-report.txt
python scripts/build_report.py --output-dir reports
```

报告生成脚本默认使用Windows宋体/黑体；其他系统通过`--font-regular`和`--font-bold`提供可用中文TTF/TTC字体。原始参考脚本执行完整预分析，与标准库主程序的实现独立。`verify_reference.py`使用随包保存的控制值进行快速比对。

## 核心模块

- `complaints_analyzer/core.py`：严格 CSV 读取、UTC日期转换、计数、精确数值ID位图查重、对账、结果导出。
- `complaints_analyzer/reporting.py`：把聚合结果转换为 Markdown。
- `complaints_analyzer/__main__.py`：CLI参数、输入保护、错误出口。
- `tests/test_analyzer.py`：20项单元和端到端测试。
- `scripts/make_demo.py`：可重复生成合成输入。
- `scripts/verify_reference.py`：将当前结果与独立 pandas 预分析的控制值对照。
- `scripts/verify_evidence.py`：逐项核验 `evidence/manifest.json` 保存的 SHA-256。

## 关键口径

1. 统计单位为投诉记录，不能视为独立消费者。
2. 空值是精确的空字符串，`NA`、`0` 和空白字符保持原值。
3. 及时回应率分母只含 Yes/No；分母为零输出 null，不输出虚假的0%。
4. 文本覆盖率是非空叙述/全部记录，不能解释成消费者是否写过文本。
5. 转交间隔是 UTC 收件日至转交日的日历日差，不是企业处理时间。
6. 同时保留“精确时间戳倒置”和“日历日期倒置”两个计数。
7. 产品、问题和公司保持原始标签。历史类别、别名和 Pending Company Match 不擅自合并。
8. ID缺失与重复单独计数，不直接删行。数值ID的前导零被规范化；`001` 与 `1` 算同一编号。
9. 位图按每 2^20 个编号分块，每块128 KiB。默认最多1024块，超过则明确报错；不能把精确查重悄悄改为近似。
10. 读取前后检查文件大小和修改时间；强内容指纹另存于 `evidence/source_fingerprint.json`。它不是源文件合法性认证。

## 性能和限制

内存不保存所有记录。主要占用为当前 CSV 字段、分类/交叉表的不同键及ID位块；分类基数过高仍会增加内存，不能声称对任何输入都是常数空间。单个字段默认上限1000万字符。输出构造、排序和JSON序列化还会使用额外内存。本次 `peak_process_memory_bytes` 在扫描结束测量，包含此前进程峰值，不包括随后导出阶段。

真实输入全量运行的时间和内存见 `evidence/full_run.json`。当前验证主要面向这份文件和合成边界输入，不代表所有编码、CSV方言和恶意输入都已验证。

## 阶段一提出的后续设想（历史记录）

以下是当时的设想。实际阶段五聚焦缺月解释，比较范围和结果见本文开头。

阶段二：完善数据字典、历史分类断点、完整月份范围和评估设计。阶段三：在清洗后的月度聚合上比较规则基线、可解释统计方法与Isolation Forest等AI方法，标记需要人工复核的异常线索。阶段四：集成加载、分析、检测、报告与异常输入处理。阶段五：受控比较加入文本覆盖及分类变更提示前后，分析误报与样本选择偏差。

异常检测是待教师批准的后续路线，阶段一未实现；异常不代表违法、欺诈或消费者受到损害。不存在真实异常标签时，注入异常实验只能检验对指定扰动的识别能力，不能当成真实世界准确率。

## 归属与AI辅助披露

团队成员：**孙永滔、束琪遇**。分工更新于 2026-10-18。

| 成员 | 责任安排 |
| --- | --- |
| 孙永滔 | 负责问题与范围、技术方案、程序开发与测试验收、结果解释及报告定稿；负责后续建模、系统集成和评估。 |
| 束琪遇 | 负责数据口径与聚合结果复核、资料整理、测试用例补充、报告校对；后续负责数据复核、方法比较结果核对与系统测试。 |

本代码、报告初稿和测试由 Codex AI 助手辅助生成；初始全量分析、后续全量复算及相应核验由助手工具执行。孙永滔负责对话中的需求确认，并于 2026-10-13 在 PyCharm 中使用项目 `.venv` 的 Python 解释器运行 `python -m unittest discover -s tests -v`。其提供的控制台日志显示：20 项测试全部通过，耗时 0.446 秒，进程退出代码为 0。这条记录确认了孙永滔的测试复现，不代表其已亲自完成全量分析或独立编写全部代码。上表列明的是职责安排，完成情况按实际记录补充。

分工及证据边界见 [团队分工与贡献记录](docs/team_contributions.md)；不同批次的运行记录见 [核验与复现记录](docs/verification_records.md)。后续按实际提交、日志与复核记录补充贡献，不把助手工具执行记为成员亲自执行。

外部数据：老师提供的 CFPB 风格投诉数据；定义参考 CFPB 官方页面。未复制第三方项目代码；核心调用 Python 标准库。原始数据的取得范围、版本及使用许可需由团队依据老师说明补充。无论仓库是否公开，仅提交代码、合成样本、说明与聚合证据，不上传原始投诉文件。
