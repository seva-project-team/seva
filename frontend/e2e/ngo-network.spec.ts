// Covers: REQ-NGO-009 REQ-UIX-002
// Functional: two NGO admins connect only when both agree, see each other's public activities, co-host one, and
// either side can end it. A coordinator can look but not act. The public activity page names the co-host.
import { expect, test, type Page } from "@playwright/test";
import { DESKTOP, H, noHorizontalScroll, noSeriousA11yIssues, PHONE, setLang, shot, signInAs } from "./helpers";

async function openNetwork(page: Page, email: string, lang: "en" | "kn" = "en") {
  await signInAs(page, email);
  await setLang(page, lang);
  const me = await page.request.get("/api/me").then((r) => r.json());
  await page.request.post("/api/me/workspace", { data: { workspace: me.staff_workspaces[0].agency_id }, headers: H });
  await page.goto("/network");
  return page.getByTestId("network");
}

test("NGO network: accept, connect, co-host and disconnect, desktop, en", async ({ page }) => {
  await page.setViewportSize(DESKTOP);
  // Lakshmi answers the seeded request from Sahyadri Green and sees its public activities
  let net = await openNetwork(page, "lakshmi@seva.demo");
  const incoming = net.getByTestId("incoming").filter({ hasText: "Sahyadri Green" });
  await expect(incoming).toBeVisible();
  await incoming.getByRole("button", { name: "Accept" }).click();
  const sahyadri = net.getByTestId("partner").filter({ hasText: "Sahyadri Green" });
  await expect(sahyadri.getByRole("link", { name: "Riverbank tree planting" })).toBeVisible();
  // ... and asks Tunga Digital to connect
  const tunga = net.getByTestId("directory-org").filter({ hasText: "Tunga Digital" });
  await tunga.getByRole("button", { name: "Ask to connect" }).click();
  await tunga.locator("textarea").fill("Shall we run a smartphone and reading weekend together?");
  await tunga.getByRole("button", { name: "Send request" }).click();
  await expect(net.getByTestId("outgoing").filter({ hasText: "Tunga Digital" })).toBeVisible();
  await noHorizontalScroll(page);
  await noSeriousA11yIssues(page);
  await shot(page, "ngo-network-desktop-en");

  // Ravi (coordinator at Tunga) sees the request but cannot answer it
  net = await openNetwork(page, "ravi@seva.demo");
  await expect(net.getByTestId("incoming").filter({ hasText: "Malnad Learning" })).toContainText("smartphone and reading weekend");
  await expect(net.getByRole("button", { name: "Accept" })).toHaveCount(0);

  // Farah (admin at Tunga) accepts and invites Malnad to co-host the smartphone help desk
  net = await openNetwork(page, "farah@seva.demo");
  await net.getByTestId("incoming").filter({ hasText: "Malnad Learning" }).getByRole("button", { name: "Accept" }).click();
  const malnad = net.getByTestId("partner").filter({ hasText: "Malnad Learning" });
  await malnad.locator("select").selectOption({ label: "Smartphone help desk" });
  await malnad.getByRole("button", { name: "Send co-host invitation" }).click();
  await expect(net.getByTestId("cohost").filter({ hasText: "Smartphone help desk" })).toHaveAttribute("data-status", "pending");

  // Lakshmi agrees to co-host; the public page now names Malnad
  net = await openNetwork(page, "lakshmi@seva.demo");
  const invite = net.getByTestId("cohost").filter({ hasText: "Smartphone help desk" });
  await invite.getByRole("button", { name: "Co-host it" }).click();
  await expect(invite).toHaveAttribute("data-status", "accepted");
  await invite.getByRole("link", { name: "Smartphone help desk" }).click();
  await expect(page.getByTestId("cohosts")).toContainText("Malnad Learning Trust");

  // Lakshmi ends the connection with Tunga (two steps); co-hosting ends with it
  net = await openNetwork(page, "lakshmi@seva.demo");
  const tp = net.getByTestId("partner").filter({ hasText: "Tunga Digital" });
  await tp.getByRole("button", { name: "End connection" }).click();
  await tp.getByRole("button", { name: "Yes, continue" }).click();
  await expect(net.getByTestId("partner").filter({ hasText: "Tunga Digital" })).toHaveCount(0);
  await expect(net.getByTestId("cohost").filter({ hasText: "Smartphone help desk" })).toHaveAttribute("data-status", "ended");
});

test("NGO network page, phone, kn", async ({ page }) => {
  await page.setViewportSize(PHONE);
  const net = await openNetwork(page, "lakshmi@seva.demo", "kn");
  await expect(net.getByRole("heading", { level: 1 })).toContainText("ಸಂಸ್ಥೆಗಳ ಜಾಲ");
  await noHorizontalScroll(page);
  await noSeriousA11yIssues(page);
  await shot(page, "ngo-network-phone-kn");
});
