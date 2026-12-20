// @vitest-environment jsdom
// Covers: REQ-AGT-003
// Integration: a run's lanes show the shared lifecycle, current step, retries, next wake-up and evidence.
import { cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { RunDetail } from "../pages/Org";
import { I18nProvider } from "../i18n";

const STEPS = ["observe", "plan", "authorize", "execute", "validate", "reconcile", "report"];
const RUN = {
  id: "r1", objective: "Staff the maths circle", status: "running", summary: "", ai_settings_version: 1, policy_version: 1,
  config_snapshot: {}, steps_used: 4, cost_inr: 0, ai_calls: [], activity: [],
  tasks: [{
    id: "t1", key: "invite", lane: "communications", objective: "Email each new offer", status: "waiting_provider",
    step: "validate", steps: STEPS, attempt: 1, max_attempts: 5, next_wake_at: "2026-12-26T04:30:00Z",
    waiting_for: "Invitation emails paused: quiet hours", depends_on: [], policy_basis: "v1 allow", evidence: [{ validated: "outbox", keys: 2 }],
    last_error: "", trail: [{ step: "observe" }, { step: "authorize" }, { step: "execute" }, { step: "validate" }],
  }],
};
const json = (b: unknown) => new Response(JSON.stringify(b), { status: 200, headers: { "Content-Type": "application/json" } });

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("lane lifecycle on the run screen", () => {
  it("shows the current step, walked steps, retries, wake-up and what it waits for", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json(RUN)));
    render(<I18nProvider><MemoryRouter initialEntries={["/agents/r1"]}><Routes><Route path="/agents/:id" element={<RunDetail />} /></Routes></MemoryRouter></I18nProvider>);
    const row = await screen.findByTestId("lane-invite");
    const steps = within(row).getByRole("list", { name: "Lifecycle" });
    expect(within(steps).getAllByRole("listitem").map((li) => li.textContent?.replace("● ", ""))).toEqual(["Observe", "Plan", "Authorize", "Execute", "Validate", "Reconcile", "Report"]);
    const current = within(steps).getByText("Validate");
    expect(current.getAttribute("aria-current")).toBe("step");
    expect(within(steps).getByText("Execute").className).toBe("done");
    expect(within(steps).getByText("Plan").className).toBe("");
    expect(row.textContent).toContain("Retries: 1/5");
    expect(row.textContent).toContain("Next wake-up");
    expect(row.textContent).toContain("quiet hours");
    expect(row.textContent).toContain("validated: outbox · keys: 2");
  });
});
