"use strict";

const $ = id => document.getElementById(id);
const formatter = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 4 });
const format = n => formatter.format(n);
const products = new Map([
  ["Debt collection", "债务催收"],
  ["Checking or savings account", "支票或储蓄账户"],
  ["Student loan", "学生贷款"],
  ["Mortgage", "房贷"],
  ["Vehicle loan or lease", "车辆贷款或租赁"],
  ["Money transfer, virtual currency, or money service", "汇款与货币服务"],
]);
const label = name => products.get(name) || name;
const reasonLabels = {
  missing_product: "整类产品缺失",
  missing_month: "缺少当月记录", incomplete_month: "当月未完结",
  insufficient_history: "历史不足", missing_history: "历史缺月",
  incomplete_history: "历史月未完结",
};
const columns = {
  monthly: ["排名", "产品", "月份", "投诉量", "得分"],
  grouped: ["首位", "产品", "入选区间", "月数", "最高分"],
  skipped: ["产品", "月份", "核查原因"],
};
let upload;
let current;
let controller;
let view = "monthly";
let selectedRow;

function element(tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
}

function populateOptions() {
  const key = $("dataset").value;
  if (key === "upload") return;
  const defaults = {
    validation: ["2023-01", "2024-12", 20],
    double: ["2023-01", "2023-03", 5],
    mixed: ["2023-01", "2024-12", 20],
    omitted: ["2023-01", "2024-12", 20],
    test: ["2025-01", "2025-12", 10],
  };
  const [start, end, budget] = defaults[key] || ["2024-01", "2024-01", 1];
  $("start").value = start;
  $("end").value = end;
  $("budget").value = budget;
  $("scope").value = defaults[key] ? "reference" : "none";
  $("custom-list").hidden = true;
}

function expectedProducts() {
  if ($("scope").value === "none") return null;
  if ($("scope").value === "reference") return [...products.keys()];
  const names = $("expected").value.split(/\r?\n/).filter(name => name.trim());
  if (!names.length) throw new Error("请逐行填写预期产品的原名，或选择“无清单”。");
  return names;
}

function showChecks({ completeness, coverage }) {
  const declared = completeness === "declared";
  $("declaration").textContent = declared ? "已提供完整性标记" : "完整性未声明";
  $("declaration").classList.toggle("caution", !declared);
  const { status, observed, expected, missing, unexpected } = coverage;
  const titles = { matched: "产品清单一致", mismatch: "产品清单不一致", unchecked: "产品覆盖未核对" };
  $("coverage").textContent = titles[status];
  $("coverage").classList.toggle("caution", status !== "matched");
  const rawLabel = name => products.has(name) ? label(name) + "（" + name + "）" : name;
  const details = [];
  if (status === "unchecked") details.push("仅分析表内 " + observed.length + " 类，无法判断整类缺失");
  else if (status === "matched") details.push("已核对 " + expected.length + " 类产品");
  if (missing.length) details.push("缺少 " + missing.map(rawLabel).join("、"));
  if (unexpected.length) details.push("额外 " + unexpected.map(rawLabel).join("、"));
  $("differences").textContent = details.join("　·　");
  $("checks-result").hidden = false;
}

const gapType = code => code === "incomplete" ? "未完结" : "缺失";

function impactRow(source) {
  const row = document.createElement("dl");
  row.className = "impact-row";
  const headers = $("impact-grid").querySelectorAll(".impact-header span");
  const values = [label(source.product), source.month, source.targets.join("、"),
                  source.alone.length ? source.alone.join("、") : "无"];
  values.forEach((value, index) => {
    const cell = document.createElement("div");
    const content = element("dd", value);
    if (index === 0) content.title = source.product;
    if (index === 1) content.append(element("span", gapType(source.code)));
    if (index === 3 && source.alone.length) content.className = "restorable";
    cell.append(element("dt", headers[index].textContent), content);
    row.append(cell);
  });
  return row;
}

