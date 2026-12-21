// Covers: REQ-INS-004 REQ-INS-003 REQ-PAS-006 REQ-UIX-002
// Functional: a volunteer shares an activity, someone without an account opens the link (with a proper link preview),
// the volunteer makes a card for a share link, and an NGO admin makes a monthly impact card.
import { expect, test } from "@playwright/test";
import { DESKTOP, H, noHorizontalScroll, noSeriousA11yIssues, PHONE, setLang, shot, signInAs } from "./helpers";

for (const [label, size, lang] of [["desktop", DESKTOP, "en"], ["phone", PHONE, "kn"]] as const) {
  test(`volunteer shares an activity and their hours, ${label}, ${lang}`, async ({ page, browser }) => {
    const kn = lang === "kn";
    await page.setViewportSize(size);
    await signInAs(page, "asha@seva.demo");
    await setLang(page, lang);
    await page.goto("/discover");
    const first = page.getByTestId("share-activity").first();
    await first.click();
    const card = page.getByTestId("activity-card");
    await expect(card.getByLabel(kn ? "ಕಾರ್ಡ್ ಮುನ್ನೋಟ" : "Card preview")).toBeVisible();
    const link = (await card.locator("p.small.muted").textContent())!.match(/https?:\/\/\S+\/o\/[0-9a-f-]{36}/)![0];
    await noHorizontalScroll(page);
    await shot(page, `share-activity-${label}-${lang}`);

    // someone with no account opens the shared link
    const anon = await browser.newContext({ viewport: size });
    const visitor = await anon.newPage();
    const html = await (await visitor.request.get(link)).text();
    expect(html).toContain('property="og:title"');
    expect(html).not.toMatch(/Reading room|Community hall|B library/);
    await visitor.goto(link);
    await expect(visitor.getByTestId("public-activity")).toBeVisible();
    await expect(visitor.getByRole("link", { name: "Create an account to apply" })).toBeVisible();
    await noSeriousA11yIssues(visitor);
    await anon.close();

    // a volunteer's card comes from one of their share links (REQ-PAS-006)
    await page.goto("/passport");
    const links = page.getByTestId("share-links");
    await links.getByRole("button", { name: kn ? "ಲಿಂಕ್ ರಚಿಸಿ" : "Create link" }).click();
    const made = page.getByTestId("share-made");
    const shareUrl = (await made.getByTestId("share-url").textContent())!;
    await made.getByRole("button", { name: kn ? "ಹಂಚಿಕೆ ಕಾರ್ಡ್ ಮಾಡಿ" : "Make a share card" }).click();
    const preview = made.getByTestId("milestone-card");
    await expect(preview).toContainText("Asha");
    await expect(preview).toContainText(shareUrl);
    await noHorizontalScroll(page);
    await noSeriousA11yIssues(page);
    await shot(page, `share-milestone-${label}-${lang}`);
  });
}

test("NGO admin makes a monthly impact card", async ({ page }) => {
  await page.setViewportSize(PHONE);
  await signInAs(page, "lakshmi@seva.demo");
  await setLang(page, "en");
  const me = await (await page.request.get("/api/me")).json();
  await page.request.post("/api/me/workspace", { data: { workspace: me.staff_workspaces[0].agency_id }, headers: H });
  await page.goto("/insights");
  const impact = page.getByTestId("impact-share");
  await expect(impact).toContainText("never shown as an exact number");
  const months = impact.locator("select option");
  // find a month with verified hours (the seeded history covers recent months)
  for (let i = 0; i < (await months.count()); i++) {
    await impact.locator("select").selectOption({ index: i });
    await expect(impact.getByTestId("impact-card").or(impact.getByText("No verified hours in this month yet."))).toBeVisible();
    if (await impact.getByTestId("impact-card").count()) break;
  }
  await expect(impact.getByTestId("impact-card")).toContainText(/volunteers/);
  await noHorizontalScroll(page);
  await noSeriousA11yIssues(page);
  await shot(page, "share-impact-phone-en");
});
