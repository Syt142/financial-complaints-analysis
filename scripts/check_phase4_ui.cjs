// Optional browser walkthrough. Run against the local Python service only.
const {chromium} = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");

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
  const change = async key => {
    const pending = page.waitForResponse(r => r.url().includes("/api/analyze?"));
    await at("dataset").selectOption(key);
    const result = await pending;
    assert.equal(result.status(), key === "duplicate" ? 400 : 200);
    await page.waitForFunction(() => !document.getElementById("run").disabled);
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
  const pending = page.waitForEvent("download");
  await at("export").click();
  const csv = await fs.readFile(await (await pending).path(), "utf8");
  assert.equal(csv.trim().split(/\r?\n/).length, 21);
  assert.match(csv, /Debt collection,2024-04,12912/);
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
  const pane = await at("detail").boundingBox();
  const warning = await at("reason").boundingBox();
  await page.screenshot({path: path.join(out, "missing.png"),
    clip: {...pane, height: warning.y - pane.y + warning.height + 18}});
  cases.push("Gap identifies 2023-06, export disabled");
  await change("renamed");
  await match("skipped", "2");
  await change("incomplete");
  await match("reason", "未完结");
  cases.push("Rename and incomplete months abstain");
  await change("duplicate");
  await match("message", "重复");
  assert(await at("export").isDisabled());
  await at("message").screenshot({path: path.join(out, "duplicate.png")});
  await change("normal");
  await match("formula", "30");
  assert(await at("zero").isVisible());
  cases.push("Duplicate rejected, corrected sample gives 30");
  const normal = await fs.readFile(path.join(__dirname, "../data/phase4/normal.csv"), "utf8");
  await at("file").setInputFiles({name: "fresh.csv", mimeType: "text/csv", buffer: Buffer.from(normal.replace(",130", ",137"))});
  await match("count", "137");
  await match("formula", "37");
  cases.push("Fresh uploaded CSV changes last count to 137 and score to 37");
  await at("help").click();
  assert(await at("manual").isVisible());
  await page.keyboard.press("Escape");
  await page.setViewportSize({width: 390, height: 844});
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