function showImpact(impact) {
  const { sources, affected, links, unresolved } = impact;
  $("impact-summary").textContent = sources.length
    ? sources.length + " 处缺口　·　影响 " + affected + " 个产品月（已去重）"
    : "当前没有可定位的缺口";
  $("impact-grid").hidden = !sources.length;
  $("impact-rows").replaceChildren(...sources.map(impactRow));
  $("impact-rows").scrollTop = 0;
  const alone = sources.reduce((total, source) => total + source.alone.length, 0);
  const shared = affected - alone;
  $("impact-note").hidden = !sources.length;
  $("impact-note").textContent = shared
    ? "共有 " + links + " 条关联。" + shared + " 个产品月受多处缺口影响，须补齐各自所缺的全部月份才能评分。"
    : "补正对应月份后可恢复评分，是否入选仍取决于得分和复核名额。";
  $("unresolved").hidden = !unresolved.length;
  $("unresolved").open = false;
  $("unresolved-count").textContent = unresolved.length + " 个产品月无法定位，请人工核实产品范围和历史起点";
  $("unresolved-list").replaceChildren(...unresolved.map(row =>
    element("p", [label(row.product), row.month, reasonLabels[row.code] || row.code].join("　"))));
  $("unresolved-list").scrollTop = 0;
  $("impact").disabled = false;
  $("impact-view").hidden = false;
}

function invalidate(note) {
  controller?.abort();
  current = null;
  selectedRow = null;
  $("summary").textContent = note;
  $("export").disabled = true;
  $("export").removeAttribute("aria-describedby");
  $("pending").disabled = true;
  $("handoff").hidden = true;
  $("impact-view").hidden = true;
  $("impact").disabled = true;
  $("impact-rows").replaceChildren();
  $("unresolved-list").replaceChildren();
  $("checks-result").hidden = true;
  $("workspace").classList.remove("review-pending");
  $("run").disabled = false;
  $("message").hidden = true;
  $("columns").replaceChildren();
  $("records").replaceChildren();
  $("empty").textContent = note;
  $("empty").hidden = false;
  $("inspector").hidden = true;
  $("chart").replaceChildren();
  $("months").replaceChildren();
  $("values").replaceChildren();
  for (const id of ["product", "rank", "subtitle", "reason", "count", "baseline", "scale", "formula", "explanation",
                    "batch", "handoff-title", "handoff-note", "declaration", "coverage", "differences",
                    "target-gaps", "impact-note", "impact-summary", "unresolved-count"]) {
    $(id).textContent = "";
  }
  $("placeholder").hidden = false;
  $("placeholder").textContent = "分析完成后，可在这里查看入选原因。";
  $("monthly").textContent = "按月";
  $("grouped").textContent = "连续归组";
  $("skipped").textContent = "待核查";
  for (const id of Object.keys(columns)) $(id).disabled = true;
}

function showError(message) {
  $("message").textContent = message;
  $("message").hidden = false;
}

async function readSource(signal) {
  const key = $("dataset").value;
  if (key === "upload") {
    if (upload.size > 2 * 1024 * 1024) throw new Error("文件超过 2 MiB，请导入汇总后的产品月 CSV。");
    return upload.arrayBuffer();
  }
  const sample = ["validation", "test"].includes(key) ? "panel" : key;
  const response = await fetch("/samples/" + sample + ".csv", { signal });
  if (!response.ok) throw new Error("样例读取失败，请检查本地样例文件。");
  return response.arrayBuffer();
}

async function request(action, body, params, signal) {
  const response = await fetch("/api/" + action + "?" + params, {
    method: "POST", headers: { "Content-Type": "text/csv" }, body, signal,
  });
  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.error || "请求失败，请核对文件及复核区间。");
  }
  return response;
}

