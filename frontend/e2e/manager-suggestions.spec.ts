// Covers: REQ-AGT-010 REQ-SKL-005
// Functional: the Manager suggests the better-performing wording from (simulated) reply data; the admin accepts,
// sees the accept rate per lane, and rolls it back.
import { expect, test } from "@playwright/test";
import { DESKTOP, H, noHorizontalScroll, noSeriousA11yIssues, PHONE, setLang, shot, signInAs } from "./helpers";

for (const [label, size, lang] of [["desktop", DESKTOP, "en"], ["phone", PHONE, "kn"]] as const) {
  test(`Manager suggestion from reply rates, ${label}, ${lang}`, async ({ page }) => {
    const kn = lang === "kn";
    await page.setViewportSize(size);
    await signInAs(page, "farah@seva.demo");
    await setLang(page, lang);
    const me = await page.request.get("/api/me").then((r) => r.json());
    await page.request.post("/api/me/workspace", { data: { workspace: me.staff_workspaces[0].agency_id }, headers: H });
    expect((await page.request.post("/api/demo/reply-evidence", { headers: H })).ok()).toBeTruthy();

    await page.goto("/decisions");
    const box = page.getByTestId("manager-suggestions");
    await box.getByRole("button", { name: kn ? "ಈಗ ಮ್ಯಾನೇಜರ್‌ನನ್ನು ಕೇಳಿ" : "Ask the Manager now" }).click();
    const card = box.locator("article").first();
    await expect(card).toContainText("70%");
    await noHorizontalScroll(page);
    await noSeriousA11yIssues(page);
    await shot(page, `manager-suggestion-${label}-${lang}`);

    await card.getByRole("button", { name: kn ? "ಸ್ವೀಕರಿಸಿ" : "Accept" }).click();
    await expect(box.getByTestId("suggestion-rates")).toBeVisible();
    await box.getByRole("button", { name: kn ? "ಹಿಂದಿನದಕ್ಕೆ ಮರಳಿ" : "Roll back" }).first().click();
    await expect(box.getByRole("button", { name: kn ? "ಹಿಂದಿನದಕ್ಕೆ ಮರಳಿ" : "Roll back" })).toHaveCount(0);
    await noSeriousA11yIssues(page);

    // leave Tunga's invitation wording as the seed had it (the platform version)
    for (let i = 0; i < 5; i++) {
      const r = await page.request.post("/api/agency/settings/skills/volunteer_invitation/rollback", { headers: H });
      if (!r.ok()) break;
    }
  });
}
