// Covers: REQ-NGO-006 REQ-UIX-002
// Functional (ADR-025, ADR-031): the platform reviewer runs the discovery agent, approves first messages one at a
// time (simulated), one organization says "don't contact us again", and another starts a pre-filled registration.
import { expect, test } from "@playwright/test";
import { DESKTOP, noHorizontalScroll, noSeriousA11yIssues, PHONE, setLang, shot, signInAs } from "./helpers";

test("reviewer approves first messages; one NGO declines, one registers", async ({ page, browser }) => {
  await page.setViewportSize(DESKTOP);
  await signInAs(page, "reviewer@seva.demo");
  await setLang(page, "en");
  await page.goto("/platform");
  await page.getByRole("tab", { name: "Find NGOs" }).click();
  const panel = page.getByTestId("discovery");
  await expect(panel).toContainText("no message ever leaves Seva");
  await panel.getByRole("button", { name: "Find organizations" }).click();
  await expect(panel.getByTestId("skipped")).toContainText("Already on Seva");
  const waiting = panel.locator('[data-testid="prospect"][data-status="proposed"]');
  await expect(waiting.first()).toContainText("Why the agent suggests it");
  expect(await waiting.count()).toBeGreaterThanOrEqual(2);
  await noSeriousA11yIssues(page);
  await shot(page, "discovery-proposals-desktop-en");

  const approve = async () => {
    const card = panel.locator('[data-testid="prospect"][data-status="proposed"]').first();
    const name = (await card.locator("h3").textContent())!;
    await card.getByRole("button", { name: "Approve and send (simulated)" }).click();
    await card.getByRole("button", { name: "Yes, continue" }).click();
    const sent = panel.locator('[data-testid="prospect"][data-status="sent"]', { hasText: name });
    await expect(sent.getByTestId("sent-message")).toContainText("/ngo-invite/");
    const href = (await sent.getByTestId("open-invite").getAttribute("href"))!;
    await panel.locator("select").selectOption("proposed");
    return { name, href };
  };

  // 1. an organization opens its link without an account and says no
  const first = await approve();
  const anon = await browser.newContext({ viewport: PHONE });
  const ngo = await anon.newPage();
  await ngo.goto(first.href);
  await expect(ngo.getByTestId("ngo-invite")).toContainText(first.name);
  await noSeriousA11yIssues(ngo);
  await shot(ngo, "discovery-invite-phone-en");
  await ngo.getByRole("button", { name: "No thanks, don't contact us again" }).click();
  await ngo.getByRole("button", { name: "Yes, continue" }).click();
  await expect(ngo.locator("main")).toContainText("will not contact your organization again");
  await anon.close();

  // 2. another says yes: registration starts filled in from the registry
  const second = await approve();
  const nik = await browser.newContext({ viewport: PHONE });
  const nikhil = await nik.newPage();
  await signInAs(nikhil, "nikhil@seva.demo");
  await setLang(nikhil, "en");
  await nikhil.goto(second.href);
  await nikhil.getByRole("link", { name: "Register with these details" }).click();
  await expect(nikhil.getByTestId("invite-prefill")).toBeVisible();
  await expect(nikhil.getByLabel("Organization name")).toHaveValue(second.name);
  await nikhil.getByRole("button", { name: "Save and continue" }).click();
  await expect(nikhil.getByLabel("Registration number")).toHaveValue(/^FIC-KA-/);
  await noHorizontalScroll(nikhil);
  await shot(nikhil, "discovery-register-phone-en");
  await nik.close();

  await page.reload();
  await page.getByRole("tab", { name: "Find NGOs" }).click();
  await panel.locator("select").selectOption("all");
  await expect(panel.locator('[data-testid="prospect"][data-status="declined"]', { hasText: first.name })).toBeVisible();
  await expect(panel.locator('[data-testid="prospect"][data-status="registering"]', { hasText: second.name })).toBeVisible();
  await expect(panel).toContainText("Do-not-contact list (1)");
});

test("discovery screen in Kannada on a phone", async ({ page }) => {
  await page.setViewportSize(PHONE);
  await signInAs(page, "reviewer@seva.demo");
  await setLang(page, "kn");
  await page.goto("/platform");
  await page.getByRole("tab", { name: "ಸಂಸ್ಥೆಗಳನ್ನು ಹುಡುಕಿ (ಏಜೆಂಟ್)" }).click();
  await expect(page.getByTestId("discovery")).toContainText("ಅನುಕರಣೆ");
  await noHorizontalScroll(page);
  await noSeriousA11yIssues(page);
  await shot(page, "discovery-phone-kn");
});
