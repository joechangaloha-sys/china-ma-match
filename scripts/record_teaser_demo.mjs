import assert from "node:assert/strict";
import { mkdir } from "node:fs/promises";
import path from "node:path";
import { chromium } from "playwright";

const root = process.cwd();
const out = path.resolve(root, "teaser-demo-frames");
const base = "http://127.0.0.1:7800";
await mkdir(out, { recursive: true });
const browser = await chromium.launch({ channel: "chrome", headless: true });
const context = await browser.newContext({ viewport: { width: 1440, height: 860 }, locale: "zh-CN" });
const page = await context.newPage();
page.setDefaultTimeout(20000);
const button = (name) => page.getByRole("button", { name, exact: true });
const shot = async (name, locator) => {
  if (locator) await locator.scrollIntoViewIfNeeded();
  await page.screenshot({ path: path.join(out, name + ".png"), animations: "disabled" });
};

try {
  await page.goto(base + "/zh/login");
  await page.getByLabel("演示访问密码", { exact: true }).fill("workflow-staging-demo");
  await button("进入演示").click();
  await button("以此身份进入 →").first().click();
  // The redirected GET can arrive before the app finishes committing the demo session.
  // Navigate to the intended screen after the cookie has been issued.
  assert((await context.cookies()).some(cookie => cookie.name === "mm_session"));
  await page.goto(base + "/zh/internal/targets/new", { waitUntil: "domcontentloaded" });
  await page.locator("#code_name").waitFor();
  await page.locator("#code_name").fill("Project Orchid");
  await page.locator("#legal_name").fill("演示虚构主体兰花设备有限公司");
  await page.locator("#sector").selectOption("machinery");
  await page.locator("#province").selectOption("浙江");
  await page.locator("#founded_year").fill("2012");
  await page.locator("#employees").fill("42");
  await button("保存").click();
  await page.waitForURL(/\/zh\/internal\/targets\/\d+$/);
  const mandate = await page.url();
  await page.goto(mandate + "/teaser-studio");
  await shot("01-studio");
  await page.locator('select[name="kind"]').selectOption("tax");
  await page.locator('input[type="file"]').setInputFiles(
    [2023, 2024, 2025].map(year => path.join(root, "demo_packages/project-orchid", `A100000-${year}.pdf`))
  );
  await button("批量上传至隔离区").click();
  await button("批量扫描并提取").waitFor();
  await shot("02-quarantine", button("批量扫描并提取"));
  await button("批量扫描并提取").click();
  const review = page.getByRole("link", { name: /刷新并查看提取结果/ });
  await review.waitFor({ timeout: 240000 });
  assert.equal(await page.locator("[data-process-progress]").textContent(), "3 / 3");
  assert.deepEqual(await page.locator("[data-document-result]").allTextContents(),
    ["处理完成", "处理完成", "处理完成"]);
  await shot("03-processed", review);
  await review.click();
  const rowFor = (metric) => page.getByRole("row")
    .filter({ has: page.getByRole("cell", { name: "2025", exact: true }) })
    .filter({ has: page.getByRole("cell", { name: metric, exact: true }) });
  const revenue = rowFor("营业收入");
  assert.match(await revenue.textContent(), /126/);
  await shot("04-evidence", revenue);
  await revenue.getByRole("button", { name: "确认此数值", exact: true }).click();
  const profit = rowFor("净利润");
  assert.match(await profit.textContent(), /12\.8/);
  await profit.getByRole("button", { name: "确认此数值", exact: true }).click();
  await shot("05-confirmed", rowFor("净利润"));
  await button("生成中英文草稿").click();
  await page.waitForURL(url => url.pathname.endsWith("/teaser-studio") && url.searchParams.has("msg"));
  assert.equal(await page.locator("article.teaser").count(), 2);
  const downloads = await page.getByRole("link", { name: "导出 PDF", exact: true }).all();
  assert.equal(downloads.length, 2);
  await shot("06-drafts", downloads[0]);
  const exportedLanguages = [];
  for (const link of downloads) {
    const pending = page.waitForEvent("download");
    await link.click();
    const download = await pending;
    const language = download.suggestedFilename().match(/-(zh|en)-v\d+\.pdf$/)?.[1];
    assert(language, download.suggestedFilename());
    exportedLanguages.push(language);
    await download.saveAs(path.join(out, `project-orchid-${language}.pdf`));
  }
  assert.deepEqual(exportedLanguages.sort(), ["en", "zh"]);
  const mobile = await browser.newContext({ viewport: { width: 390, height: 844 }, locale: "zh-CN",
    storageState: await context.storageState() });
  const phone = await mobile.newPage();
  await phone.goto(mandate + "/teaser-studio");
  assert.equal(await phone.getByRole("button", { name: "生成中英文草稿" }).count(), 1);
  assert(await phone.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await mobile.close();
  console.log("Browser passed: upload, three real malware scans, extraction, source review, bilingual drafting, two downloads and mobile layout.");
} catch (error) {
  console.error("Failure at", page.url());
  await page.screenshot({ path: path.join(out, "failure.png") }).catch(() => {});
  throw error;
} finally {
  await browser.close();
}
