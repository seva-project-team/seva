// @vitest-environment jsdom
// Covers: REQ-SKL-001 REQ-SKL-002 REQ-SKL-009
// Integration: Settings → Message skills lists the skills, previews a variant and shows the fixed hook order.
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Skills } from "../pages/Settings";
import { I18nProvider } from "../i18n";

const SKILLS = [
  { id: "volunteer_invitation", version: 1, task: "Invite a volunteer to a shift", audiences: ["student_volunteer", "first_time_helper"], languages: ["en", "kn"], channels: ["whatsapp", "sms", "email"], limits: { whatsapp: 700, sms: 320, email: 2400 } },
  { id: "coordinator_digest", version: 2, task: "Daily summary for a coordinator", audiences: ["ngo_coordinator"], languages: ["en", "kn"], channels: ["email"], limits: { email: 2400 } },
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
      if (url.includes("/preview")) return json({ skill: "volunteer_invitation", version: 1, text: "ನಮಸ್ಕಾರ Priya, ಸ್ವಾಗತ!", length: 22, limit: 700, bilingual: false, problems: [] });
      return new Response("{}", { status: 404 });
    }));
    render(<I18nProvider><Skills /></I18nProvider>);
    const table = await screen.findByRole("table");
    expect(within(table).getByText("Invite a volunteer to a shift")).toBeTruthy();
    expect(within(table).getByText("v2")).toBeTruthy();
    expect(within(table).getAllByText(/First-time helper/).length).toBe(1);
    fireEvent.click(screen.getByRole("button", { name: "Preview" }));
    const card = await screen.findByTestId("skill-preview");
    expect(card.textContent).toContain("ನಮಸ್ಕಾರ Priya");
    expect(card.textContent).toContain("22 of 700 characters");
    expect(card.textContent).toContain("Passes every check");
    const sent = calls.find((c) => c.url.includes("/preview"));
    expect(JSON.parse(sent!.body!)).toEqual({ audience: "first_time_helper", language: "kn", channel: "whatsapp" });
    const lists = await screen.findAllByRole("list");
    expect(lists[0].textContent).toMatch(/steward_verdict.*consent_quiet_hours/);
    expect(screen.getByText("When something happens")).toBeTruthy();
  });
});
