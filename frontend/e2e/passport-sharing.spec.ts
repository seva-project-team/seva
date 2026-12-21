// Covers: REQ-PAS-002 REQ-PAS-003 REQ-UIX-002
// Functional: a volunteer opens a printable certificate, shares only one NGO's hours with a link that someone
// signed out can open, then switches it off. An NGO admin withdraws a certificate with a reason.
import { expect, test } from "@playwright/test";
import { DESKTOP, noHorizontalScroll, noSeriousA11yIssues, PHONE, setLang, shot, signInAs } from "./helpers";

for (const [label, size, lang] of [["desktop", DESKTOP, "en"], ["phone", PHONE, "kn"]] as const) {
  test(`certificate and share link, ${label}, ${lang}`, async ({ page, browser }) => {
    const kn = lang === "kn";
    await page.setViewportSize(size);
    await signInAs(page, "asha@seva.demo");
    await setLang(page, lang);
    await page.goto("/passport");
    await page.getByTestId("passport-records").getByRole("link", { name: kn ? "ಪ್ರಮಾಣಪತ್ರ ನೋಡಿ" : "View certificate" }).first().click();
    const cert = page.getByTestId("certificate");
    await expect(cert).toContainText("SEVA-");
    await expect(page.getByRole("button", { name: kn ? "ಮುದ್ರಿಸಿ ಅಥವಾ PDF ಆಗಿ ಉಳಿಸಿ" : "Print or save as PDF" })).toBeVisible();
    await noHorizontalScroll(page);
    await noSeriousA11yIssues(page);
    await shot(page, `certificate-${label}-${lang}`);

    await page.getByRole("link", { name: kn ? "ಪಾಸ್‌ಪೋರ್ಟ್‌ಗೆ ಹಿಂತಿರುಗಿ" : "Back to Passport" }).click();
    const box = page.getByTestId("share-links");
    const recipient = `Certificate check ${label} ${lang}`;
    await box.getByRole("textbox").fill(recipient);
    await box.getByLabel(/Sahyadri Green Collective/).check();
    await box.getByRole("button", { name: kn ? "ಲಿಂಕ್ ರಚಿಸಿ" : "Create link" }).click();
    const url = (await box.getByTestId("share-url").textContent())!.trim();
    expect(url).toMatch(/\/verify\/[\w-]{20,}$/);
    const qr = box.getByRole("img", { name: kn ? "ಈ ಲಿಂಕ್‌ನ QR ಕೋಡ್" : "QR code for this link" });
    await expect(qr).toBeVisible();
    await expect.poll(() => qr.evaluate((i: HTMLImageElement) => i.complete && i.naturalWidth)).toBeGreaterThan(0);  // really drawn
    await noHorizontalScroll(page);
    await noSeriousA11yIssues(page);
    await shot(page, `share-link-${label}-${lang}`);

    const stranger = await browser.newContext({ viewport: size });  // signed out, another device
    const other = await stranger.newPage();
    await other.goto(url);
    const view = other.getByTestId("verify-view");
    await expect(view).toContainText("Sahyadri Green Collective");
    await expect(view).not.toContainText("Malnad");
    await expect(view).not.toContainText("@");
    await noHorizontalScroll(other);
    await noSeriousA11yIssues(other);
    await shot(other, `verify-${label}-${lang}`);

    const link = box.getByTestId("share-list").getByRole("row").filter({ hasText: recipient });
    await link.getByRole("button", { name: kn ? "ಆಫ್ ಮಾಡಿ" : "Switch off" }).click();
    // The button changes to “Working…” before the server commits the revocation.
    await expect(link.getByText(kn ? "ಆಫ್ ಮಾಡಲಾಗಿದೆ" : "switched off", { exact: true })).toBeVisible();
    await expect(box.getByTestId("share-list").getByRole("button", { name: kn ? "ಆಫ್ ಮಾಡಿ" : "Switch off" })).toHaveCount(0);
    await other.reload();
    await expect(other.getByTestId("verify-closed")).toBeVisible();
    await stranger.close();
  });
}

test("an NGO admin withdraws a certificate with a reason", async ({ page }) => {
  await page.setViewportSize(DESKTOP);
  await signInAs(page, "lakshmi@seva.demo");
  await setLang(page, "en");  // the account remembers the language an earlier test chose
  const me = await page.request.get("/api/me").then((r) => r.json());
  await page.request.post("/api/me/workspace", { data: { workspace: me.staff_workspaces[0].agency_id }, headers: { "X-Seva": "1" } });
  await page.goto("/members");
  const certs = page.getByTestId("org-certificates");
  const first = certs.getByRole("row").filter({ hasText: "Arjun" }).filter({ has: page.getByRole("button", { name: "Withdraw…" }) }).first();
  const number = (await first.getByText(/^SEVA-/).textContent())!;
  const row = certs.getByRole("row").filter({ hasText: number });  // stays the same row once the form opens
  await row.getByRole("button", { name: "Withdraw…" }).click();
  await row.getByLabel("Reason (the volunteer sees this)").fill("Recorded under the wrong volunteer");
  await row.getByRole("button", { name: "Withdraw", exact: true }).click();
  await expect(certs.getByText("Recorded under the wrong volunteer")).toBeVisible();
  await noSeriousA11yIssues(page);
});
