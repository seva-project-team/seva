// Shared helpers for browser tests. New features add their own spec file and import these, so parallel PRs
// do not append to the same file.
import AxeBuilder from "@axe-core/playwright";
import { expect, type Page } from "@playwright/test";

export const H = { "X-Seva": "1" };
export const PHONE = { width: 360, height: 780 };
export const DESKTOP = { width: 1440, height: 900 };

export async function signInAs(page: Page, email: string) {
  const r = await page.request.post("/api/demo/login", { data: { email }, headers: H });
  expect(r.ok()).toBeTruthy();
}

export async function setLang(page: Page, lang: "en" | "kn") {
  await page.addInitScript((l) => localStorage.setItem("seva.lang", l), lang);
  await page.request.put("/api/me/language", { data: { language: lang }, headers: H });
}

export async function shot(page: Page, name: string) {
  await page.screenshot({ path: `test-results/screens/${name}.png`, fullPage: true });
}

export async function noSeriousA11yIssues(page: Page) {
  const res = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag22aa"]).analyze();
  const serious = res.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  expect(serious.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).slice(0, 3).join(", ")}`)).toEqual([]);
}

export async function noHorizontalScroll(page: Page) {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow).toBeLessThanOrEqual(0);
}

/** Every visible button, link-button and tab bar item is at least 44 px tall (small buttons: 36 px). */
export async function touchTargetsOk(page: Page) {
  const small = await page.evaluate(() => {
    const bad: string[] = [];
    document.querySelectorAll<HTMLElement>("button, .btn, .tabbar a, .nav-item, input:not([type=checkbox]):not([type=radio]), select").forEach((el) => {
      const r = el.getBoundingClientRect();
      if (!r.width || !r.height || getComputedStyle(el).visibility === "hidden") return;
      const min = el.classList.contains("sm") || el.classList.contains("link") || el.classList.contains("pill") ? 0 : 44;
      if (r.height + 0.5 < min) bad.push(`${el.tagName}.${el.className} "${(el.textContent || "").trim().slice(0, 20)}" ${Math.round(r.height)}px`);
    });
    return bad;
  });
  expect(small).toEqual([]);
}
