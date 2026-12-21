// Covers: REQ-LRN-002 REQ-LRN-009 REQ-LRN-010 REQ-UIX-002
// Functional (ADR-030): an NGO admin reads what the learning loop tried and why, runs a cycle, and pauses it.
import { expect, test } from "@playwright/test";
import { DESKTOP, H, noHorizontalScroll, noSeriousA11yIssues, PHONE, setLang, shot, signInAs } from "./helpers";

for (const [label, size, lang] of [["desktop", DESKTOP, "en"], ["phone", PHONE, "kn"]] as const) {
  test(`learning loop timeline, ${label}, ${lang}`, async ({ page }) => {
    const kn = lang === "kn";
    await page.setViewportSize(size);
    await signInAs(page, "lakshmi@seva.demo");
    await setLang(page, lang);
    const me = await (await page.request.get("/api/me")).json();
    await page.request.post("/api/me/workspace", { data: { workspace: me.staff_workspaces[0].agency_id }, headers: H });
    await page.goto("/learning");
    await expect(page.getByRole("heading", { name: kn ? "ಕಲಿಕೆ" : "Learning", level: 1 })).toBeVisible();
    const timeline = page.locator(".lrn-timeline");
    // the seeded history shows an adoption, an automatic rollback and a change the hard limits refused
    await expect(timeline.locator('[data-status="adopted"]').first()).toBeVisible();
    await expect(timeline.locator('[data-status="rolled_back"]').first()).toContainText(kn ? "ತಾನಾಗಿಯೇ ಹಿಂತೆಗೆಯಲಾಗಿದೆ" : "Rolled back automatically");
    await expect(timeline).toContainText(kn ? "ಕಠಿಣ ಮಿತಿಗಳು" : "Blocked by the hard limits");
    await expect(page.locator("main")).toContainText(kn ? "ಅನುಕರಿಸಿದ ಸ್ವಯಂಸೇವಕರು" : "Simulated volunteers");
    if (!kn) {
      const before = await timeline.locator("li").count();
      await page.getByRole("button", { name: "Run a learning cycle" }).click();
      await expect.poll(async () => timeline.locator("li").count()).toBeGreaterThanOrEqual(before);
      await page.getByRole("button", { name: "Pause learning" }).click();
      await expect(page.locator("main")).toContainText("Learning is paused");
      await expect(page.getByRole("button", { name: "Run a learning cycle" })).toBeDisabled();
      await page.getByRole("button", { name: "Resume learning" }).click();
      await expect(page.getByRole("button", { name: "Run a learning cycle" })).toBeEnabled();
    }
    await noHorizontalScroll(page);
    await noSeriousA11yIssues(page);
    await shot(page, `learning-${label}-${lang}`);
  });
}
