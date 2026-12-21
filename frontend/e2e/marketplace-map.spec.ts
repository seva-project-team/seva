// Covers: REQ-MKT-007 REQ-INS-003 REQ-UIX-002
// Functional: a volunteer switches Discover to the map, opens a taluk and reaches the activity; a coordinator sees
// volunteers by taluk on Insights, banded below 10. No outside map service is requested.
import { expect, test } from "@playwright/test";
import { DESKTOP, H, noHorizontalScroll, noSeriousA11yIssues, PHONE, setLang, shot, signInAs } from "./helpers";

for (const [label, size, lang] of [["desktop", DESKTOP, "en"], ["phone", PHONE, "kn"]] as const) {
  test(`volunteer browses the marketplace map, ${label}, ${lang}`, async ({ page }) => {
    const kn = lang === "kn";
    const outside: string[] = [];
    page.on("request", (r) => { const u = new URL(r.url()); if (!["localhost", "127.0.0.1"].includes(u.hostname)) outside.push(u.hostname); });
    await page.setViewportSize(size);
    await signInAs(page, "asha@seva.demo");
    await setLang(page, lang);
    await page.goto("/discover");
    await page.getByRole("button", { name: kn ? "ನಕ್ಷೆ" : "Map", exact: true }).click();
    const map = page.getByTestId("market-map");
    await map.locator('[data-taluk="Thirthahalli"]').click();
    const place = page.getByTestId("map-place");
    await expect(place).toContainText("Riverbank tree planting");
    await expect(page.getByTestId("map-list")).toContainText("Bhadravathi");
    await noHorizontalScroll(page);
    await noSeriousA11yIssues(page);
    await shot(page, `map-discover-${label}-${lang}`);
    await place.getByRole("link", { name: "Riverbank tree planting" }).click();
    await expect(page.getByTestId("public-activity")).toBeVisible();
    expect(outside).toEqual([]);
  });
}

test("coordinator sees volunteers by taluk on Insights", async ({ page }) => {
  await page.setViewportSize(PHONE);
  await signInAs(page, "lakshmi@seva.demo");
  await setLang(page, "en");
  const me = await (await page.request.get("/api/me")).json();
  await page.request.post("/api/me/workspace", { data: { workspace: me.staff_workspaces[0].agency_id }, headers: H });
  await page.goto("/insights");
  const map = page.getByTestId("market-map");
  await expect(map.getByRole("button", { name: /^Shivamogga: \d+ activities, Fewer than 10 volunteers$/ })).toBeVisible();
  await expect(page.getByTestId("map-list")).toContainText("Fewer than 10 volunteers");
  await noHorizontalScroll(page);
  await shot(page, "map-insights-phone-en");
});