async function analyze() {
  invalidate("正在计算各产品月得分…");
  const params = new URLSearchParams({
    start: $("start").value, end: $("end").value, budget: $("budget").value,
  });
  controller = new AbortController();
  const { signal } = controller;
  $("run").disabled = true;
  try {
    const expected = expectedProducts();
    if (expected) params.set("expected", JSON.stringify(expected));
    const analysisParams = new URLSearchParams(params);
    if ($("explain").checked) analysisParams.set("explain", "1");
    if (analysisParams.toString().length > 60000) throw new Error("预期产品清单过长，请缩短清单后重新分析。");
    const body = await readSource(signal);
    const response = await request("analyze", body, analysisParams, signal);
    const report = await response.json();
    if (signal.aborted) return;
    const selected = report.rows.filter(r => r.selected);
    const groups = new Map();
    for (const row of selected) {
      if (!groups.has(row.group_id)) groups.set(row.group_id, []);
      groups.get(row.group_id).push(row);
    }
    for (const members of groups.values()) {
      members.sort((a, b) => a.month.localeCompare(b.month));
    }
    current = { body, params, report, selected, groups };
    const { summary, start, end } = report;
    showChecks(report);
    const range = start === end ? start : start + " — " + end;
    $("summary").replaceChildren(
      element("span", range.replaceAll("-", ".")),
      element("span", "表内 " + report.coverage.observed.length + " 类产品"),
      element("span", summary.scored + " 个产品月已评分"),
    );
    $("export").disabled = !selected.length;
    if (report.skipped.length) {
      $("pending").disabled = false;
      $("handoff").hidden = false;
      $("handoff-title").textContent = selected.length + " 条入选，" + report.skipped.length + " 个产品月待核查";
      $("handoff-note").textContent = selected.length
        ? "复核名单不含待核查明细。交接时请一并导出待核查表，补正后重新分析。"
        : "请导出待核查表，核实数据并补正后重新分析。";
      $("export").setAttribute("aria-describedby", "handoff-note");
      if (report.impact) showImpact(report.impact);
    }
    $("monthly").textContent = "按月 " + selected.length;
    $("grouped").textContent = "连续归组 " + groups.size;
    $("skipped").textContent = "待核查 " + report.skipped.length;
    for (const id of Object.keys(columns)) $(id).disabled = false;
    showList(!selected.length && report.skipped.length ? "skipped" : "monthly");
  } catch (error) {
    if (signal.aborted) return;
    invalidate("本次分析未完成");
    showError(error instanceof TypeError ? "连接失败，请检查本机服务后重新分析。" : error.message);
    $("empty").textContent = "请修正输入或选择其他样例。";
  } finally {
    if (!signal.aborted) $("run").disabled = false;
  }
}

async function exportRows(action) {
  const snapshot = current;
  const pending = action !== "export";
  if (!snapshot || !(pending ? snapshot.report.skipped : snapshot.selected).length) return;
  if (action === "impact" && !snapshot.report.impact) return;
  const { signal } = controller;
  const button = $(action);
  button.disabled = true;
  $("message").hidden = true;
  try {
    const response = await request(action, snapshot.body, snapshot.params, signal);
    const blob = await response.blob();
    if (signal.aborted) return;
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    const { start, end, budget, input_sha256, scope_sha256 } = snapshot.report;
    const prefix = {pending: "待核查表", impact: "缺口关联表", export: "复核名单"}[action];
    link.download = [prefix, start, end, budget, input_sha256.slice(0, 12), scope_sha256.slice(0, 12)].join("_") + ".csv";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    if (!pending && snapshot.report.skipped.length) {
      $("handoff-note").textContent = "本次导出仅含入选记录，未含待核查明细。交接时请附上同批待核查表。";
    }
  } catch (error) {
    if (!signal.aborted) showError("名单导出失败，请检查本机服务后重试。");
  } finally {
    if (!signal.aborted) button.disabled = false;
  }
}

function summaryCells(row) {
  if (view === "skipped") return [label(row.product), row.month, reasonLabels[row.code] || row.reason];
  if (view === "grouped") {
    const group = current.groups.get(row.group_id);
    const span = group.length === 1 ? row.month : group[0].month + " 至 " + group.at(-1).month;
    return [row.rank, label(row.product), span, group.length, row.score.toFixed(2)];
  }
  return [row.rank, label(row.product), row.month, format(row.count), row.score.toFixed(2)];
}

function showList(nextView) {
  if (!current) return;
  view = nextView;
  $("workspace").classList.toggle("review-pending", view === "skipped");
  for (const id of Object.keys(columns)) $(id).setAttribute("aria-pressed", String(view === id));
  const header = document.createElement("tr");
  for (const title of columns[view]) header.append(element("th", title));
  $("columns").replaceChildren(header);
  $("records").closest("table").className = view;
  let entries = current.selected;
  if (view === "skipped") entries = current.report.skipped;
  if (view === "grouped") {
    const seen = new Set();
    entries = current.selected.filter(row => {
      if (seen.has(row.group_id)) return false;
      seen.add(row.group_id);
      return true;
    });
  }
  const rows = document.createDocumentFragment();
  for (const row of entries) {
    const tr = document.createElement("tr");
    const values = summaryCells(row);
    const productIndex = view === "skipped" ? 0 : 1;
    values.forEach((value, index) => {
      const cell = element("td", value);
      if (index === productIndex) {
        const choose = element("button", value);
        choose.type = "button";
        choose.title = row.product;
        choose.setAttribute("aria-label", value + " " + row.month + " 查看详情");
        cell.replaceChildren(choose);
      }
      tr.append(cell);
    });
    tr.addEventListener("click", () => {
      showDetail(row, tr);
      if (window.matchMedia("(max-width: 950px)").matches) $("detail").scrollIntoView();
    });
    rows.append(tr);
  }
  $("records").replaceChildren(rows);
  $("records").closest(".table-scroll").scrollTop = 0;
  $("empty").hidden = Boolean(entries.length);
  $("placeholder").hidden = Boolean(entries.length);
  $("inspector").hidden = !entries.length;
  if (entries.length) {
    const same = entries.findIndex(r => r === selectedRow || (view === "grouped" && r.group_id === selectedRow?.group_id));
    const index = Math.max(0, same);
    const target = $("records").children[index];
    showDetail(same >= 0 ? selectedRow : entries[index], target);
    if (index > 0) revealRow(target);
  } else {
    selectedRow = null;
    $("empty").textContent = view === "skipped" ? "本次没有需要补查的产品月。" : "本次没有入选的产品月。";
    $("placeholder").textContent = view === "skipped"
      ? "可切换至按月或连续归组视图查看复核名单。"
      : "仅得分大于零的产品月可入选。历史不全的记录请在待核查中查看。";
  }
}

