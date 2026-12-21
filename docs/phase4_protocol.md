# 阶段四复核台的接口与评估

## 输入和输出

服务只绑定 127.0.0.1。默认随机选取空闲端口，终端会打印地址。手动指定端口可运行 `python -m complaints_analyzer.phase4_server --no-browser --port 8765`。示例 GET 路径为 `/samples/panel.csv` 和 `/samples/normal.csv`。上传只使用聚合表，程序在内存中计算，操作日志只记录接口、状态码和耗时。导出文件由用户保存在本机。

| 字段 | 规则 |
| --- | --- |
| month | YYYY-MM。每个原始产品名与月份只能成对出现一次。 |
| product | 1–120 个可见字符，保留标签原文。逗号用 CSV 引号包住。首尾不能有空格，不接受以 =、+、-、@ 开头的名称。 |
| count | 0 至 999999999 的整数。确认为零时填 0，缺失时核查原表。 |
| complete | 可选。未完结填 0，完整填 1。缺少整列时沿用旧表算法，在界面和两类导出的每条记录上标明“完整性未声明”。列存在时，空白或其他值按行号拒绝。 |
| split | 旧面板的时期标记，例如 validation、test。保留该列以兼容已有文件，程序不依据其内容过滤，目标月由起止月确定，区间之前的历史仍可参与计算。 |

文件用 UTF-8，可带 BOM。上限为 2 MiB、50,000 行数据、100 类产品。起始月最早 1901-01，一次可复核 1–36 个月，名额 1–100。上传文件时沿用当前参数。所选区间的每个月与文件中每个产品配对，包括所选月全无记录的情形。每个评分均需同一标签连续 12 个完整历史月。

三个 POST 接口共用查询参数 `?start=2023-01&end=2024-12&budget=20`，请求体是原始 CSV 字节，Content-Type 为 text/csv。用终端可复查默认面板。

```text
curl.exe -H "Content-Type: text/csv" --data-binary "@evidence_phase2/panel.csv" "http://127.0.0.1:8765/api/analyze?start=2023-01&end=2024-12&budget=20"
```

- `/api/analyze` 成功返回 HTTP 200 和 JSON。rows 含计数、12 月历史、中位数、MAD、实际尺度、分数、排名、入选标志和组号。skipped 列出暂缓的产品月与原因。summary 报告计数，input_sha256 用于核对原始输入字节。
- `/api/export` 使用同一输入重新计算，输出带 BOM 的 CSV。每条入选记录保留原标签、月份、分数、参照起止月和组号。无入选行时接口只给表头，界面禁用该项导出。
- `/api/pending` 也重算同一输入。只包含暂缓项，每行列出产品、目标月、首个阻塞原因代码与说明。补正后仍应检查是否有其他缺口。无待查行时接口只给表头，界面不提供该下载。
- 无效文件或参数返回 HTTP 400 和 error 消息。历史不全的单元进入待核查队列，其余单元正常排序。新标签独立积累历史。区间内只选正分，平分依次按月份和原标签排序。先排名，再按原标签合并相邻入选月份，归组不补位。组号仅在一次请求内有效。

## 清单与批次核对

三个接口都支持查询参数 `expected`，值为经过 URL 编码的 JSON 字符串数组。示例 `["Mortgage","Debt collection"]`。可传 1–100 个不重复的产品原名，使用相同的字段约束。界面要求编码后全部查询参数不超过 60,000 个字符。使用“参考六类”时按冻结面板的产品原名核对，实际接收新表时应先向上游确认清单。未传清单时只处理已出现的产品。

分析结果的 `completeness` 为 declared 或 undeclared，表示是否有标记列。产品范围另见 `coverage` 的 expected、observed、missing、unexpected 和 status。status 分别以 unchecked、matched、mismatch 表示未核对、相符和不符。缺失的预期产品按复核月份逐条待查，额外产品照常评分并提示。两种 CSV 非空时每行都写入声明及覆盖状态、中文说明、缺失和额外产品数组。空表仅有表头，页面禁用空表下载。

