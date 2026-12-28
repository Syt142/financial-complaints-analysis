# 同机复跑与耗时比较

2026 年 12 月 28 日，在 Windows 上解压 [2190d42 的 Git 存档](https://github.com/Syt142/financial-complaints-analysis/tree/2190d42b7c290a2943183980665f23e87cb2178a)，使用与项目相同的 Python 3.14.5 虚拟环境，从解压目录运行以下命令。原测记录来自 PyCharm，复跑从命令行启动。两轮使用相同的[面板](../../evidence_phase2/panel.csv)、[配置](../../configs/phase5.json)及程序。两份计时记录分别保留。

```text
python scripts/verify_phase5.py
python scripts/run_phase5.py
python scripts/verify_phase5.py results/phase5
python scripts/phase5_single_repair.py
```

## 哪些结果应当一致

99 项测试全部通过。复跑的 `cases.csv`、`comparison.csv`、`monitor.csv`、`audit.csv` 和 `audit.json` 与[原测记录](../../evidence_phase5)逐字节相同。单补复算与[原有明细](../phase5_report/single_repair.csv)逐字节相同。上述核对覆盖 3,312 例、21 项审计及 12 季历史回放，另含 792 例分别单补前后两个月的复算。

## 两次计时如何读

| 指标 | [原测逐对记录](../../evidence_phase5/latency.csv) | [同机复跑逐对记录](latency.csv) |
| --- | ---: | ---: |
| 关闭时 P95（毫秒） | 3.23 | 23.61 |
| 开启时 P95（毫秒） | 5.02 | 24.90 |
| 逐对耗时增量中位数（毫秒） | 1.80 | 1.50 |
| 六组增量中位数的范围（毫秒） | 1.78 至 1.88 | 1.20 至 1.65 |

每轮对同一份 622 行输入预热 3 对，再交替开关顺序测 60 对。计时含本机 HTTP 请求与 JSON 解析，未计入页面渲染、下载或人工操作。每列耗时升序第 57 个数是 P95。每对先算开启减关闭，再取 60 个差值的中位数。按原顺序每 10 对分一组，六组中位数的范围仅描述当次波动。详见[原测汇总](../../evidence_phase5/cost.json)和[复跑汇总](cost.json)。

两轮开启后的 P95 均低于配置中的试行上限 1 秒。第二轮的开关两侧均出现较高的尾部耗时，现有记录不能判断具体原因，或据此承诺其他电脑和并发环境下的延迟。后续复现时应重新记录耗时，保留原有观测。