function revealRow(target) {
  const box = target.closest(".table-scroll");
  box.scrollTop += target.getBoundingClientRect().top - box.getBoundingClientRect().top - 50;
}

function datedCounts(row) {
  const [year, month] = row.month.split("-").map(Number);
  return [...row.history, row.count].map((value, index) => {
    const ordinal = year * 12 + month - 13 + index;
    const date = Math.floor(ordinal / 12) + "-" + String(ordinal % 12 + 1).padStart(2, "0");
    return { date, value };
  });
}

function drawChart() {
  const row = selectedRow;
  if (!row?.history || $("inspector").hidden) return;
  const chart = $("chart");
  const width = chart.clientWidth;
  const height = chart.clientHeight;
  if (!width || !height) return;
  const values = datedCounts(row);
  const peak = Math.max(...values.map(item => item.value));
  const target = peak / 5;
  const unit = 10 ** Math.floor(Math.log10(target));
  const step = Math.max(1, Math.ceil(target / unit) * unit);
  const top = Math.ceil(peak / step) * step;
  const left = format(top).length * 7 + 15;
  const right = width - 26;
  const bottom = height - 27;
  const x = i => left + (right - left) * i / 12;
  const y = v => bottom - (bottom - 12) * v / top;
  const svg = (tag, attributes, parent = chart) => {
    const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
    parent.append(node);
    return node;
  };
  chart.replaceChildren();
  chart.setAttribute("aria-label", "近十三个月投诉量，虚线为历史中位数 " + format(row.baseline) + "。各月数值见下方明细。");
  const gradient = svg("linearGradient", { id: "wash", x1: 0, y1: 0, x2: 0, y2: 1 }, svg("defs", {}));
  svg("stop", { offset: "0%", "stop-color": "#a4e3d2", "stop-opacity": .78 }, gradient);
  svg("stop", { offset: "100%", "stop-color": "#dcf6ef", "stop-opacity": .32 }, gradient);
  const points = values.map((item, i) => x(i) + "," + y(item.value)).join(" ");
  svg("polygon", { points: left + "," + bottom + " " + points + " " + right + "," + bottom, fill: "url(#wash)" });
  svg("polyline", { points: left + ",12 " + left + "," + bottom + " " + right + "," + bottom, fill: "none", stroke: "#84909b" });
  for (let value = 0; value <= top; value += step) {
    svg("line", { x1: left - 4, x2: left, y1: y(value), y2: y(value), stroke: "#84909b" });
    svg("text", { x: left - 9, y: y(value) + 4, "text-anchor": "end" }).textContent = format(value);
  }
  const ticks = width >= 510 ? 2 : width >= 360 ? 3 : 6;
  values.forEach((item, i) => {
    if (i % ticks === 0) {
      svg("line", { x1: x(i), x2: x(i), y1: bottom, y2: bottom + 4, stroke: "#84909b" });
      svg("text", { x: x(i), y: bottom + 20, "text-anchor": "middle" }).textContent = item.date;
    }
  });
  svg("line", { x1: left, x2: right, y1: y(row.baseline), y2: y(row.baseline),
    stroke: "#788691", "stroke-dasharray": "5 4" });
  svg("polyline", { points, stroke: "#006d60", "stroke-width": 2.2, fill: "none" });
  values.forEach((item, i) => {
    const point = svg("circle", { cx: x(i), cy: y(item.value), r: i === 12 ? 5 : 3.6,
      fill: i === 12 ? "#006d60" : "#fff", stroke: "#006d60", "stroke-width": 1.6 });
    svg("title", {}, point).textContent = item.date + " · " + format(item.value) + " 条";
  });
}

