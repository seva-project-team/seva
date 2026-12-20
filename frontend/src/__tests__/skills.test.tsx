// @vitest-environment jsdom
// Covers: REQ-SKL-001 REQ-SKL-002 REQ-SKL-004 REQ-SKL-005 REQ-SKL-009
// Integration: Settings → Message skills lists the skills, previews a variant and shows the fixed hook order.
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Skills } from "../pages/Settings";
import { I18nProvider } from "../i18n";

const SKILLS = [
  { id: "volunteer_invitation", version: 1, origin: "platform", platform_version: 1, suggestions: 1, task: "Invite a volunteer to a shift", audiences: ["student_volunteer", "first_time_helper"], languages: ["en", "kn"], channels: ["whatsapp", "sms", "email"], required: ["title", "when"], limits: { whatsapp: 700, sms: 320, email: 2400 }, body: { en: "{agency} invites you to {title} on {when}.", kn: "{agency} ಆಹ್ವಾನ {title} {when}." } },
  { id: "coordinator_digest", version: 2, origin: "agency", platform_version: 1, suggestions: 0, task: "Daily summary for a coordinator", audiences: ["ngo_coordinator"], languages: ["en", "kn"], channels: ["email"], required: ["confirmed"], limits: { email: 2400 }, body: { en: "x", kn: "y" } },
];
const HOOKS = [
  { stage: "before", order: 1, name: "steward_verdict", version: 1, description: "Permission." },
  { stage: "before", order: 2, name: "consent_quiet_hours", version: 1, description: "Consent." },
  { stage: "after", order: 1, name: "skill_output", version: 1, description: "Checks." },
  { stage: "event", order: 1, name: "CommitmentCancelled", version: 1, description: "Wake recruitment." },
];
const json = (b: unknown) => new Response(JSON.stringify(b), { status: 200, headers: { "Content-Type": "application/json" } });

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("message skills settings", () => {
  it("lists skills, previews a Kannada WhatsApp message and shows the hook order", async () => {
    const calls: { url: string; body?: string }[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      calls.push({ url, body: init?.body as string | undefined });
      if (url.endsWith("/skills")) return json(SKILLS);
      if (url.endsWith("/hooks")) return json(HOOKS);
      if (url.endsWith("/versions") && init?.method !== "POST") return json([{ id: "sv1", version: 2, status: "proposed", source: "manager", body: { en: "Warmer {title} {when}", kn: "ಕ {title} {when}" }, note: "Warmer tone", evidence: { reply_rate: 0.5 }, created_by: "agent:manager" }]);
      if (url.includes("/decide") || url.endsWith("/versions")) return json({ id: "sv1", status: "active" });
      if (url.includes("/preview")) return json({ skill: "volunteer_invitation", version: 1, text: "ನಮಸ್ಕಾರ Priya, ಸ್ವಾಗತ!", length: 22, limit: 700, bilingual: false, problems: [] });
      return new Response("{}", { status: 404 });
    }));
    render(<I18nProvider><Skills /></I18nProvider>);
    const table = await screen.findByRole("table");
    expect(within(table).getByText("Invite a volunteer to a shift")).toBeTruthy();
    expect(within(table).getByText(/your wording/)).toBeTruthy();
    expect(within(table).getAllByText(/First-time helper/).length).toBe(1);
    fireEvent.click(screen.getByRole("button", { name: "Preview" }));
    const card = await screen.findByTestId("skill-preview");
    expect(card.textContent).toContain("ನಮಸ್ಕಾರ Priya");
    expect(card.textContent).toContain("22 of 700 characters");
    expect(card.textContent).toContain("Passes every check");
    const sent = calls.find((c) => c.url.includes("/preview"));
    expect(JSON.parse(sent!.body!)).toEqual({ audience: "first_time_helper", language: "kn", channel: "whatsapp", body: null });
    const lists = await screen.findAllByRole("list");
    expect(lists[0].textContent).toMatch(/steward_verdict.*consent_quiet_hours/);
    expect(screen.getByText("When something happens")).toBeTruthy();
  });
});

describe("NGO wording", () => {
  it("shows a waiting Manager suggestion, accepts it, and saves edited wording as a new version", async () => {
    const calls: { url: string; method?: string; body?: string }[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      calls.push({ url, method: init?.method, body: init?.body as string | undefined });
      if (url.endsWith("/skills")) return json(SKILLS);
      if (url.endsWith("/hooks")) return json(HOOKS);
      if (url.endsWith("/versions") && init?.method !== "POST") return json([{ id: "sv1", version: 2, status: "proposed", source: "manager", body: { en: "Warmer {title} {when}", kn: "ಕ {title} {when}" }, note: "Warmer tone", evidence: { reply_rate: 0.5 }, created_by: "agent:manager" }]);
      return json({ id: "sv1", status: "active" });
    }));
    render(<I18nProvider><Skills /></I18nProvider>);
    const box = await screen.findByTestId("skill-wording");
    const sug = await within(box).findByTestId("skill-suggestion");
    expect(sug.textContent).toContain("Warmer tone");
    expect(sug.textContent).toContain("reply_rate: 0.5");
    expect(within(box).getByText("Keep these fields: {title}, {when}")).toBeTruthy();
    fireEvent.click(within(sug).getByRole("button", { name: "Accept" }));
    await vi.waitFor(() => expect(calls.some((c) => c.url.endsWith("/versions/sv1/decide"))).toBe(true));
    expect(JSON.parse(calls.find((c) => c.url.endsWith("/decide"))!.body!)).toEqual({ choice: "accept" });
    const [en] = within(box).getAllByRole("textbox");
    fireEvent.change(en, { target: { value: "{agency} gladly invites you to {title} on {when}." } });
    fireEvent.click(within(box).getByRole("button", { name: "Save as new version" }));
    await vi.waitFor(() => expect(calls.some((c) => c.method === "POST" && c.url.endsWith("/volunteer_invitation/versions"))).toBe(true));
    const saved = JSON.parse(calls.find((c) => c.method === "POST" && c.url.endsWith("/volunteer_invitation/versions"))!.body!);
    expect(saved.body.en).toContain("gladly");
    expect(saved.body.kn).toBeTruthy();
  });
});
