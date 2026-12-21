// Covers: REQ-SCH-001 REQ-MKT-002
// Functional: a volunteer withdraws, applies again from Discover (issue #59), then accepts the organization's
// offer from My applications (issue #58).
import { expect, test } from "@playwright/test";
import { DESKTOP, H, noSeriousA11yIssues, setLang, shot, signInAs } from "./helpers";

test("withdraw, apply again, then accept the offer, desktop, en", async ({ page, browser }) => {
  await page.setViewportSize(DESKTOP);
  await signInAs(page, "nikhil@seva.demo");
  await setLang(page, "en");
  const shift = (await page.request.get("/api/me/discover").then((r) => r.json()))
    .find((s: any) => s.title === "Smartphone help desk" && !s.my_status);
  const first = await page.request.post(`/api/shifts/${shift.shift_id}/apply`, { data: {}, headers: H }).then((r) => r.json());

  // withdraw from My applications (two steps)
  await page.goto("/applications");
  const card = page.locator(".card").filter({ hasText: "Smartphone help desk" }).filter({ hasText: "submitted" });
  await card.getByRole("button", { name: "Withdraw" }).click();
  await card.getByRole("button", { name: "Yes, continue" }).click();
  await expect(page.locator(".card").filter({ hasText: "Smartphone help desk" }).filter({ hasText: "withdrawn" })).toBeVisible();

  // Discover offers Apply again
  await page.goto("/discover");
  const disc = page.locator(".card").filter({ has: page.getByRole("heading", { name: "Smartphone help desk" }) }).first();
  await expect(disc).toContainText("you: withdrawn");
  await disc.getByRole("button", { name: "Apply" }).click();
  await disc.getByRole("button", { name: "Send application" }).click();
  await expect(disc).toContainText("you: submitted");
  await expect(disc.getByRole("button", { name: "Apply" })).toHaveCount(0);

  // Farah offers the place; Nikhil accepts it from My applications
  const apps = await page.request.get("/api/me/applications").then((r) => r.json());
  const second = apps.find((a: any) => a.shift_id === shift.shift_id && a.status === "submitted");
  expect(second.id).not.toBe(first.application_id);
  const ctx = await browser.newContext();
  const farah = await ctx.newPage();
  await signInAs(farah, "farah@seva.demo");
  const me = await farah.request.get("/api/me").then((r) => r.json());
  await farah.request.post("/api/me/workspace", { data: { workspace: me.staff_workspaces[0].agency_id }, headers: H });
  expect((await farah.request.post(`/api/agency/applications/${second.id}/offer`, { headers: H })).ok()).toBeTruthy();
  await ctx.close();

  await page.goto("/applications");
  const offered = page.locator(".card").filter({ hasText: "The organization offered you a place" });
  await expect(offered.getByRole("button", { name: "Decline" })).toBeVisible();
  await noSeriousA11yIssues(page);
  await shot(page, "applications-offer-desktop-en");
  await offered.getByRole("button", { name: "Accept" }).click();
  await expect(page.locator(".card").filter({ hasText: "Smartphone help desk" }).filter({ hasText: "accepted" })).toBeVisible();
});
