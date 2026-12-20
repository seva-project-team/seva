// Covers: REQ-PRV-001 REQ-UIX-002
// Functional (issue #44): a volunteer reads, in plain words, what an organization receives and what it never does.
import { expect, test } from "@playwright/test";
import { DESKTOP, noHorizontalScroll, noSeriousA11yIssues, PHONE, setLang, shot, signInAs } from "./helpers";

for (const [label, size, lang] of [["desktop", DESKTOP, "en"], ["phone", PHONE, "kn"]] as const) {
  test(`privacy share preview, ${label}, ${lang}`, async ({ page }) => {
    const kn = lang === "kn";
    await page.setViewportSize(size);
    await signInAs(page, "meena@seva.demo");
    await setLang(page, lang);
    await page.goto("/privacy");
    const box = page.getByTestId("share-preview");
    await expect(box).toContainText(kn ? "ಕನ್ನಡ" : "Kannada");
    await expect(box).not.toContainText("display_name");
    await expect(page.getByTestId("never-shared")).toContainText(kn ? "ಫೋನ್ ಸಂಖ್ಯೆ" : "Phone number");
    await noHorizontalScroll(page);
    await noSeriousA11yIssues(page);
    await shot(page, `share-preview-${label}-${lang}`);
  });
}
