// Covers: REQ-PAS-001 REQ-PAS-005 REQ-UIX-002
// Functional: a demo volunteer opens the Passport and sees verified history from two NGOs, where the time went,
// a month chart that filters the records, and a correction next to the record it replaced.
import { expect, test } from "@playwright/test";
import { DESKTOP, noHorizontalScroll, noSeriousA11yIssues, PHONE, setLang, shot, signInAs } from "./helpers";

for (const [label, size, lang] of [["desktop", DESKTOP, "en"], ["phone", PHONE, "kn"]] as const) {
  test(`passport with demo history, ${label}, ${lang}`, async ({ page }) => {
    const kn = lang === "kn";
    await page.setViewportSize(size);
    await signInAs(page, "asha@seva.demo");
    await setLang(page, lang);
    await page.goto("/passport");
    const totals = page.getByTestId("passport-totals");
    await expect(totals).toContainText("Malnad Learning Trust");
    await expect(totals).toContainText("Sahyadri Green Collective");
    await expect(page.getByTestId("passport-causes")).toContainText(kn ? "ಪರಿಸರ" : "environment");
    await expect(page.getByTestId("passport-skills")).toContainText(kn ? "ಬೋಧನೆ" : "teaching");
    const table = page.getByTestId("passport-records");
    await expect(table).toContainText(kn ? "ತಿದ್ದುಪಡಿಯಿಂದ ಬದಲಾಯಿಸಲಾಗಿದೆ" : "Replaced by a correction");
    const all = await table.getByRole("row").count();
    await page.locator(".chart .hit").last().click(); // this month
    await expect.poll(() => table.getByRole("row").count()).toBeLessThan(all);
    await page.getByRole("button", { name: kn ? "ಎಲ್ಲಾ ತಿಂಗಳುಗಳನ್ನು ತೋರಿಸಿ" : "Show all months" }).click();
    await expect(table.getByRole("row")).toHaveCount(all);
    await noHorizontalScroll(page);
    await noSeriousA11yIssues(page);
    await shot(page, `passport-${label}-${lang}`);
  });
}
