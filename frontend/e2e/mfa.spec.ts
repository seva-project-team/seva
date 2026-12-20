// Covers: REQ-IDN-004
// Functional: an admin turns on two-step sign-in, and the next sign-in asks for the second factor.
import { expect, test } from "@playwright/test";
import { DESKTOP, H, noHorizontalScroll, noSeriousA11yIssues, PHONE, setLang, shot, signInAs } from "./helpers";

const REVIEWER = "reviewer@seva.demo"; // a platform admin no other browser test signs in as

for (const [label, size, lang] of [["desktop", DESKTOP, "en"], ["phone", PHONE, "kn"]] as const) {
  test(`two-step sign-in for an admin, ${label}, ${lang}`, async ({ browser }) => {
    const kn = lang === "kn";
    const first = await (await browser.newContext({ viewport: size })).newPage();
    await signInAs(first, REVIEWER);
    await setLang(first, lang);
    await first.goto("/privacy");
    await expect(first.getByTestId("mfa-nudge")).toBeVisible();
    const card = first.getByTestId("two-step");
    await card.getByRole("button", { name: kn ? "ಎರಡು-ಹಂತದ ಸೈನ್ ಇನ್ ಹೊಂದಿಸಿ" : "Set up two-step sign-in" }).click();
    await expect(card.getByTestId("totp-secret")).toBeVisible();
    await card.getByRole("button", { name: kn ? "ಪ್ರಸ್ತುತ ಕೋಡ್ ತೋರಿಸಿ" : "Show the current code" }).click();
    const code = (await card.getByTestId("demo-totp").textContent())!;
    await card.getByLabel(kn ? "ನಿಮ್ಮ ದೃಢೀಕರಣ ಆ್ಯಪ್‌ನ ಕೋಡ್" : "Code from your authenticator app").fill(code);
    await card.getByRole("button", { name: kn ? "ಆನ್ ಮಾಡಿ" : "Turn on" }).click();
    const recovery = card.getByTestId("recovery-codes");
    await expect(recovery.locator("li")).toHaveCount(8);
    const spare = (await recovery.locator("code").first().textContent())!;
    await noHorizontalScroll(first);
    await noSeriousA11yIssues(first);
    await shot(first, `mfa-setup-${label}-${lang}`);
    await expect(first.getByTestId("mfa-nudge")).toHaveCount(0);

    // a new browser: password (here, demo sign-in) is not enough
    const second = await (await browser.newContext({ viewport: size })).newPage();
    await signInAs(second, REVIEWER);
    await setLang(second, lang);
    await second.goto("/platform");
    const challenge = second.getByTestId("mfa-challenge");
    await expect(challenge).toBeVisible();
    expect((await second.request.get("/api/platform/agencies")).status()).toBe(401);
    await noHorizontalScroll(second);
    await noSeriousA11yIssues(second);
    await shot(second, `mfa-challenge-${label}-${lang}`);
    await challenge.getByRole("button", { name: kn ? "ಮರುಪಡೆಯುವ ಕೋಡ್ ಬಳಸಿ" : "Use a recovery code" }).click();
    await challenge.getByLabel(kn ? "ಮರುಪಡೆಯುವ ಕೋಡ್" : "Recovery code").fill(spare);
    await challenge.getByRole("button", { name: kn ? "ಮುಂದುವರಿಸಿ" : "Continue" }).click();
    await expect(challenge).toHaveCount(0);
    await expect(second.getByRole("heading", { level: 1 })).toBeVisible();
    expect((await second.request.get("/api/platform/agencies")).ok()).toBeTruthy();

    // leave the account as we found it: a fresh code (next 30-second step) turns it off
    await second.request.post("/api/demo/clock", { data: { seconds: 30 }, headers: H });
    const fresh = (await second.request.get("/api/auth/mfa/demo-code").then((r) => r.json())).code;
    expect((await second.request.post("/api/auth/mfa/off", { data: { code: fresh }, headers: H })).ok()).toBeTruthy();
  });
}
