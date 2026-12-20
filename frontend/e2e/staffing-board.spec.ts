// Covers: REQ-NGO-008 REQ-UIX-002
// Functional: a coordinator opens the seeded Sunday shift and sees the staffing board: seats, stages, the
// coordinator pinned, people by stage, and a next step that offers the applicant a place.
import { expect, test } from "@playwright/test";
import { DESKTOP, H, noHorizontalScroll, noSeriousA11yIssues, PHONE, setLang, shot, signInAs } from "./helpers";

for (const [label, size, lang] of [["desktop", DESKTOP, "en"], ["phone", PHONE, "kn"]] as const) {
  test(`staffing board for a shift, ${label}, ${lang}`, async ({ page }) => {
    const kn = lang === "kn";
    await page.setViewportSize(size);
    await signInAs(page, "lakshmi@seva.demo");
    await setLang(page, lang);
    const me = await page.request.get("/api/me").then((r) => r.json());
    await page.request.post("/api/me/workspace", { data: { workspace: me.staff_workspaces[0].agency_id }, headers: H });
    const ov = await page.request.get("/api/agency/overview").then((r) => r.json());
    const sunday = ov.upcoming.find((u: any) => u.title === "Sunday story reading for children");
    await page.goto(`/shifts/${sunday.shift_id}`);
    const board = page.getByTestId("staffing-board");
    await expect(board.getByTestId("seats")).toContainText("/ 4");
    await expect(board.getByTestId("board-roster")).toContainText("Lakshmi Hegde");
    await expect(board.getByTestId("board-roster")).toContainText("Meena");
    await expect(board.getByTestId("stage-funnel").locator("li")).toHaveCount(6);
    await noHorizontalScroll(page);
    await noSeriousA11yIssues(page);
    await shot(page, `staffing-board-${label}-${lang}`);
    // the first next step offers Arjun (who applied) a place; nothing later depends on the Sunday shift
    if (!kn) {
      const steps = board.getByTestId("next-steps");
      await steps.getByRole("button", { name: "Offer" }).first().click();
      await expect(board.getByTestId("stage-funnel").locator("li").nth(1)).toContainText("2");
    }
  });
}
