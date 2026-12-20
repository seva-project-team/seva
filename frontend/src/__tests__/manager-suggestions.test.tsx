// @vitest-environment jsdom
// Covers: REQ-AGT-010
// Integration: admins accept, edit or dismiss Manager suggestions; coordinators only see them; rates per lane show.
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MeCtx } from "../App";
import { ManagerSuggestions } from "../components/ManagerSuggestions";
import { I18nProvider } from "../i18n";

const json = (b: unknown, status = 200) => new Response(JSON.stringify(b), { status, headers: { "Content-Type": "application/json" } });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

const me = (roles: string[]) => ({
  user: { id: "u", name: "Farah", email: "farah@seva.demo", is_platform_reviewer: false, is_demo: true },
  workspace: "b", memberships: [], staff_workspaces: [{ agency_id: "b", agency_name: "Tunga", roles }], demo: true,
}) as any;

const pending = {
  id: "s1", lane: "communications", kind: "skill_wording", status: "pending", applied: {}, decided_by: "", decided_at: null, created_at: "",
  title: "Use Seva's standard wording again: it gets more replies (70% vs 20%).",
  change: { skill_id: "volunteer_invitation", body: { en: "Hi {name}, join us", kn: "ನಮಸ್ಕಾರ {name}" } },
  evidence: { metric: "reply_rate", rate_a: 0.2, rate_b: 0.7, a: { n: 40 }, b: { n: 40 }, verdict: "b_better" },
};

describe("Manager suggestions", () => {
  it("lets an admin accept and shows the accept rate per lane", async () => {
    let state = "pending";
    const posts: [string, any][] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (init?.method === "POST") { posts.push([url, JSON.parse((init.body as string) || "{}")]); state = "accepted"; return json({}); }
      return json({ suggestions: [{ ...pending, status: state }], rates: state === "accepted" ? [{ lane: "communications", accepted: 1, edited: 0, dismissed: 0, answered: 1, accept_rate: 1, ci: [0.21, 1] }] : [] });
    }));
    render(<I18nProvider><MeCtx.Provider value={{ me: me(["admin"]), refresh: async () => {} }}><ManagerSuggestions /></MeCtx.Provider></I18nProvider>);
    expect(await screen.findByText(/reply rate 20% with your wording vs 70%/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Accept" }));
    expect((await screen.findByTestId("suggestion-rates")).textContent).toContain("100%");
    expect(posts[0]).toEqual(["/api/agency/suggestions/s1/decide", { choice: "accept" }]);
    expect(screen.getByRole("button", { name: "Roll back" })).toBeTruthy();
  });

  it("sends an edited wording and leaves coordinators read-only", async () => {
    const posts: any[] = [];
    vi.stubGlobal("fetch", vi.fn(async (_url: string, init?: RequestInit) => {
      if (init?.method === "POST") { posts.push(JSON.parse(init.body as string)); return json({}); }
      return json({ suggestions: [pending], rates: [] });
    }));
    const { unmount } = render(<I18nProvider><MeCtx.Provider value={{ me: me(["admin"]), refresh: async () => {} }}><ManagerSuggestions /></MeCtx.Provider></I18nProvider>);
    fireEvent.click(await screen.findByRole("button", { name: "Edit" }));
    fireEvent.change(screen.getByLabelText("English text"), { target: { value: "Hello {name}, join us" } });
    fireEvent.click(screen.getByRole("button", { name: "Save my version" }));
    await vi.waitFor(() => expect(posts).toHaveLength(1));
    expect(posts[0]).toEqual({ choice: "edit", change: { skill_id: "volunteer_invitation", body: { en: "Hello {name}, join us", kn: "ನಮಸ್ಕಾರ {name}" } } });
    unmount();
    render(<I18nProvider><MeCtx.Provider value={{ me: me(["coordinator"]), refresh: async () => {} }}><ManagerSuggestions /></MeCtx.Provider></I18nProvider>);
    expect(await screen.findByText("An administrator decides.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Accept" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Ask the Manager now" })).toBeNull();
  });
});