function showDetail(row, tr) {
  selectedRow = row;
  $("records").querySelector(".active")?.classList.remove("active");
  tr.classList.add("active");
  const [year, month] = row.month.split("-");
  $("product").textContent = label(row.product);
  $("subtitle").textContent = year + " 年 " + Number(month) + " 月" +
    (products.has(row.product) ? "　·　" + row.product : "");
  $("rank").textContent = row.reason ? "待核查" : "排名 " + row.rank;
  $("reason").hidden = !row.reason;
  $("follow-up").hidden = !row.reason;
  $("evidence").hidden = Boolean(row.reason);
  $("detail").scrollTop = 0;
  if (row.reason) {
    const { input_sha256, scope_sha256, impact } = current.report;
    const sources = impact?.sources.filter(s => s.product === row.product && s.targets.includes(row.month));
    $("reason").textContent = (sources?.length > 1 ? "首个原因　" : "") + row.reason;
    $("target-gaps").hidden = !impact;
    $("target-gaps").textContent = sources?.length
      ? "需核实的月份　" + sources.map(s => s.month + "（" + gapType(s.code) + "）").join("、")
      : "无法确定全部待补月份，请核实原始产品范围和历史起点。";
    $("batch").textContent = "滚动 MAD · 12 个月　输入指纹 " + input_sha256.slice(0, 12) +
      "　范围指纹 " + scope_sha256.slice(0, 12);
    return;
  }
  for (const key of ["count", "baseline", "scale"]) $(key).textContent = format(row[key]);
  $("formula").textContent = "（" + format(row.count) + " − " + format(row.baseline) +
    "）÷ " + format(row.scale) + " ≈ " + row.score.toFixed(2);
  $("zero").hidden = !row.zero_mad;
  $("history").open = false;
  $("explanation").textContent = "虚线为前 12 个月的中位数。MAD 为 " + format(row.mad) +
    "，波动尺度取 1 与 1.4826 × MAD 中的较大值。得分按完整精度排序。";
  const values = datedCounts(row).map(item => {
    const pair = document.createElement("div");
    pair.append(element("dt", item.date), element("dd", format(item.value)));
    return pair;
  });
  $("values").replaceChildren(...values);
  const group = current.groups.get(row.group_id);
  $("sequence").hidden = group.length < 2;
  const sameYear = group.every(item => item.month.startsWith(year));
  const chips = group.map(item => {
    const button = element("button", sameYear ? Number(item.month.slice(5)) + "月" : item.month);
    button.type = "button";
    button.setAttribute("aria-pressed", String(item === row));
    button.addEventListener("click", () => {
      const target = view === "grouped" ? tr : $("records").children[current.selected.indexOf(item)];
      showDetail(item, target);
      revealRow(target);
    });
    return button;
  });
  $("months").replaceChildren(...chips);
  drawChart();
}

$("filters").addEventListener("submit", event => {
  event.preventDefault();
  analyze();
});
for (const id of ["start", "end", "budget", "expected"]) {
  $(id).addEventListener("input", () => invalidate("参数已修改，请重新分析。"));
}
$("scope").addEventListener("change", () => {
  $("custom-list").hidden = $("scope").value !== "custom";
  invalidate("产品范围已修改，请重新分析。");
  if (!$("custom-list").hidden) $("expected").focus();
});
$("dataset").addEventListener("change", () => {
  populateOptions();
  analyze();
});
$("explain").addEventListener("change", () => {
  if ($("filters").reportValidity()) analyze();
  else invalidate("请补全复核参数后重新分析。");
});
$("import").addEventListener("click", () => $("file").click());
$("file").addEventListener("change", event => {
  const file = event.target.files[0];
  if (!file) return;
  upload = file;
  $("file").value = "";
  $("dataset").querySelector('[value="upload"]')?.remove();
  $("dataset").add(new Option(file.name, "upload"));
  $("dataset").value = "upload";
  analyze();
});
for (const action of ["export", "pending", "impact"]) $(action).addEventListener("click", () => exportRows(action));
$("help").addEventListener("click", () => $("manual").showModal());
$("back").addEventListener("click", () => $("workspace").scrollIntoView());
for (const id of Object.keys(columns)) $(id).addEventListener("click", () => showList(id));
new ResizeObserver(drawChart).observe($("chart"));
populateOptions();
analyze();
