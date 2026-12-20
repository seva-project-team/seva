// @vitest-environment jsdom
// Covers: REQ-UIX-005
// Integration: a Kannada goal is parsed, shown for inline editing, and only then created and published.
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { GoalComposer } from "../components/GoalComposer";
import { I18nProvider } from "../i18n";

const json = (b: unknown) => new Response(JSON.stringify(b), { status: 200, headers: { "Content-Type": "application/json" } });
const PARSED = { language: "kn", missing: [], draft: { title: "ಶನಿವಾರ ಗಣಿತ ಪಾಠ", description: "ಶನಿವಾರ ಗಣಿತ ಪಾಠ", cause: "education", skills: ["maths"], languages: ["kn"], mode: "onsite", area: "Shivamogga", capacity: 5, starts_at: "2026-12-26T10:00:00+05:30", ends_at: "2026-12-26T12:00:00+05:30" } };

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("goal composer", () => {
  it("shows parsed requirements for editing, then creates with the edits", async () => {
    const calls: { url: string; body: any }[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      calls.push({ url, body: init?.body ? JSON.parse(String(init.body)) : null });
      return url.endsWith("/goals/parse") ? json(PARSED) : json({ id: "o1", status: "published" });
    }));
    const done = vi.fn();
    render(<I18nProvider><GoalComposer onDone={done} /></I18nProvider>);
    fireEvent.change(screen.getByLabelText(/Your goal/), { target: { value: "ಶನಿವಾರ ಬೆಳಿಗ್ಗೆ 10 ರಿಂದ 12 ಗಣಿತ ಪಾಠಕ್ಕೆ 5 ಸ್ವಯಂಸೇವಕರು" } });
    fireEvent.click(screen.getByRole("button", { name: "Read my goal" }));
    const section = await screen.findByRole("region", { name: "What Seva understood" });
    expect(section).toBeTruthy();
    expect((screen.getByLabelText("Date") as HTMLInputElement).value).toBe("2026-12-26");
    expect((screen.getByLabelText("Starts") as HTMLInputElement).value).toBe("10:00");
    expect(calls.filter((c) => c.url.endsWith("/opportunities"))).toHaveLength(0); // nothing created yet
    fireEvent.change(screen.getByLabelText("Volunteers needed"), { target: { value: "3" } });
    fireEvent.click(screen.getByRole("button", { name: "Create and start the agent" }));
    await vi.waitFor(() => expect(done).toHaveBeenCalled());
    const created = calls.find((c) => c.url.endsWith("/opportunities"))!.body;
    expect(created.publish).toBe(true);
    expect(created.shifts).toEqual([{ starts_at: "2026-12-26T10:00:00+05:30", ends_at: "2026-12-26T12:00:00+05:30", capacity: 3 }]);
    expect(created.languages).toEqual(["kn"]);
  });

  it("asks for what it could not find and keeps create disabled", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json({ ...PARSED, missing: ["date", "time"], draft: { ...PARSED.draft, starts_at: null, ends_at: null } })));
    render(<I18nProvider><GoalComposer onDone={() => {}} /></I18nProvider>);
    fireEvent.change(screen.getByLabelText(/Your goal/), { target: { value: "need help" } });
    fireEvent.click(screen.getByRole("button", { name: "Read my goal" }));
    expect(await screen.findByText(/Please fill in: date, time/)).toBeTruthy();
    expect((screen.getByRole("button", { name: "Create and start the agent" }) as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByLabelText("Date").getAttribute("aria-invalid")).toBe("true");
  });
});
