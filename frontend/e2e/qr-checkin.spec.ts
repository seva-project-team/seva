// Covers: REQ-PAS-004 REQ-UIX-002
// Functional (issue #46): a coordinator shows a check-in QR code at the venue, a confirmed volunteer opens it on
// their phone and checks in once, the roster shows the arrival, and hours still wait for the coordinator.
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { DESKTOP, H, noHorizontalScroll, noSeriousA11yIssues, PHONE, setLang, shot, signInAs } from "./helpers";

async function confirmedShiftStartingSoon(coord: Page, vol: Page, title: string) {
  const req: APIRequestContext = coord.request;
  const me = await req.get("/api/me").then((r) => r.json());
  await req.post("/api/me/workspace", { data: { workspace: me.staff_workspaces[0].agency_id }, headers: H });
  const now = new Date((await req.get("/api/demo/status").then((r) => r.json())).now).getTime();
  const starts = new Date(now + 10 * 60_000), ends = new Date(now + 130 * 60_000);
  const opp = await req.post("/api/agency/opportunities", { headers: H, data: {
    title, cause: "education", skills: ["teaching"], languages: ["kn"], area: "Shivamogga", offer_policy: "manual", publish: true,
    shifts: [{ starts_at: starts.toISOString(), ends_at: ends.toISOString(), capacity: 3 }] } }).then((r) => r.json());
  const shifts = await req.get("/api/agency/opportunities").then((r) => r.json());
  const sid = shifts.find((o: any) => o.id === opp.id)?.shifts?.[0]?.id;
  expect(sid, "shift id").toBeTruthy();
  expect((await vol.request.post(`/api/shifts/${sid}/apply`, { headers: H, data: {} })).ok()).toBeTruthy();
  const person = (await req.get(`/api/agency/shifts/${sid}`).then((r) => r.json())).people[0];
  expect((await req.post(`/api/agency/applications/${person.application_id}/offer`, { headers: H })).ok()).toBeTruthy();
  const offer = (await vol.request.get("/api/me/applications").then((r) => r.json())).find((a: any) => a.shift_id === sid).offer;
  expect((await vol.request.post(`/api/me/offers/${offer.id}/accept`, { headers: H, data: {} })).ok()).toBeTruthy();
  return sid as string;
}

// a different volunteer per run: the same person can't hold two overlapping places
for (const [label, size, lang, volunteer] of [["desktop", DESKTOP, "en", "kiran"], ["phone", PHONE, "kn", "tejas"]] as const) {
  test(`QR check-in at the venue, ${label}, ${lang}`, async ({ browser }) => {
    const kn = lang === "kn";
    const coordCtx = await browser.newContext({ viewport: size });
    const volCtx = await browser.newContext({ viewport: PHONE });
    const coord = await coordCtx.newPage(), vol = await volCtx.newPage();
    await signInAs(coord, "lakshmi@seva.demo");
    await setLang(coord, lang);
    await signInAs(vol, `${volunteer}@seva.demo`);
    await setLang(vol, lang);
    const sid = await confirmedShiftStartingSoon(coord, vol, `Evening reading help (${label})`);

    await coord.goto(`/shifts/${sid}`);
    const card = coord.getByTestId("checkin-qr");
    await card.getByRole("button", { name: kn ? "ಹಾಜರಿ ಕೋಡ್ ತೋರಿಸಿ" : "Show check-in code" }).click();
    const qr = card.getByRole("img");
    await expect(qr).toBeVisible();
    await expect.poll(() => qr.evaluate((i: HTMLImageElement) => i.complete && i.naturalWidth)).toBeGreaterThan(0);  // really drawn
    await noHorizontalScroll(coord);
    await noSeriousA11yIssues(coord);
    await shot(coord, `qr-checkin-code-${label}-${lang}`);

    const made = await coord.request.post(`/api/agency/shifts/${sid}/checkin-code`, { headers: H, data: {} }).then((r) => r.json());
    await vol.goto(made.link);  // what the phone camera opens
    await vol.getByRole("button", { name: kn ? "ನಾನು ಬಂದಿದ್ದೇನೆ: ಹಾಜರಿ ನೋಂದಿಸಿ" : "I'm here: check in" }).click();
    await expect(vol.getByTestId("checkin-done")).toContainText(kn ? "ನಿಮ್ಮ ಹಾಜರಿ ನೋಂದಾಯಿಸಲಾಗಿದೆ" : "You're checked in");
    await noSeriousA11yIssues(vol);
    await shot(vol, `qr-checkin-done-${label}-${lang}`);
    await vol.reload();
    await vol.getByRole("button", { name: kn ? "ನಾನು ಬಂದಿದ್ದೇನೆ: ಹಾಜರಿ ನೋಂದಿಸಿ" : "I'm here: check in" }).click();
    await expect(vol.getByTestId("checkin-done")).toContainText(kn ? "ನೀವು ಈಗಾಗಲೇ ಹಾಜರಿ ನೋಂದಿಸಿದ್ದೀರಿ" : "You're already checked in");

    await coord.reload();
    await expect(coord.getByTestId("checkin-chip")).toBeVisible();
    await coordCtx.close();
    await volCtx.close();
  });
}
