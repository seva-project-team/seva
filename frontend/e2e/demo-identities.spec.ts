// Covers: REQ-UIX-002
// Functional: on a phone the demo identities on the sign-in page fit the screen: every Use button is fully
// visible without scrolling sideways, in English and Kannada, and pressing one signs that person in.
import { expect, test } from "@playwright/test";
import { noHorizontalScroll, noSeriousA11yIssues, PHONE, shot } from "./helpers";

for (const [label, size, lang] of [["phone", PHONE, "en"], ["small phone", { width: 320, height: 640 }, "kn"]] as const) {
  test(`demo identities fit a ${label}, ${lang}`, async ({ page }) => {
    await page.setViewportSize(size);
    await page.addInitScript((l) => localStorage.setItem("seva.lang", l), lang);
    await page.goto("/");
    const list = page.getByTestId("demo-identities");
    await expect(list.locator("tbody tr").first()).toBeVisible();
    // the table must not scroll sideways inside its card (that is what hid the buttons)
    const wrap = list.locator("xpath=..");
    expect(await wrap.evaluate((el) => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1);
    const buttons = list.getByRole("button");
    const n = await buttons.count();
    expect(n).toBeGreaterThan(3);
    for (let i = 0; i < n; i++) {
      const box = (await buttons.nth(i).boundingBox())!;
      expect(box.x).toBeGreaterThanOrEqual(0);
      expect(box.x + box.width).toBeLessThanOrEqual(size.width);
    }
    await noHorizontalScroll(page);
    await noSeriousA11yIssues(page);
    await list.scrollIntoViewIfNeeded();
    await shot(page, `demo-identities-${label.replace(" ", "-")}-${lang}`);
    if (lang === "en") {
      await list.locator("tr").filter({ hasText: "asha@seva.demo" }).getByRole("button").click();
      await expect(page).toHaveURL(/\/discover/);
    }
  });
}
