// @vitest-environment jsdom
// Covers: REQ-LRN-002, REQ-LRN-006, REQ-LRN-009, REQ-LRN-010
// The Learning screen: plain-words fates with the numbers behind them, and admin-only controls.
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MeCtx } from "../App";
import { I18nProvider } from "../i18n";
import { Learning } from "../pages/Learning";

const json = (b: unknown, status = 200) => new Response(JSON.stringify(b), { status, headers: { "Content-Type": "application/json" } });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
const me = (roles: string[]) => ({
  user: { id: "u", name: "Lakshmi", email: "lakshmi@seva.demo", is_platform_reviewer: false, is_demo: true },
  workspace: "a", memberships: [], staff_workspaces: [{ agency_id: "a", agency_name: "Malnad", roles }], demo: true,
}) as any;
const cmp = (a: number, b: number, p = 0.01) => ({ verdict: "b_better", rate_a: a, rate_b: b, ci_a: [a - 0.03, a + 0.03], ci_b: [b - 0.03, b + 0.03], p_value: p, prob_b_better: 0.99 });
const base = { cycle: 2, config_version: 1, decided_by: "", created_at: "2026-12-20T10:00:00Z", rank_score: 0.5, artefact: "", evidence: {}, reason: "" };
const proposals = [
  { ...base, id: "p1", kind: "reminder_hour", old: { reminder_hour: 10 }, new: { reminder_hour: 19 }, status: "adopted", reason_code: "adopted",
    evidence: { activity_by_hour: { 19: 0.24 }, peak_share: 0.24 }, config_version: 2,
    replay: { code: "passed", target: "reply_rate", comparison: cmp(0.31, 0.58) }, slice: { code: "adopted", target: "reply_rate", slice_fraction: 0.1, comparison: cmp(0.31, 0.55, 0) } },
  { ...base, id: "p2", kind: "reminder_lead", old: { reminder_lead_hours: 24 }, new: { reminder_lead_hours: 2 }, status: "rolled_back", reason_code: "rolled_back",
    replay: { code: "passed", target: "reply_rate", comparison: cmp(0.31, 0.38) },
    slice: { code: "rolled_back", target: "reply_rate", slice_fraction: 0.2, comparison: cmp(0.3, 0.41), guard: { breached: true, rate_a: 0.07, rate_b: 0.28, max_rise: 0.03 } } },
  { ...base, id: "p3", kind: "audience_widen", old: {}, new: { audience: "marketplace" }, status: "rejected", reason_code: "limits", replay: {}, slice: {} },
  { ...base, id: "p4", kind: "offer_expiry", old: { offer_expiry_hours: 48 }, new: { offer_expiry_hours: 48 }, status: "needs_owner", reason_code: "owner",
    replay: { code: "passed", target: "reply_rate", comparison: cmp(0.6, 0.64) }, slice: {} },
  { ...base, id: "p5", kind: "loop_settings", old: { slice_fraction: 0.1 }, new: { slice_fraction: 0.15 }, status: "adopted", reason_code: "slices_too_small",
    evidence: { bounds: { slice_fraction: [0.05, 0.25] } }, replay: {}, slice: {} },
];
const overview = (paused = false) => ({
  simulated: true, paused, paused_by: paused ? "Lakshmi" : "", cycle: 2, config_version: 2,
  config: { reminder_hour: 19, reminder_lead_hours: 24, language_first: "en", reliability_weight: 0.2, offer_expiry_hours: 48 },
  defaults: { reminder_hour: 10, reminder_lead_hours: 24, language_first: "en", reliability_weight: 0.2, offer_expiry_hours: 48 },
  live_settings: ["offer_expiry_hours"], loop_settings: { slice_fraction: 0.15, guard_max_rise: 0.03, min_sample: 30, alpha: 0.05, prob_threshold: 0.95 },
  loop_bounds: { slice_fraction: [0.05, 0.25] }, kinds: [{ kind: "reminder_hour", score: 0.67, tried: 1 }, { kind: "audience_widen", score: 0.33, tried: 1 }],
  tally: { adopted: 1 }, impact: { start: { reply_rate: 0.3, attendance_rate: 0.94, no_show_rate: 0.06 }, now: { reply_rate: 0.6, attendance_rate: 0.95, no_show_rate: 0.05 } },
  population: { kannada_share: 0.8, peak_hour: 19 }, proposals,
});
const view = (roles: string[]) => render(<I18nProvider><MeCtx.Provider value={{ me: me(roles), refresh: async () => {} }}><Learning /></MeCtx.Provider></I18nProvider>);

describe("Learning screen", () => {
  it("explains every fate in plain words with the evidence", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json(overview())));
    view(["coordinator"]);
    expect(await screen.findByText("Send reminders at 19:00 instead of 10:00")).toBeTruthy();
    expect(screen.getByText(/Tried on 10% of offers: replies 55% vs 31%.*Adopted as version 2/)).toBeTruthy();
    expect(screen.getByText(/no-shows went from 7% to 28%, more than the allowed rise of 3%. Rolled back automatically/)).toBeTruthy();
    expect(screen.getByText(/Blocked by the hard limits/)).toBeTruthy();
    expect(screen.getByText(/now tests changes on 15% of offers \(allowed range 5% to 25%\)/)).toBeTruthy();
    expect(screen.getByText(/24% of your volunteers are most active around 19:00/)).toBeTruthy();
    expect(screen.getByText(/Simulated volunteers/)).toBeTruthy();
    expect(screen.getAllByText(/not used by agents yet/)).toHaveLength(4); // only offer expiry is live
    // coordinators read; they cannot run, pause, accept or revert
    expect(screen.queryByRole("button", { name: "Run a learning cycle" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Accept" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Revert" })).toBeNull();
  });

  it("lets the admin accept a sensitive proposal and revert an adopted change", async () => {
    const posts: [string, unknown][] = [];
    vi.stubGlobal("fetch", vi.fn(async (u: string, i?: RequestInit) => {
      if (i?.method === "POST") { posts.push([u, i.body ? JSON.parse(String(i.body)) : null]); return json({}); }
      return json(overview());
    }));
    view(["admin", "coordinator"]);
    fireEvent.click(await screen.findByRole("button", { name: "Accept" }));
    await vi.waitFor(() => expect(posts[0]).toEqual(["/api/agency/learning/proposals/p4/decide", { choice: "accept" }]));
    fireEvent.click(screen.getAllByRole("button", { name: "Revert" })[0]);
    fireEvent.click(await screen.findByRole("button", { name: "Yes, continue" })); // inline confirm
    await vi.waitFor(() => expect(posts[1][0]).toBe("/api/agency/learning/proposals/p1/revert"));
  });

  it("shows the pause state and disables new cycles while paused", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json(overview(true))));
    view(["admin"]);
    expect(await screen.findByText(/Learning is paused by Lakshmi/)).toBeTruthy();
    expect((screen.getByRole("button", { name: "Run a learning cycle" }) as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByRole("button", { name: "Resume learning" })).toBeTruthy();
  });
});
