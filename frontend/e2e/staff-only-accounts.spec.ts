// Covers: REQ-IDN-004 REQ-UIX-002
// Functional (issue #42): an NGO admin with no volunteer profile opens the personal pages and gets an explanation,
// not an error.
import { expect, test } from "@playwright/test";
import { DESKTOP, H, noSeriousA11yIssues, PHONE, setLang, signInAs } from "./helpers";

for (const [label, size, lang] of [["desktop", DESKTOP, "en"], ["phone", PHONE, "kn"]] as const) {
  test(`staff-only account on personal pages, ${label}, ${lang}`, async ({ page }) => {
    const kn = lang === "kn";
    await page.setViewportSize(size);
    await signInAs(page, "farah@seva.demo");
    await setLang(page, lang);
    await page.request.post("/api/me/workspace", { data: { workspace: "personal" }, headers: H });
    await page.goto("/profile");
    await expect(page.getByTestId("no-profile")).toContainText(kn ? "ಸ್ವಯಂಸೇವಕ ಪ್ರೊಫೈಲ್ ಇಲ್ಲ" : "no volunteer profile");
    await noSeriousA11yIssues(page);
    await page.goto("/discover");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await expect(page.getByRole("alert")).toHaveCount(0);
  });
}
