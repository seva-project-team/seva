// Covers: REQ-UIX-007 REQ-UIX-002
// Functional: the front page shows what the AI helpers do, in plain words: headline, an example activity feed,
// three "How it works" steps and the trust line. Desktop and phone, English and Kannada, no sign-in.
import { expect, test } from "@playwright/test";
import { DESKTOP, noHorizontalScroll, noSeriousA11yIssues, PHONE, shot } from "./helpers";

for (const [label, size, lang] of [["desktop", DESKTOP, "en"], ["phone", PHONE, "kn"]] as const) {
  test(`landing page explains the helpers, ${label}, ${lang}`, async ({ page }) => {
    const kn = lang === "kn";
    await page.setViewportSize(size);
    await page.addInitScript((l) => localStorage.setItem("seva.lang", l), lang);
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(
      kn ? "ನಿಮ್ಮ ಸ್ವಯಂಸೇವಕ ತಂಡ, ನೀವೇ ನಿಯಂತ್ರಿಸುವ AI ಸಹಾಯಕರಿಂದ ನಡೆಸಲ್ಪಡುತ್ತದೆ."
        : "Your volunteer team, run by AI helpers you stay in charge of.");
    const feed = page.getByTestId("agent-feed");
    await expect(feed.locator("li")).toHaveCount(4);
    await expect(feed).toContainText(kn ? "ಉದಾಹರಣೆ" : "Example"); // the feed is labelled as an example
    await expect(feed).toContainText(kn ? "ನಿಮಗಾಗಿ ಕಾಯುತ್ತಿದೆ" : "Waiting for you");
    await expect(page.getByTestId("how-it-works").locator("li")).toHaveCount(3);
    await expect(page.getByTestId("trust-line")).toContainText(kn ? "ಅನುಮತಿಯಿಲ್ಲದೆ" : "without your permission");
    await expect(page.getByText("agentic", { exact: false })).toHaveCount(0); // plain words, no jargon
    await expect(page.getByRole("button", { name: kn ? "ಕೋಡ್ ಕಳುಹಿಸಿ" : "Send code" })).toBeVisible(); // sign-in still there
    await noHorizontalScroll(page);
    await noSeriousA11yIssues(page);
    await shot(page, `landing-${label}-${lang}`);
  });
}
