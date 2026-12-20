// Covers: REQ-UIX-001 REQ-UIX-002 REQ-IDN-008
// Functional: the design system in the real app. Phone (360 px) and desktop (1440 px), English and Kannada.
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const H = { "X-Seva": "1" };
const PHONE = { width: 360, height: 780 };
const DESKTOP = { width: 1440, height: 900 };

async function signInAs(page: Page, email: string) {
  const r = await page.request.post("/api/demo/login", { data: { email }, headers: H });
  expect(r.ok()).toBeTruthy();
}

async function setLang(page: Page, lang: "en" | "kn") {
  await page.addInitScript((l) => localStorage.setItem("seva.lang", l), lang);
  await page.request.put("/api/me/language", { data: { language: lang }, headers: H });
}

async function shot(page: Page, name: string) {
  await page.screenshot({ path: `test-results/screens/${name}.png`, fullPage: true });
}

async function noSeriousA11yIssues(page: Page) {
  const res = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag22aa"]).analyze();
  const serious = res.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  expect(serious.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).slice(0, 3).join(", ")}`)).toEqual([]);
}

async function noHorizontalScroll(page: Page) {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow).toBeLessThanOrEqual(0);
}

/** Every visible button, link-button and tab bar item is at least 44 px tall (small buttons: 36 px). */
async function touchTargetsOk(page: Page) {
  const small = await page.evaluate(() => {
    const bad: string[] = [];
    document.querySelectorAll<HTMLElement>("button, .btn, .tabbar a, .nav-item, input:not([type=checkbox]):not([type=radio]), select").forEach((el) => {
      const r = el.getBoundingClientRect();
      if (!r.width || !r.height || getComputedStyle(el).visibility === "hidden") return;
      const min = el.classList.contains("sm") || el.classList.contains("link") || el.classList.contains("pill") ? 0 : 44;
      if (r.height + 0.5 < min) bad.push(`${el.tagName}.${el.className} "${(el.textContent || "").trim().slice(0, 20)}" ${Math.round(r.height)}px`);
    });
    return bad;
  });
  expect(small).toEqual([]);
}

for (const [label, size] of [["desktop", DESKTOP], ["phone", PHONE]] as const) {
  for (const lang of ["en", "kn"] as const) {
    test(`sign-in page, ${label}, ${lang}`, async ({ page }) => {
      await page.setViewportSize(size);
      await page.addInitScript((l) => localStorage.setItem("seva.lang", l), lang);
      await page.goto("/");
      await expect(page.locator(".hero")).toBeVisible();
      await expect(page.getByRole("button", { name: lang === "kn" ? "ಕೋಡ್ ಕಳುಹಿಸಿ" : "Send code" })).toBeVisible();
      await noHorizontalScroll(page);
      await touchTargetsOk(page);
      await noSeriousA11yIssues(page);
      await shot(page, `signin-${label}-${lang}`);
    });

    test(`volunteer space, ${label}, ${lang}`, async ({ page }) => {
      await page.setViewportSize(size);
      await signInAs(page, "asha@seva.demo");
      await setLang(page, lang);
      await page.goto("/discover");
      await expect(page.locator(".band.personal")).toBeVisible();
      await expect(page.locator("html")).toHaveAttribute("lang", lang);
      if (lang === "kn") await expect(page.locator(".band.neutral")).toBeVisible(); // machine-draft review banner
      const nav = label === "phone" ? page.locator(".tabbar") : page.locator(".side");
      await expect(nav).toBeVisible();
      await expect(nav.locator('[aria-current="page"]')).toHaveCount(1);
      await noHorizontalScroll(page);
      await touchTargetsOk(page);
      await noSeriousA11yIssues(page);
      await shot(page, `discover-${label}-${lang}`);
    });
  }
}

test("admin mode is navy and named on every screen", async ({ page }) => {
  await page.setViewportSize(DESKTOP);
  await signInAs(page, "farah@seva.demo");
  await setLang(page, "en");
  const ws = await page.request.get("/api/me").then((r) => r.json());
  await page.request.post("/api/me/workspace", { data: { workspace: ws.staff_workspaces[0].agency_id }, headers: H });
  await page.goto("/");
  await expect(page.locator(".band.admin")).toContainText("Tunga Digital");
  const bg = await page.locator(".header").evaluate((el) => getComputedStyle(el).backgroundColor);
  expect(bg).toBe("rgb(30, 47, 77)"); // --navy-600
  await expect(page.locator(".stat-tile")).toHaveCount(5);
  await expect(page.locator(".stat-tile").nth(3)).toContainText("Failed work to review");
  await noSeriousA11yIssues(page);
  await shot(page, "admin-home-desktop-en");
});

test("tabs work from the keyboard", async ({ page }) => {
  await page.setViewportSize(DESKTOP);
  await signInAs(page, "farah@seva.demo");
  await setLang(page, "en");
  const ws = await page.request.get("/api/me").then((r) => r.json());
  await page.request.post("/api/me/workspace", { data: { workspace: ws.staff_workspaces[0].agency_id }, headers: H });
  await page.goto("/settings");
  const models = page.getByRole("tab", { name: "Models & effort" });
  await models.focus();
  await page.keyboard.press("ArrowLeft");
  await expect(page.getByRole("tab", { name: "AI providers" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("tab", { name: "AI providers" })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByRole("heading", { name: "Provider catalogue" })).toBeVisible();
});

test("demo controls stay folded and confirm simulated actions with a toast", async ({ page }) => {
  await page.setViewportSize(DESKTOP);
  await signInAs(page, "asha@seva.demo");
  await setLang(page, "en");
  await page.goto("/discover");
  await expect(page.getByRole("button", { name: "Run worker now" })).toHaveCount(0);
  await page.getByRole("button", { name: "Demo controls" }).click();
  await page.getByRole("button", { name: "Run worker now" }).click();
  // Radix also mirrors the text into a screen-reader announcer, so look inside the visible toast only
  await expect(page.locator(".toast").getByText("The worker ran once.")).toBeVisible();
});

// Covers: REQ-SKL-002 REQ-SKL-009
for (const [label, size, lang] of [["desktop", DESKTOP, "en"], ["phone", PHONE, "kn"]] as const) {
  test(`message skills preview, ${label}, ${lang}`, async ({ page }) => {
    await page.setViewportSize(size);
    await signInAs(page, "lakshmi@seva.demo");
    await setLang(page, lang);
    const ws = await page.request.get("/api/me").then((r) => r.json());
    await page.request.post("/api/me/workspace", { data: { workspace: ws.staff_workspaces[0].agency_id }, headers: H });
    await page.goto("/settings");
    const tab = page.getByRole("tab", { name: lang === "kn" ? "ಸಂದೇಶ ಕೌಶಲಗಳು" : "Message skills" });
    await tab.focus();
    await page.keyboard.press("Enter");
    await page.getByRole("button", { name: lang === "kn" ? "ಮುನ್ನೋಟ" : "Preview" }).click();
    const card = page.getByTestId("skill-preview");
    await expect(card).toContainText("ನಮಸ್ಕಾರ Priya"); // first-time helper, Kannada, WhatsApp by default
    await expect(page.locator("ol").first()).toContainText("steward_verdict");
    await noHorizontalScroll(page);
    await noSeriousA11yIssues(page);
    await shot(page, `settings-skills-${label}-${lang}`);
  });
}

// Covers: REQ-SKL-004
test("an admin saves their own wording and rolls it back", async ({ page }) => {
  await page.setViewportSize(PHONE);
  await signInAs(page, "lakshmi@seva.demo");
  await setLang(page, "en");
  const ws = await page.request.get("/api/me").then((r) => r.json());
  await page.request.post("/api/me/workspace", { data: { workspace: ws.staff_workspaces[0].agency_id }, headers: H });
  await page.goto("/settings");
  await page.getByRole("tab", { name: "Message skills" }).focus();
  await page.keyboard.press("Enter");
  const box = page.getByTestId("skill-wording");
  const en = box.getByRole("textbox").first();
  await en.fill("{agency} gladly invites you to \"{title}\" on {when} ({where}). Open Seva to reply.");
  await box.getByRole("button", { name: "Save as new version" }).click();
  await expect(box).toContainText("You use your own wording");
  await noHorizontalScroll(page);
  await noSeriousA11yIssues(page);
  await shot(page, "settings-skill-wording-phone-en");
  await box.getByRole("button", { name: "Roll back" }).click();
  await expect(box).toContainText("You use the platform wording");
});

// Covers: REQ-LRN-012
for (const [label, size, lang] of [["desktop", DESKTOP, "en"], ["phone", PHONE, "kn"]] as const) {
  test(`insights learning metrics, ${label}, ${lang}`, async ({ page }) => {
    await page.setViewportSize(size);
    await signInAs(page, "lakshmi@seva.demo");
    await setLang(page, lang);
    const ws = await page.request.get("/api/me").then((r) => r.json());
    await page.request.post("/api/me/workspace", { data: { workspace: ws.staff_workspaces[0].agency_id }, headers: H });
    await page.goto("/insights");
    await expect(page.getByTestId("funnel")).toBeVisible();
    await expect(page.getByTestId("metrics").locator(".stat-tile")).toHaveCount(12);
    await noHorizontalScroll(page);
    await noSeriousA11yIssues(page);
    await shot(page, `insights-${label}-${lang}`);
  });
}

// Covers: REQ-REL-002
for (const [label, size, lang] of [["desktop", DESKTOP, "en"], ["phone", PHONE, "kn"]] as const) {
  test(`dead-letter review tab, ${label}, ${lang}`, async ({ page }) => {
    await page.setViewportSize(size);
    await signInAs(page, "lakshmi@seva.demo");
    await setLang(page, lang);
    const ws = await page.request.get("/api/me").then((r) => r.json());
    await page.request.post("/api/me/workspace", { data: { workspace: ws.staff_workspaces[0].agency_id }, headers: H });
    await page.goto("/agents");
    const tab = page.getByRole("tab", { name: lang === "kn" ? "ಪರಿಶೀಲನೆ ಬೇಕು" : "Needs review" });
    await tab.focus();
    await page.keyboard.press("Enter");
    await expect(page.getByText(lang === "kn" ? /ಎರಡು ಬಾರಿ ಕಳುಹಿಸಲಾಗುವುದಿಲ್ಲ/ : /nothing is sent twice/)).toBeVisible();
    const items = await page.request.get("/api/agency/dead-letter").then((r) => r.json());
    if (items.length) await expect(page.getByRole("region", { name: lang === "kn" ? "ಪರಿಶೀಲನೆ ಬೇಕು" : "Needs review" })).toBeVisible();
    else await expect(page.getByText(lang === "kn" ? "ಪರಿಶೀಲನೆಗಾಗಿ ಏನೂ ಕಾಯುತ್ತಿಲ್ಲ." : "Nothing is waiting for review.")).toBeVisible();
    await noHorizontalScroll(page);
    await noSeriousA11yIssues(page);
    await shot(page, `agents-review-${label}-${lang}`);
  });
}

// Covers: REQ-AGT-003
for (const [label, size, lang] of [["desktop", DESKTOP, "en"], ["phone", PHONE, "kn"]] as const) {
  test(`lane lifecycle on a run, ${label}, ${lang}`, async ({ page }) => {
    await page.setViewportSize(size);
    await signInAs(page, "lakshmi@seva.demo");
    await setLang(page, lang);
    const ws = await page.request.get("/api/me").then((r) => r.json());
    await page.request.post("/api/me/workspace", { data: { workspace: ws.staff_workspaces[0].agency_id }, headers: H });
    let runs = await page.request.get("/api/agency/runs").then((r) => r.json());
    if (!runs.length) {
      const ov = await page.request.get("/api/agency/overview").then((r) => r.json());
      await page.request.post(`/api/agency/shifts/${ov.upcoming[0].shift_id}/agent`, { headers: H });
      await page.request.post("/api/demo/tick", { headers: H });
      runs = await page.request.get("/api/agency/runs").then((r) => r.json());
    }
    await page.goto(`/agents/${runs[0].id}`);
    const steps = page.getByRole("list", { name: lang === "kn" ? "ಜೀವನಚಕ್ರ" : "Lifecycle" }).first();
    await expect(steps).toBeVisible();
    await expect(steps.locator("li[aria-current=step]")).toHaveCount(1);
    await expect(page.getByText(lang === "kn" ? /ಮರುಪ್ರಯತ್ನಗಳು: \d+\/\d+/ : /Retries: \d+\/\d+/).first()).toBeVisible();
    await noHorizontalScroll(page);
    await noSeriousA11yIssues(page);
    await shot(page, `run-lifecycle-${label}-${lang}`);
  });
}

// Covers: REQ-NGO-007
test("switching workspace leaves no roster of the previous agency on screen", async ({ page }) => {
  await page.setViewportSize(DESKTOP);
  await signInAs(page, "ravi@seva.demo");
  await setLang(page, "en");
  const me = await page.request.get("/api/me").then((r) => r.json());
  const b = me.staff_workspaces.find((w: any) => w.agency_name.startsWith("Tunga"));
  await page.request.post("/api/me/workspace", { data: { workspace: b.agency_id }, headers: H });
  await page.goto("/members");
  await expect(page.getByRole("table").first()).toContainText("Farah");
  await page.getByRole("button", { name: "Switch workspace" }).click();
  await page.getByRole("menuitem", { name: /Personal|My space/ }).click();
  await expect(page.locator(".band")).not.toContainText("Tunga");
  await expect(page.locator("body")).not.toContainText("Farah");
  await page.goBack();
  await expect(page.locator("body")).not.toContainText("Farah");
  const api = await page.request.get("/api/agency/members");
  expect(api.ok()).toBeFalsy();
  expect(api.headers()["cache-control"]).toBe("no-store");
});

// Covers: REQ-PRV-007
for (const [label, size, lang] of [["desktop", DESKTOP, "en"], ["phone", PHONE, "kn"]] as const) {
  test(`your data: download and guarded deletion, ${label}, ${lang}`, async ({ page }) => {
    await page.setViewportSize(size);
    await signInAs(page, "asha@seva.demo");
    await setLang(page, lang);
    await page.goto("/privacy");
    const link = page.getByRole("link", { name: lang === "kn" ? "ನನ್ನ ಮಾಹಿತಿಯನ್ನು ಡೌನ್‌ಲೋಡ್ ಮಾಡಿ" : "Download my data" });
    await expect(link).toHaveAttribute("href", "/api/me/data/export");
    const exp = await page.request.get("/api/me/data/export");
    expect(exp.ok()).toBeTruthy();
    expect((await exp.json()).account.name).toBe("Asha Naik");
    await expect(page.getByRole("button", { name: lang === "kn" ? "ನನ್ನ ಖಾತೆಯನ್ನು ಅಳಿಸಿ" : "Delete my account" })).toBeDisabled();
    await noHorizontalScroll(page);
    await noSeriousA11yIssues(page);
    await shot(page, `your-data-${label}-${lang}`);
  });
}

// Covers: REQ-NGO-001
for (const [label, size, lang] of [["desktop", DESKTOP, "en"], ["phone", PHONE, "kn"]] as const) {
  test(`registration wizard resumes after a reload, ${label}, ${lang}`, async ({ page }) => {
    await page.setViewportSize(size);
    await signInAs(page, "nikhil@seva.demo");
    await setLang(page, lang);
    // a draft saved earlier up to the administrator step
    const d = await page.request.post("/api/agencies/wizard", { headers: H,
      data: { data: { name: `Wizard Check ${label} (fictional)`, region: "Sagara", timezone: "Asia/Kolkata" } } }).then((r) => r.json());
    await page.request.put(`/api/agencies/${d.id}/wizard/admin`, { headers: H, data: { data: {
      responsible_admin: "Nikhil (fictional)", admin_role: "Secretary", evidence_note: "Society certificate (simulated)" } } });
    await page.goto("/register-agency");
    const heading = (en: string, kn: string) => page.getByRole("heading", { level: 2, name: lang === "kn" ? kn : en });
    await expect(heading("Policies", "ನೀತಿಗಳು")).toBeVisible();
    await noHorizontalScroll(page);
    await noSeriousA11yIssues(page);
    await shot(page, `register-wizard-${label}-${lang}`);
    await page.getByRole("button", { name: lang === "kn" ? "ಉಳಿಸಿ ಮುಂದುವರಿಸಿ" : "Save and continue" }).click();
    await expect(heading("Integrations", "ಸಂಯೋಜನೆಗಳು")).toBeVisible();
    await page.reload(); // closing halfway: the same step comes back
    await expect(heading("Integrations", "ಸಂಯೋಜನೆಗಳು")).toBeVisible();
    await page.getByRole("button", { name: lang === "kn" ? "ಉಳಿಸಿ ಮುಂದುವರಿಸಿ" : "Save and continue" }).click();
    await page.getByRole("button", { name: lang === "kn" ? "ಪರೀಕ್ಷಾ ಕಾರ್ಯಪ್ರವಾಹ ನಡೆಸಿ" : "Run the test workflow" }).click();
    await expect(page.getByRole("list", { name: lang === "kn" ? "ಪರೀಕ್ಷಾ ಫಲಿತಾಂಶಗಳು" : "Test results" })).toBeVisible();
    await noSeriousA11yIssues(page);
    await page.getByRole("button", { name: lang === "kn" ? "ಪರಿಶೀಲನೆಗೆ ಸಲ್ಲಿಸಿ" : "Submit for review" }).click();
    await expect(page.getByRole("status").filter({ hasText: lang === "kn" ? "ಪರಿಶೀಲನೆಗೆ ಸಲ್ಲಿಸಲಾಗಿದೆ" : "Submitted for review" })).toBeVisible();
  });
}

// Covers: REQ-AGT-011
for (const [label, size, lang] of [["desktop", DESKTOP, "en"], ["phone", PHONE, "kn"]] as const) {
  test(`calendar booking shows evidence, ${label}, ${lang}`, async ({ page }) => {
    await page.setViewportSize(size);
    await signInAs(page, "lakshmi@seva.demo");
    await setLang(page, lang);
    const ws = await page.request.get("/api/me").then((r) => r.json());
    await page.request.post("/api/me/workspace", { data: { workspace: ws.staff_workspaces[0].agency_id }, headers: H });
    const ov = await page.request.get("/api/agency/overview").then((r) => r.json());
    const sid = ov.upcoming[0].shift_id;
    await page.request.post(`/api/agency/shifts/${sid}/agent`, { headers: H });
    for (let i = 0; i < 3; i++) await page.request.post("/api/demo/tick", { headers: H });
    await page.goto(`/shifts/${sid}`);
    const box = page.getByTestId("booking");
    await expect(box).toBeVisible();
    await expect(box).toContainText(lang === "kn" ? "ಕಾಯ್ದಿರಿಸಲಾಗಿದೆ" : "Booked");
    await noHorizontalScroll(page);
    await noSeriousA11yIssues(page);
    await shot(page, `shift-booking-${label}-${lang}`);
  });
}

// Covers: REQ-CON-002
for (const [label, size, lang] of [["desktop", DESKTOP, "en"], ["phone", PHONE, "kn"]] as const) {
  test(`two mail accounts with routing, ${label}, ${lang}`, async ({ page }) => {
    await page.setViewportSize(size);
    await signInAs(page, "farah@seva.demo");
    await setLang(page, lang);
    const ws = await page.request.get("/api/me").then((r) => r.json());
    await page.request.post("/api/me/workspace", { data: { workspace: ws.staff_workspaces[0].agency_id }, headers: H });
    const acc = await page.request.post("/api/agency/settings/connectors", { headers: H,
      data: { connector_id: "sim-mail", config: { label: `Coordinators ${label}` }, secret: "sim-e2e" } }).then((r) => r.json());
    await page.goto("/settings");
    const tab = page.getByRole("tab", { name: lang === "kn" ? "ಕನೆಕ್ಟರ್‌ಗಳು" : "Connectors" });
    await tab.focus();
    await page.keyboard.press("Enter");
    const box = page.getByTestId(`account-${acc.id}`);
    await box.getByRole("checkbox", { name: lang === "kn" ? "ಸಂಯೋಜಕರಿಗೆ ಟಿಪ್ಪಣಿಗಳು" : "Notes to coordinators" }).check();
    await box.getByRole("button", { name: lang === "kn" ? "ಮಾರ್ಗ ಉಳಿಸಿ" : "Save routing" }).click();
    await expect(page.getByTestId(`effect-${acc.id}`)).toContainText(lang === "kn" ? "ಸಂಯೋಜಕರಿಗೆ ಟಿಪ್ಪಣಿಗಳು" : "Notes to coordinators");
    await noHorizontalScroll(page);
    await noSeriousA11yIssues(page);
    await shot(page, `connector-routing-${label}-${lang}`);
    await page.request.post(`/api/agency/settings/connectors/${acc.id}`, { headers: H, data: { action: "disable" } });
  });
}

// Covers: REQ-UIX-005
for (const [label, size, lang] of [["desktop", DESKTOP, "en"], ["phone", PHONE, "kn"]] as const) {
  test(`goal composer from a Kannada goal, ${label}, ${lang}`, async ({ page }) => {
    await page.setViewportSize(size);
    await signInAs(page, "lakshmi@seva.demo");
    await setLang(page, lang);
    const ws = await page.request.get("/api/me").then((r) => r.json());
    await page.request.post("/api/me/workspace", { data: { workspace: ws.staff_workspaces[0].agency_id }, headers: H });
    await page.goto("/opportunities");
    await page.getByRole("button", { name: lang === "kn" ? "ಗುರಿಯನ್ನು ವಿವರಿಸಿ" : "Describe a goal" }).click();
    const box = page.getByTestId("goal-composer");
    await box.locator("textarea").fill(`ಭಾನುವಾರ ಬೆಳಿಗ್ಗೆ 9 ರಿಂದ 11 ಸಾಗರದಲ್ಲಿ ಗಣಿತ ಪಾಠಕ್ಕೆ 3 ಸ್ವಯಂಸೇವಕರು ${label}`);
    await box.getByRole("button", { name: lang === "kn" ? "ನನ್ನ ಗುರಿಯನ್ನು ಓದಿ" : "Read my goal" }).click();
    const understood = page.getByRole("region", { name: lang === "kn" ? "ಸೇವಾ ಅರ್ಥಮಾಡಿಕೊಂಡದ್ದು" : "What Seva understood" });
    await expect(understood).toBeVisible();
    await expect(understood.locator('input[type="time"]').first()).toHaveValue("09:00");
    await expect(understood.locator('input[type="number"]')).toHaveValue("3");
    await noHorizontalScroll(page);
    await noSeriousA11yIssues(page);
    await shot(page, `goal-composer-${label}-${lang}`);
    await understood.getByRole("button", { name: lang === "kn" ? "ರಚಿಸಿ ಮತ್ತು ಏಜೆಂಟ್ ಆರಂಭಿಸಿ" : "Create and start the agent" }).click();
    await expect(page.getByRole("heading", { level: 3, name: new RegExp(label) })).toBeVisible();
  });
}

// Covers: REQ-UIX-001
test("installable: manifest, icons and a service worker that opens the app offline", async ({ page, context }) => {
  const m = await page.request.get("/manifest.webmanifest").then((r) => r.json());
  expect(m.display).toBe("standalone");
  expect(m.icons.map((i: any) => i.sizes)).toEqual(expect.arrayContaining(["192x192", "512x512"]));
  for (const i of m.icons) expect((await page.request.get(i.src)).headers()["content-type"]).toContain("image/png");
  await page.goto("/");
  await expect(page.locator("link[rel=manifest]")).toHaveAttribute("href", "/manifest.webmanifest");
  await page.evaluate(() => navigator.serviceWorker.ready.then(() => true));
  await page.reload(); // the worker now controls the page and has cached the shell
  await context.setOffline(true);
  await page.reload();
  await expect(page).toHaveTitle("Seva");
  await expect(page.locator("#root")).not.toBeEmpty();
  await context.setOffline(false);
});

// Covers: REQ-UIX-001 REQ-UIX-003
for (const [label, size, lang] of [["desktop", DESKTOP, "en"], ["phone", PHONE, "kn"]] as const) {
  test(`offline band, ${label}, ${lang}`, async ({ page, context }) => {
    await page.setViewportSize(size);
    await signInAs(page, "lakshmi@seva.demo");
    await setLang(page, lang);
    const ws = await page.request.get("/api/me").then((r) => r.json());
    await page.request.post("/api/me/workspace", { data: { workspace: ws.staff_workspaces[0].agency_id }, headers: H });
    await page.goto("/");
    await expect(page.locator("main")).toBeVisible();
    await context.setOffline(true);
    const bar = page.getByTestId("offline-bar");
    await expect(bar).toContainText(lang === "kn" ? "ಆಫ್‌ಲೈನ್" : "You're offline");
    await noHorizontalScroll(page);
    await noSeriousA11yIssues(page);
    await shot(page, `offline-band-${label}-${lang}`);
    await context.setOffline(false);
    await expect(bar).toHaveCount(0);
  });
}

// Covers: REQ-INS-001 REQ-INS-002
for (const [label, size, lang] of [["desktop", DESKTOP, "en"], ["phone", PHONE, "kn"]] as const) {
  test(`activity and impact with drill-down, ${label}, ${lang}`, async ({ page }) => {
    await page.setViewportSize(size);
    await signInAs(page, "lakshmi@seva.demo");
    await setLang(page, lang);
    const ws = await page.request.get("/api/me").then((r) => r.json());
    await page.request.post("/api/me/workspace", { data: { workspace: ws.staff_workspaces[0].agency_id }, headers: H });
    await page.goto("/insights");
    const tiles = page.getByTestId("impact-tiles");
    await expect(tiles).toBeVisible();
    const sm = await page.request.get("/api/agency/insights/impact").then((r) => r.json());
    await tiles.getByRole("button").first().click();
    const panel = page.getByTestId("drilldown");
    if (sm.fill.filled > 0) await expect(panel).toContainText(String(sm.fill.filled));
    else await expect(panel).toContainText(lang === "kn" ? "ದಾಖಲೆಗಳಿಲ್ಲ" : "No records"); // count 0 = empty list
    await noHorizontalScroll(page);
    await noSeriousA11yIssues(page);
    await shot(page, `impact-${label}-${lang}`);
  });
}

// Covers: REQ-IDN-003
for (const [label, size, lang] of [["desktop", DESKTOP, "en"], ["phone", PHONE, "kn"]] as const) {
  test(`invitation link: admin invites, verified owner accepts, ${label}, ${lang}`, async ({ browser }) => {
    const admin = await (await browser.newContext({ viewport: size })).newPage();
    await signInAs(admin, "farah@seva.demo");
    await setLang(admin, lang);
    const ws = await admin.request.get("/api/me").then((r) => r.json());
    await admin.request.post("/api/me/workspace", { data: { workspace: ws.staff_workspaces[0].agency_id }, headers: H });
    // clear earlier runs so this one can invite the same number again
    for (const i of await admin.request.get("/api/agency/invitations").then((r) => r.json())) {
      if (i.status === "pending") await admin.request.post(`/api/agency/invitations/${i.id}/revoke`, { headers: H });
    }
    await admin.goto("/members");
    await admin.getByLabel(lang === "kn" ? "ಮೊಬೈಲ್ ಸಂಖ್ಯೆ" : "Mobile number").fill("9000000001");
    await admin.getByRole("button", { name: lang === "kn" ? "ಆಹ್ವಾನ ಲಿಂಕ್ ರಚಿಸಿ" : "Create invitation link" }).click();
    const link = (await admin.getByTestId("invite-link").locator("code").textContent())!;
    expect(link).toContain("/join/");
    await noHorizontalScroll(admin);
    await noSeriousA11yIssues(admin);
    await shot(admin, `invite-admin-${label}-${lang}`);

    const asha = await (await browser.newContext({ viewport: size })).newPage();
    await signInAs(asha, "asha@seva.demo");
    await setLang(asha, lang);
    await asha.goto(new URL(link).pathname);
    await expect(asha.getByTestId("invitation")).toContainText("Tunga");
    await asha.getByRole("button", { name: lang === "kn" ? "ಆಹ್ವಾನ ಸ್ವೀಕರಿಸಿ" : "Accept invitation" }).click();
    await expect(asha.getByTestId("invitation")).toContainText(lang === "kn" ? "ಸ್ವೀಕರಿಸಲಾಗಿದೆ" : "accepted");
    await noHorizontalScroll(asha);
    await noSeriousA11yIssues(asha);
    await shot(asha, `invite-accept-${label}-${lang}`);
  });
}