## 缺月后的交接

两张表的每一行都带有 input_sha256、review_start、review_end、budget、model_version、scored、selected 和 skipped。input_sha256 只识别输入字节。另以 scope_sha256 核对输入、起止月、名额、模型标识与排序后的预期清单。指纹相同仍需确认上游清单和月结状态。分析者核对 selected 与主表行数。skipped 大于零时还需随附等量待查行，接手者核对两表批次和数量，再请数据提供者核实源月。补正后以原区间和名额重新分析，逐项核对待查状态和名单变化，另存新版本并标明替代关系。系统不持久保存原始上传或自动分派任务，双方仍需确认交接。

在 [混合样例](../data/phase4/mixed.csv) 中，选择 2023-01 至 2024-12 和 20 个名额。比较[主名单](../evidence_phase4/mixed_selected.csv)、[待核查表](../evidence_phase4/mixed_pending.csv)与[补正名单](../evidence_phase4/corrected_selected.csv)。重点看车辆贷款 2023 年 1 月与 2 月、汇款及货币服务 2024 年 10 月、支票或储蓄账户 2023 年 3 月。完整名次见[逐月变化](../evidence_phase4/mixed_case.csv)。

## 评估与演示

配置与阶段三选型核对见 [测试](../tests/test_phase4.py)。服务实现见 [接口](../complaints_analyzer/phase4_server.py) 和 [评分](../complaints_analyzer/phase4.py)。验证期为 2023–2024 年的 144 个产品月，共 20 个名额。2025 年 72 个产品月共 10 个名额。查看 [任务预期与输出](../evidence_phase4/tasks.csv)、[基线核对](../evidence_phase4/comparison.csv)、[分组明细](../evidence_phase4/groups.csv) 和 [逐次耗时](../evidence_phase4/latency.csv)。

端到端接口计时包括串行发送两次请求、评分、导出及解析响应。在同一服务中先验证期后保留期，分别预热后各测 30 次，均启用参考六类，未做分段计时，P50 和 P95 按升序第 15、29 个值报告。另测一次 tracemalloc 客户端与服务端合计的 Python 分配峰值。浏览器绘制、冷启动、人工操作及整个进程常驻内存均在测量范围之外。

在 [缺月实验](../scripts/phase4_gap_study.py) 中，每次只移除 2022 年某产品的一行，以完整表的验证期前 20 名为参照。两种干预分别是保留缺口和模拟误填零。输出中 replacements 表示原名单退出数，abstained 表示依赖该行的窗口数。同一产品月可跨轮重复出现。输出属于数据扰动敏感性，无法代替真实风险标签。

[独立复算](phase4_independent.md)使用有理数计算和另一种分组算法。故意在内存中改错尺度下限，即使首名不变也应触发报错。独立性限于实现，不排除两者对需求作出相同误读。

[规模试验](../configs/phase4_scale.json)另行预热和计时，与前面的两期计时分开报告。规模实验统一省略预期清单。合成表固定 100 个标签和相同的 24 个评分月，增加更早的历史，构造可手算的周期性计数。每轮将五档输入的顺序循环移一位，每档 30 次。超限表只多一条有效记录，分析、主名单和待查接口均需拒绝，随后要求真实输入恢复。1 秒是单用户筛选时暂定的接口 P95 目标。该目标允许未达标结果进入记录，避免仅公布快的轮次。分别查看[逐轮计时](../evidence_phase4/scale_latency.csv)与[方案和配置指纹](../evidence_phase4/scale_protocol.json)。

浏览器自动走查是独立的可选步骤，需要 Node.js、Playwright（实测 1.62.1）和 Microsoft Edge。在能解析 playwright 包的环境运行 `python scripts/run_phase4_browser.py`，脚本自行启动和关闭本机服务。输出写入 results/phase4_browser。手动演示路线见 [README](../README.md)。[走查记录](../evidence_phase4/browser.json) 覆盖两个视口下的典型操作，未开展真人计时研究。
