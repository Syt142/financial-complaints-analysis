// Optional browser walkthrough. Run against the local Python service only.
const {chromium} = require("playwright");
const assert = require("node:assert/strict");
const {createHash} = require("node:crypto");
const fs = require("node:fs/promises");
const path = require("node:path");

const digest = buffer => createHash("sha256").update(buffer).digest("hex");

// The two exports use printable, single-line fields. Product names can contain quoted commas.
function csvRows(csv) {
  const [header, ...lines] = csv.replace(/^\uFEFF/, "").trimEnd().split(/\r?\n/);
  const fields = header.split(",");
  assert.equal(new Set(fields).size, fields.length);
  return lines.map(line => {
    const values = Array.from(line.matchAll(/(?:^|,)(?:"((?:[^"]|"")*)"|([^",]*))(?=,|$)/g),
      m => m[1] === undefined ? m[2] : m[1].replaceAll('""', '"'));
    assert.equal(values.length, fields.length);
    return Object.fromEntries(fields.map((key, i) => [key, values[i]]));
  });
}

function checkBatch(rows, buffer, scored, skipped, {completeness = "undeclared", coverage = "matched",
                                                   missing = [], extra = []} = {}) {
  assert(rows.length > 0);
  assert.match(rows[0].scope_sha256, /^[0-9a-f]{64}$/);
  const expected = {
    input_sha256: digest(buffer), review_start: "2023-01", review_end: "2024-12",
    budget: "20", scored: String(scored), selected: "20", skipped: String(skipped),
    model_version: "mad12-v1", scope_sha256: rows[0].scope_sha256, completeness,
    completeness_note: completeness === "declared" ? "已提供完整性标记" : "完整性未声明",
    coverage_status: coverage,
    coverage_note: {unchecked: "产品覆盖未核对", matched: "产品清单一致", mismatch: "产品清单不一致"}[coverage],
  };
  for (const row of rows) {
    for (const [key, value] of Object.entries(expected)) assert.equal(row[key], value, key);
    assert.deepEqual(JSON.parse(row.missing_products), missing);
    assert.deepEqual(JSON.parse(row.unexpected_products), extra);
  }
}

