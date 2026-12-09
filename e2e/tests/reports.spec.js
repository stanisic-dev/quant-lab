// @ts-check
const { test, expect } = require("@playwright/test");

const PAGES = [
  "/index.html",
  "/reports/donchian-prereg.html",
  "/reports/sma-overfit.html",
  "/reports/momentum-walkforward.html",
];
const WIDTHS = [360, 390, 768, 1024, 1440, 1920];
const THEMES = ["dark", "light"];

for (const path of PAGES) {
  for (const theme of THEMES) {
    test(`${path} renders cleanly in ${theme} at every width`, async ({ page }) => {
      const problems = [];
      page.on("console", (m) => m.type() === "error" && problems.push(m.text()));
      page.on("pageerror", (e) => problems.push(String(e)));
      page.on("requestfailed", (r) => problems.push(`failed ${r.url()}`));
      page.on("response", (r) => r.status() >= 400 && problems.push(`${r.status()} ${r.url()}`));
      await page.addInitScript((t) => localStorage.setItem("ql-theme", t), theme);
      for (const w of WIDTHS) {
        await page.setViewportSize({ width: w, height: 900 });
        await page.goto(path);
        await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
        const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
        expect(overflow, `horizontal scroll at ${w}px`).toBeLessThanOrEqual(0);
        // nothing sticks out of its card
        const escaped = await page.evaluate(() => {
          const bad = [];
          for (const el of document.querySelectorAll(".panel, .kpi, .hero, .card")) {
            const r = el.getBoundingClientRect();
            if (r.right > window.innerWidth + 0.5 || r.left < -0.5) bad.push(el.className);
          }
          return bad;
        });
        expect(escaped, `elements outside the viewport at ${w}px`).toEqual([]);
        // KPI values never wrap onto two lines
        const wrapped = await page.evaluate(() =>
          [...document.querySelectorAll(".kpi .v, .kpi .k, .panel h2, .chip, .pill")]
            .filter((e) => e.getClientRects().length > 1 || e.scrollWidth > e.clientWidth + 1)
            .map((e) => e.textContent));
        expect(wrapped, `wrapped or clipped labels at ${w}px`).toEqual([]);
      }
      expect(problems).toEqual([]);
    });
  }
}

test("report charts draw, react to hover and survive a theme switch", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/reports/sma-overfit.html");
  for (const id of ["c-eq", "c-dd", "c-r", "c-x", "c-sw"]) {
    await expect(page.locator(`#${id} svg`)).toHaveCount(1);
    expect(await page.locator(`#${id} svg path, #${id} svg rect, #${id} svg circle`).count()).toBeGreaterThanOrEqual(2);
  }
  const box = await page.locator("#c-eq svg").boundingBox();
  await page.mouse.move(box.x + box.width * 0.6, box.y + box.height / 2);
  await expect(page.locator("#c-eq .tip")).toHaveCSS("opacity", "1");
  await expect(page.locator("#c-eq .tip")).toContainText("equity");
  const before = await page.evaluate(() => document.documentElement.dataset.theme);
  await page.getByRole("button", { name: "Toggle colour theme" }).click();
  const after = await page.evaluate(() => document.documentElement.dataset.theme);
  expect(after).not.toBe(before);
  await expect(page.locator("#c-eq svg")).toHaveCount(1);
  await page.reload();
  expect(await page.evaluate(() => document.documentElement.dataset.theme)).toBe(after);
});

test("verdicts match the story of each demo", async ({ page }) => {
  await page.goto("/reports/sma-overfit.html");
  await expect(page.locator(".verdict")).toHaveClass(/bad/);
  await expect(page.locator(".warn.bad").first()).toBeVisible();
  await page.goto("/reports/donchian-prereg.html");
  await expect(page.getByText("SHA-256 of the locked plan")).toBeVisible();
  await expect(page.getByText("1 time", { exact: true })).toBeVisible();
  await page.goto("/reports/momentum-walkforward.html");
  expect(await page.locator("table tbody tr").count()).toBeGreaterThan(5);
});

test("landing page links every report", async ({ page }) => {
  await page.goto("/index.html");
  const links = page.locator("a.card");
  await expect(links).toHaveCount(3);
  for (const href of await links.evaluateAll((as) => as.map((a) => a.getAttribute("href")))) {
    const r = await page.request.get(href);
    expect(r.status()).toBe(200);
  }
});
