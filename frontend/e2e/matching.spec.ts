// Covers: REQ-MKT-003 REQ-UIX-002
// Functional: a coordinator opens an open shift and sees suggested volunteers, best first, with the reasons
// for each and marketplace people kept anonymous (issue #35).
import { expect, test } from "@playwright/test";
import { DESKTOP, H, noHorizontalScroll, noSeriousA11yIssues, PHONE, setLang, shot, signInAs } from "./helpers";

for (const [label, size, lang] of [["desktop", DESKTOP, "en"], ["phone", PHONE, "kn"]] as const) {
  test(`suggested volunteers for a shift, ${label}, ${lang}`, async ({ page }) => {
    const kn = lang === "kn";
    await page.setViewportSize(size);
    await signInAs(page, "lakshmi@seva.demo");
    await setLang(page, lang);
    const me = await page.request.get("/api/me").then((r) => r.json());
    await page.request.post("/api/me/workspace", { data: { workspace: me.staff_workspaces[0].agency_id }, headers: H });
    const ov = await page.request.get("/api/agency/overview").then((r) => r.json());
    await page.goto(`/shifts/${ov.upcoming[0].shift_id}`);
    const box = page.getByTestId("suggested-volunteers");
    await expect(box.getByRole("heading", { name: kn ? "ಸೂಚಿಸಿದ ಸ್ವಯಂಸೇವಕರು" : "Suggested volunteers" })).toBeVisible();
    const cards = box.locator("li.card");
    await expect(cards.first()).toContainText(kn ? "ಗಣಿತ ಕೌಶಲ್ಯ ಇದೆ" : "has maths");
    expect(await cards.count()).toBeGreaterThanOrEqual(3);
    await expect(box).toContainText(kn ? "ಅವರು ಒಪ್ಪಿದಾಗ ಹಂಚಲಾಗುತ್ತದೆ" : "shared when they accept");
    await noHorizontalScroll(page);
    await noSeriousA11yIssues(page);
    await shot(page, `matching-${label}-${lang}`);
  });
}
