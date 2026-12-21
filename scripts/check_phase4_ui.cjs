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

function checkBatch(rows, buffer, scored, skipped) {
  const expected = {
    input_sha256: digest(buffer), review_start: "2023-01", review_end: "2024-12",
    budget: "20", scored: String(scored), selected: "20", skipped: String(skipped),
    model_version: "mad12-v1",
  };
  for (const row of rows) {
    for (const [key, value] of Object.entries(expected)) assert.equal(row[key], value, key);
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
  assert.equal(await at("records").locator("tr").count(), 2);
  const deferred = await download("pending");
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
  await at("help").click();
  assert(await at("manual").isVisible());
  await page.keyboard.press("Escape");
  await page.setViewportSize({width: 390, height: 844});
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