async function walkthrough(browser, baseURL, out) {
  const page = await browser.newPage({viewport: {width: 1360, height: 850}, locale: "zh-CN", deviceScaleFactor: 1.5});
  const faults = [];
  const cases = [];
  page.setDefaultTimeout(6000);
  page.on("pageerror", error => faults.push(error.message));
  page.on("console", msg => {
    if (["warning", "error"].includes(msg.type()) && !msg.text().includes("400 (Bad Request)")) {
      faults.push(msg.text());
    }
  });
  const at = selector => page.locator("#" + selector);
  const shot = async name => {
    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({path: path.join(out, name + ".png"), fullPage: true});
  };
  const match = async (id, text) => {
    await page.waitForFunction(([id, text]) => document.getElementById(id).innerText.includes(text), [id, text]);
  };
  const analyze = async (action, status = 200) => {
    const pending = page.waitForResponse(r => r.url().includes("/api/analyze?"));
    await action();
    const result = await pending;
    assert.equal(result.status(), status);
    await page.waitForFunction(() => !document.getElementById("run").disabled);
  };
  const change = key => analyze(() => at("dataset").selectOption(key), key === "duplicate" ? 400 : 200);
  const upload = (name, buffer, status) => analyze(() => at("file").setInputFiles({
    name, mimeType: "text/csv", buffer,
  }), status);
  const download = async id => {
    const pending = page.waitForEvent("download");
    await at(id).click();
    const file = await pending;
    assert(file.suggestedFilename().startsWith(id === "pending" ? "待核查表_" : "复核名单_"));
    return csvRows(await fs.readFile(await file.path(), "utf8"));
  };
  await page.goto(baseURL);
  assert.match(await page.title(), /投诉复核台/);
  await match("monthly", "20");
  await match("count", "12,912");
  await match("declaration", "完整性未声明");
  await match("coverage", "产品清单一致");
  assert.equal(await at("records").locator("tr").count(), 20);
  assert.equal(await at("chart").locator("circle").count(), 13);
  assert.equal(await at("months").locator("button").count(), 6);
  await shot("workbench");
  cases.push("Validation: 20 rows, 13 points, six adjacent months");
  await at("grouped").click();
  assert.equal(await at("records").locator("tr").count(), 10);
  await at("months").getByRole("button", {name: "2月", exact: true}).click();
  await match("count", "8,772");
  await at("history").locator("summary").click();
  assert.equal(await at("values").locator("dd").count(), 13);
  await at("history").locator("summary").click();
  const panel = await fs.readFile(path.join(__dirname, "../evidence_phase2/panel.csv"));
  const original = await download("export");
  assert.equal(original.length, 20);
  checkBatch(original, panel, 144, 0);
  assert(original.some(r => r.product === "Debt collection" && r.month === "2024-04" && r.count === "12912"));
  cases.push("Grouped: 10 groups, February detail, export retains 20 months");
  await at("budget").fill("5");
  assert(await at("export").isDisabled());
  assert.equal(await at("records").locator("tr").count(), 0);
  await at("run").click();
  await match("monthly", "5");
  cases.push("Changed budget invalidates prior output and returns 5");
  await change("test");
  await match("monthly", "10");
  await match("grouped", "6");
  cases.push("Holdout: 10 selected months and 6 groups");
  await change("missing");
  assert.equal(await at("scope").inputValue(), "none");
  await match("coverage", "产品覆盖未核对");
  await match("reason", "2023-06");
  assert(await at("export").isDisabled());
  assert(await at("pending").isEnabled());
  const missing = await download("pending");
  assert.equal(missing.length, 1);
  assert.match(missing[0].reason, /2023-06/);
  const pane = await at("detail").boundingBox();
  const warning = await at("reason").boundingBox();
  await page.screenshot({path: path.join(out, "missing.png"),
    clip: {...pane, height: warning.y - pane.y + warning.height + 18}});
  cases.push("Gap identifies 2023-06, selection export disabled and one pending row downloaded");
  await change("renamed");
  await match("skipped", "2");
  await change("incomplete");
  await match("reason", "未完结");
  cases.push("Rename and incomplete months abstain");
  const duplicate = await fs.readFile(path.join(__dirname, "../data/phase4/duplicate.csv"));
  await upload("review.csv", duplicate, 400);
  await match("message", "重复");
  assert(await at("export").isDisabled());
  assert(await at("pending").isDisabled());
  await at("message").screenshot({path: path.join(out, "duplicate.png")});
  const corrected = Buffer.from(duplicate.toString("utf8").replace(/[^\r\n]+(?:\r?\n)?$/, ""));
  assert.deepEqual(corrected, await fs.readFile(path.join(__dirname, "../data/phase4/normal.csv")));
  await upload("review.csv", corrected);
  await match("formula", "30");
  assert(await at("zero").isVisible());
  assert(await at("message").isHidden());
  const repaired = await download("export");
  assert.equal(repaired.length, 1);
  assert.equal(Number(repaired[0].score), 30);
  assert.equal(repaired[0].input_sha256, digest(corrected));
  cases.push("Duplicate upload rejected; remove final row, re-upload under same name and download one row scoring 30");
  await upload("fresh.csv", Buffer.from(corrected.toString("utf8").replace(",130", ",137")));
  await match("count", "137");
  await match("formula", "37");
  cases.push("Fresh uploaded CSV changes last count to 137 and score to 37");
  await change("mixed");
  await match("summary", "142");
  await match("handoff-title", "2 个产品月待核查");
  const mixed = await fs.readFile(path.join(__dirname, "../data/phase4/mixed.csv"));
  assert.equal(mixed.toString("utf8"), panel.toString("utf8").replace(/^2022-02,Vehicle loan or lease,741,development\r?\n/m, ""));
  await upload("panel.csv", mixed);
  await match("monthly", "20");
  assert.equal(await at("records").locator("tr").count(), 20);
  assert(await at("handoff").isVisible());
  const selected = await download("export");
  await match("handoff-note", "未含待核查明细");
  await at("skipped").click();
  await match("reason", "2022-02");
  await match("batch", digest(mixed).slice(0, 12));
  await match("batch", "滚动 MAD · 12 个月");
  assert.equal(await at("records").locator("tr").count(), 2);
  const deferred = await download("pending");
  await match("batch", deferred[0].scope_sha256.slice(0, 12));
  assert.equal(selected.length, 20);
  assert.equal(deferred.length, 2);
  checkBatch([...selected, ...deferred], mixed, 142, 2);
  assert.deepEqual(deferred.map(r => r.month).sort(), ["2023-01", "2023-02"]);
  for (const r of deferred) {
    assert.equal(r.product, "Vehicle loan or lease");
    assert.equal(r.code, "missing_history");
    assert.match(r.reason, /2022-02/);
    assert(!selected.some(s => s.product === r.product && s.month === r.month));
    assert(original.some(s => s.product === r.product && s.month === r.month));
  }
  const replacements = selected.filter(r => !original.some(s => s.product === r.product && s.month === r.month));
  assert.deepEqual(replacements.map(r => [r.product, r.month]).sort(), [
    ["Checking or savings account", "2023-03"], ["Money transfer, virtual currency, or money service", "2024-10"],
  ]);
  const banner = await at("handoff").boundingBox();
  const workspace = await at("workspace").boundingBox();
  await page.screenshot({path: path.join(out, "mixed.png"), clip: {
    x: banner.x, y: banner.y, width: banner.width, height: workspace.y + workspace.height - banner.y,
  }});
  cases.push("Mixed upload: 142 scored, 20 selected and 2 pending; both files share scope and hash, two replacements verified");
  await at("budget").fill("5");
  assert(await at("pending").isDisabled());
  assert(await at("export").isDisabled());
  assert(await at("handoff").isHidden());
  await at("budget").fill("20");
  await upload("panel.csv", panel);
  await match("summary", "144");
  await match("skipped", "待核查 0");
  assert(await at("pending").isDisabled());
  assert(await at("handoff").isHidden());
  assert.deepEqual(await download("export"), original);
  cases.push("Parameter edit disables both exports; same-name corrected upload restores all original rows and clears pending state");
  const scores = rows => rows.map(r => [r.product, r.month, r.score, r.rank]);
  const flagged = panel.toString("utf8").trimEnd().split(/\r?\n/).map((line, i) => line + (i ? ",1" : ",complete"));
  assert.equal(flagged.length, 625);
  const allComplete = Buffer.from(flagged.join("\n"));
  await upload("flags.csv", allComplete);
  await match("declaration", "已提供完整性标记");
  const declared = await download("export");
  checkBatch(declared, allComplete, 144, 0, {completeness: "declared"});
  assert.deepEqual(scores(declared), scores(original));
  cases.push("Complete flags declared for all 624 rows: same 20 selections and scores as undeclared legacy data");
  for (const bad of ["", "2"]) {
    await upload("flags.csv", Buffer.from(flagged.join("\n").slice(0, -1) + bad), 400);
    await match("message", "第 625 行的 complete");
    assert(await at("checks-result").isHidden());
    assert(await at("export").isDisabled());
    assert(await at("pending").isDisabled());
  }
  cases.push("Blank and illegal complete values identify line 625, clear stale indicators and block both exports");
  const vehicle = "Vehicle loan or lease";
  const omitted = await fs.readFile(path.join(__dirname, "../data/phase4/omitted.csv"));
  const kept = csvRows(omitted.toString("utf8"));
  const source = csvRows(panel.toString("utf8"));
  assert.deepEqual(kept, source.filter(r => r.product !== vehicle));
  assert.equal(source.length - kept.length, 104);
  await change("omitted");
  assert.equal(await at("scope").inputValue(), "reference");
  await match("summary", "120 个产品月已评分");
  await match("coverage", "产品清单不一致");
  await match("differences", vehicle);
  await match("handoff-title", "20 条入选，24 个产品月待核查");
  await at("skipped").click();
  await match("records", "整类产品缺失");
  const controls = await at("filters").boundingBox();
  const handoff = await at("handoff").boundingBox();
  await page.screenshot({path: path.join(out, "omitted.png"), clip: {
    x: controls.x, y: controls.y, width: controls.width, height: handoff.y + handoff.height - controls.y,
  }});
  const active = await download("export");
  const absent = await download("pending");
  assert.equal(active.length, 20);
  assert.equal(absent.length, 24);
  checkBatch([...active, ...absent], omitted, 120, 24, {coverage: "mismatch", missing: [vehicle]});
  assert(absent.every(r => r.code === "missing_product" && r.product === vehicle));
  const months = Array.from({length: 24}, (_, i) => new Date(Date.UTC(2023, i, 1)).toISOString().slice(0, 7));
  assert.deepEqual(absent.map(r => r.month).sort(), months);
  cases.push("Six expected products: removing all 104 vehicle rows yields 120 scored, 20 selected and 24 distinct pending months with shared scope");
  await at("scope").selectOption("none");
  assert(await at("export").isDisabled());
  assert(await at("pending").isDisabled());
  assert(await at("checks-result").isHidden());
  await analyze(() => at("run").click());
  await match("coverage", "产品覆盖未核对");
  await match("skipped", "待核查 0");
  assert(await at("pending").isDisabled());
  const unchecked = await download("export");
  checkBatch(unchecked, omitted, 120, 0, {coverage: "unchecked"});
  assert.deepEqual(scores(unchecked), scores(active));
  assert.notEqual(unchecked[0].scope_sha256, active[0].scope_sha256);
  cases.push("Same file without a list: coverage unchecked, zero pending, same 20 selections but different scope fingerprint");
  const names = [...new Set(kept.map(r => r.product))];
  assert.equal(names.length, 5);
  assert(names.some(name => name.includes(",")));
  await at("scope").selectOption("custom");
  await at("expected").fill([...names, vehicle].join("\n"));
  await analyze(() => at("run").click());
  assert.deepEqual(await download("pending"), absent);
  await at("expected").fill(names.join("\n"));
  assert(await at("export").isDisabled());
  assert(await at("pending").isDisabled());
  await analyze(() => at("run").click());
  await match("coverage", "产品清单一致");
  await match("skipped", "待核查 0");
  const custom = await download("export");
  checkBatch(custom, omitted, 120, 0);
  assert.notEqual(custom[0].scope_sha256, unchecked[0].scope_sha256);
  await at("expected").fill(names.filter(name => name !== "Mortgage").join("\n"));
  await upload("omitted.csv", omitted);
  await match("differences", "额外 房贷（Mortgage）");
  checkBatch(await download("export"), omitted, 120, 0, {coverage: "mismatch", extra: ["Mortgage"]});
  cases.push("Custom list preserves commas, invalidates exports on edits, matches all five names and reports extra Mortgage after upload");
  await at("help").click();
  assert(await at("manual").isVisible());
  await page.keyboard.press("Escape");
  await page.setViewportSize({width: 390, height: 844});
  await change("omitted");
  await match("differences", vehicle);
  await match("skipped", "待核查 24");
  assert(await at("pending").isVisible());
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  cases.push("Mobile omitted product: missing name and 24 pending months remain visible without page overflow");
  await change("mixed");
  await at("skipped").click();
  await match("reason", "2022-02");
  assert(await at("pending").isVisible());
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  cases.push("Mobile mixed case shows the pending action and missing month without page overflow");
  await change("validation");
  await match("monthly", "20");
  await at("records").locator("button").first().click();
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await match("count", "12,912");
  await shot("mobile");
  cases.push("Help opens, mobile detail has no page overflow");
  assert.deepEqual(faults, []);
  const result = {browser: browser.version(), viewports: ["1360x850", "390x844"], cases, faults};
  await fs.writeFile(path.join(out, "browser.json"), JSON.stringify(result, null, 2) + "\n");
  console.log(JSON.stringify(result));
}

async function main() {
  const port = Number(process.argv[2]);
  assert(Number.isInteger(port) && port > 0 && port < 65536, "Specify the local service port");
  const out = path.resolve(process.argv[3] || "results/phase4_browser");
  await fs.mkdir(out, {recursive: true});
  const browser = await chromium.launch({channel: "msedge", headless: true});
  try {
    await walkthrough(browser, "http://127.0.0.1:" + port + "/", out);
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
