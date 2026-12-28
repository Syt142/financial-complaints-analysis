// Reproducible black-box walkthrough of the optional impact explanation.
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const { createHash } = require("node:crypto");
const { chromium } = require("playwright");

const vehicle = "Vehicle loan or lease";
const months = ["2023-01", "2023-02", "2023-03"];
const sources = ["2022-05", "2022-09"];
const digest = data => createHash("sha256").update(data).digest("hex");

function csvRecords(text) {
  const [head, ...lines] = text.replace(/^\uFEFF/, "").trimEnd().split(/\r?\n/);
  const keys = head.split(",");
  return lines.map(line => {
    const values = Array.from(line.matchAll(/(?:^|,)(?:"((?:[^"]|"")*)"|([^",]*))(?=,|$)/g),
      m => m[1] === undefined ? m[2] : m[1].replaceAll('""', '"'));
    assert.equal(keys.length, values.length);
    return Object.fromEntries(keys.map((key, i) => [key, values[i]]));
  });
}

async function walkthrough(browser, url, out) {
  const cases = [], faults = [];
  const page = await browser.newPage({viewport: {width: 1360, height: 850}, locale: "zh-CN", deviceScaleFactor: 1.5});
  page.setDefaultTimeout(8000);
  page.on("pageerror", error => faults.push(error.message));
  page.on("console", message => {
    if (["warning", "error"].includes(message.type()) && !message.text().includes("400 (Bad Request)")) {
      faults.push(message.text());
    }
  });
  const at = id => page.locator("#" + id);
  const text = async (id, needle) => assert((await at(id).innerText()).includes(needle), id + " lacks " + needle);
  const shot = async (name, id) => {
    await page.evaluate(() => document.fonts.ready);
    const options = {path: path.join(out, name + ".png")};
    if (id) await at(id).screenshot(options);
    else await page.screenshot(options);
  };
  async function analyze(action, status = 200) {
    const pending = page.waitForResponse(r => r.url().includes("/api/analyze?"));
    await action();
    const reply = await pending;
    assert.equal(reply.status(), status);
    await page.waitForFunction(() => !document.querySelector("#run").disabled);
    const extended = await at("explain").isChecked();
    assert.equal(new URL(reply.url()).searchParams.get("explain"), extended ? "1" : null);
    const report = await reply.json();
    if (status === 200) assert.equal("impact" in report, extended);
    return report;
  }
  const change = key => analyze(() => at("dataset").selectOption(key));
  const upload = (buffer, status) => analyze(() => at("file").setInputFiles({
    name: "review.csv", mimeType: "text/csv", buffer,
  }), status);
  async function download(id) {
    const pending = page.waitForEvent("download");
    await at(id).click();
    const file = await pending;
    if (id === "impact") assert.match(file.suggestedFilename(), /^缺口关联表_/);
    return await fs.readFile(await file.path(), "utf8");
  }
  const assertFits = async () => {
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth &&
      [...document.querySelectorAll("#impact-view, .impact-row, .impact-row dd, #filters, #unresolved-list")].every(
        node => node.scrollWidth <= node.clientWidth + 1)));
  };
  const raw = await fs.readFile("evidence_phase2/panel.csv");
  const sample = await fs.readFile("data/phase5/double.csv");
  const omit = m => new RegExp("^" + m + "," + vehicle + ",[^\\r\\n]+\\r?\\n", "m");
  const partial = Buffer.from(raw.toString().replace(omit(sources[1]), ""));
  assert.deepEqual(Buffer.from(partial.toString().replace(omit(sources[0]), "")), sample);

  await analyze(() => page.goto(url));
  assert.equal(page.url(), url);
  assert.match(await page.title(), /产品月复核/);
  await text("monthly", "20");
  assert(await at("impact-view").isHidden() && await at("impact").isDisabled());
  assert(await at("explain").isChecked());
  assert.equal(await page.locator("vite-error-overlay, nextjs-portal").count(), 0);
  await assertFits();
  cases.push("Full panel: extension on, 20 selected, no false impact notice");

  const result = await change("double");
  assert.equal(result.input_sha256, digest(sample));
  assert.equal(result.summary.scored, 15);
  assert.equal(result.summary.selected, 5);
  assert.equal(result.summary.skipped, 3);
  await text("impact-summary", "2 处缺口");
  await text("impact-summary", "影响 3 个产品月");
  await text("impact-note", "6 条关联");
  const rows = at("impact-rows").locator("dl");
  assert.equal(await rows.count(), 2);
  for (let i = 0; i < 2; i++) {
    const cells = await rows.nth(i).locator("dd").allInnerTexts();
    assert.equal(cells[0], "车辆贷款或租赁");
    assert(cells[1].includes(sources[i]));
    assert.equal(cells[2], months.join("、"));
    assert.equal(cells[3], "无");
  }
  await assertFits();
  await shot("impact", "impact-view");
  await shot("desktop");
  cases.push("Two missing months, three distinct targets and six links. Neither repair alone restores a score");
  const ranked = await download("export");
  const pending = await download("pending");
  const relations = csvRecords(await download("impact"));
  const expected = sources.flatMap(source => months.map(target => ({
    product: vehicle, source_month: source, code: "missing", target_month: target,
    sole_blocker: "0", input_sha256: digest(sample), scope_sha256: result.scope_sha256,
  })));
  assert.deepEqual(relations, expected);
  const oldRows = [...csvRecords(ranked), ...csvRecords(pending)];
  assert.equal(oldRows.length, 8);
  assert(oldRows.every(row => row.input_sha256 === result.input_sha256 && row.scope_sha256 === result.scope_sha256));
  cases.push("All three downloads share input and scope hashes, six relationship rows match the removed months");
  await at("skipped").click();
  await text("reason", "首个原因");
  for (const month of sources) await text("target-gaps", month);
  cases.push("Pending target detail names both blockers and preserves the first reported reason");

  const baseline = await analyze(() => at("explain").uncheck());
  const { impact, ...unchanged } = result;
  assert.deepEqual(baseline, unchanged);
  assert(await at("impact-view").isHidden() && await at("impact").isDisabled());
  await at("skipped").click();
  await text("reason", sources[0]);
  assert(!(await at("reason").innerText()).includes(sources[1]));
  assert(await at("target-gaps").isHidden());
  assert.equal(await download("export"), ranked);
  assert.equal(await download("pending"), pending);
  assert.deepEqual(await analyze(() => at("explain").check()), result);
  cases.push("Toggle off: original report fields and both original downloads unchanged, first reason only. Toggle on: same output");

  await upload(sample);
  await upload(partial);
  assert.equal(await rows.count(), 1);
  await text("impact-rows", sources[1]);
  assert.equal(await rows.locator("dd").last().innerText(), months.join("、"));
  const remainder = csvRecords(await download("impact"));
  assert.equal(remainder.length, 3);
  assert(remainder.every(r => r.sole_blocker === "1" && r.input_sha256 === digest(partial)));
  await shot("one-left", "impact-view");
  const fixed = await upload(raw);
  assert.equal(fixed.summary.scored, 18);
  assert.equal(fixed.summary.skipped, 0);
  assert(await at("impact-view").isHidden() && await at("impact").isDisabled());
  assert.deepEqual(fixed.rows, (await analyze(() => at("run").click())).rows);
  cases.push("Same-name correction: after one repair all three targets still pending, after both all 18 are scored");

  await change("double");
  await at("budget").fill("4");
  assert(await at("impact-view").isHidden());
  for (const id of ["impact", "pending", "export"]) assert(await at(id).isDisabled());
  await analyze(() => at("run").click());
  assert.notEqual(csvRecords(await download("impact"))[0].scope_sha256, result.scope_sha256);
  await upload(await fs.readFile("data/phase4/duplicate.csv"), 400);
  assert(await at("impact-view").isHidden() && await at("impact").isDisabled());
  await text("message", "重复");
  cases.push("Edited scope invalidates all exports, changes scope hash after rerun, duplicate clears stale impact");
  await change("incomplete");
  await text("impact-rows", "未完结");
  const incomplete = csvRecords(await download("impact"));
  assert.equal(incomplete.length, 1);
  assert.equal(incomplete[0].code, "incomplete");
  assert.equal(incomplete[0].source_month, "2024-01");
  assert.equal(incomplete[0].target_month, "2024-01");
  cases.push("Explicit incomplete current month: correct code and target in download");

  await change("omitted");
  assert(await at("impact-grid").isHidden());
  await text("unresolved-count", "24 个产品月");
  await at("unresolved-count").click();
  await text("unresolved-list", "整类产品缺失");
  const missing = csvRecords(await download("impact"));
  assert.equal(missing.length, 24);
  assert(missing.every(row => row.product === vehicle && row.code === "missing_product" &&
    row.source_month === "" && row.sole_blocker === ""));
  cases.push("Absent product: 24 unresolved targets without invented source dates");
  await change("renamed");
  await text("unresolved-count", "1 个产品月");
  const unresolved = csvRecords(await download("impact"));
  assert.equal(unresolved.length, 2);
  assert(unresolved.some(row => row.code === "insufficient_history" && !row.source_month));
  assert(unresolved.some(row => row.code === "missing" && row.source_month === "2024-01"));
  cases.push("Renamed label with insufficient history: unresolved case kept apart from a known missing target");

  await page.setViewportSize({width: 390, height: 844});
  await change("double");
  assert(await page.locator(".impact-header").isHidden());
  assert(await rows.first().locator("dt").first().isVisible());
  await assertFits();
  await text("impact-note", "6 条关联");
  assert.deepEqual(csvRecords(await download("impact")), expected);
  await shot("mobile", "impact-view");
  cases.push("Narrow viewport: full double-gap explanation fits and relationship export matches desktop");
  await change("omitted");
  await at("unresolved-count").click();
  await assertFits();
  await text("unresolved-list", "车辆贷款或租赁");
  await at("help").click();
  await text("manual", "sole_blocker");
  await page.keyboard.press("Escape");
  cases.push("Narrow viewport: unresolved details, help and keyboard dismissal work");
  assert.deepEqual(faults, []);
  const record = { browser: browser.version(), viewports: ["1360x850", "390x844"], cases, faults };
  await fs.writeFile(path.join(out, "browser.json"), JSON.stringify(record, null, 2) + "\n");
  console.log("Browser", record.browser, "| Phase 5 cases:", cases.length, "| Faults:", faults.length);
}

async function main() {
  const port = Number(process.argv[2]);
  assert(Number.isInteger(port) && port > 0 && port < 65536, "Specify the local service port");
  const out = path.resolve(process.argv[3] || "results/phase5_browser");
  await fs.mkdir(out, {recursive: true});
  const browser = await chromium.launch({channel: "msedge", headless: true});
  try {
    await walkthrough(browser, "http://127.0.0.1:" + port + "/", out);
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
