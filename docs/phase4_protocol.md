# 阶段四复核台的接口与评估

## 输入和输出

服务只绑定 127.0.0.1。默认随机选取空闲端口，终端会打印地址。手动指定端口可运行 `python -m complaints_analyzer.phase4_server --no-browser --port 8765`。示例 GET 路径为 `/samples/panel.csv` 和 `/samples/normal.csv`。上传只使用聚合表，程序在内存中计算，操作日志只记录接口、状态码和耗时。导出文件由用户保存在本机。

| 字段 | 规则 |
| --- | --- |
| month | YYYY-MM。每个原始产品名与月份只能成对出现一次。 |
| product | 1–120 个可见字符，保留标签原文。逗号用 CSV 引号包住。首尾不能有空格，不接受以 =、+、-、@ 开头的名称。 |
| count | 0 至 999999999 的整数。确认为零时填 0，缺失时核查原表。 |
| complete | 可选。未完结填 0，完整填 1。省略即由提供者确认完整，系统无法自行识别截断月。 |
| split | 可选，仅为兼容既有面板。评估范围以界面所选月份为准。 |

文件用 UTF-8，可带 BOM。上限为 2 MiB、50,000 行数据、100 类产品。起始月最早 1901-01，一次可复核 1–36 个月，名额 1–100。上传文件时沿用当前参数。所选区间的每个月与文件中每个产品配对，包括所选月全无记录的情形。每个评分均需同一标签连续 12 个完整历史月。

两个 POST 接口共用查询参数 `?start=2023-01&end=2024-12&budget=20`，请求体是原始 CSV 字节，Content-Type 为 text/csv。用终端可复查默认面板。

```text
curl.exe -H "Content-Type: text/csv" --data-binary "@evidence_phase2/panel.csv" "http://127.0.0.1:8765/api/analyze?start=2023-01&end=2024-12&budget=20"
```

- `/api/analyze` 成功返回 HTTP 200 和 JSON。rows 含计数、12 月历史、中位数、MAD、实际尺度、分数、排名、入选标志和组号。skipped 列出暂缓的产品月与原因。summary 报告计数，input_sha256 用于核对原始输入字节。
- `/api/export` 使用同一输入重新计算，输出带 BOM 的 CSV。每条入选记录保留原标签、月份、分数、组号和输入指纹。无入选行时接口只给表头，界面禁用导出。
- 无效文件或参数返回 HTTP 400 和 error 消息。历史不全的单元进入待核查队列，其余单元正常排序。新标签独立积累历史。区间内只选正分，平分依次按月份和原标签排序。先排名，再按原标签合并相邻入选月份，归组不补位。组号仅在一次请求内有效。

## 评估与演示

配置与阶段三选型核对见 [测试](../tests/test_phase4.py)。服务实现见 [接口](../complaints_analyzer/phase4_server.py) 和 [评分](../complaints_analyzer/phase4.py)。验证期为 2023–2024 年的 144 个产品月，共 20 个名额。2025 年 72 个产品月共 10 个名额。查看 [任务预期与输出](../evidence_phase4/tasks.csv)、[基线核对](../evidence_phase4/comparison.csv)、[分组明细](../evidence_phase4/groups.csv) 和 [逐次耗时](../evidence_phase4/latency.csv)。

端到端接口计时包括串行发送两次请求、评分、导出及解析响应。预热后每期测 30 次，P50 和 P95 按升序第 15、29 个值报告。另测一次 tracemalloc 客户端与服务端合计的 Python 分配峰值。浏览器绘制、冷启动、人工操作及整个进程常驻内存均在测量范围之外。

在 [缺月实验](../scripts/phase4_gap_study.py) 中，每次只移除 2022 年某产品的一行，以完整表的验证期前 20 名为参照。两种干预分别是保留缺口和模拟误填零。输出中 replacements 表示原名单退出数，abstained 表示依赖该行的窗口数。同一产品月可跨轮重复出现。输出属于数据扰动敏感性，无法代替真实风险标签。

浏览器自动走查是独立的可选步骤，需要 Node.js、Playwright（实测 1.62.1）和 Microsoft Edge。在能解析 playwright 包的环境运行 `node scripts/check_phase4_ui.cjs 8765`，端口与已启动的服务一致。输出写入 results/phase4_browser。手动演示路线见 [README](../README.md)。[走查记录](../evidence_phase4/browser.json) 覆盖两个视口下的典型操作，未开展真人计时研究。
