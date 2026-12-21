// @vitest-environment jsdom
// Covers: REQ-NGO-006
// The NGO discovery screens: the reviewer approves each first message (two steps), and the organization can say no.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MeCtx } from "../App";
import { I18nProvider } from "../i18n";
import { DiscoveryPanel, NgoInvitePage } from "../components/NgoDiscovery";

const json = (b: unknown, status = 200) => new Response(JSON.stringify(b), { status, headers: { "Content-Type": "application/json" } });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
const wrap = (ui: React.ReactNode, me: any = null, path = "/") => render(
  <I18nProvider><MeCtx.Provider value={{ me, refresh: async () => {} }}><MemoryRouter initialEntries={[path]}>{ui}</MemoryRouter></MeCtx.Provider></I18nProvider>);
const prospect = { id: "p1", registry_id: "FIC-KA-0003", name: "Sagara Reading Room Society (fictional)", district: "Shivamogga",
  causes: ["education"], agency_type: "community_group", language: "en", contact: "r***@sagara-rooms.example.org", source: "Fictional registry (demo data)",
  reasons: ["Fewer than 10 volunteers on Seva are interested in education."], status: "proposed", draft: "Dear Sagara Reading Room Society team, ...",
  draft_edited_by: "", decided_by: "", decided_reason: "", sent_at: null, sent_message: "", run: 1, registration: null };
const overview = (p = prospect) => ({ simulated: true, source: "Fictional registry (demo data)", daily_limit: 5, sent_today: 0, prospects: [p], do_not_contact: [] });

describe("NGO discovery", () => {
  it("shows why, and sends only after the reviewer confirms", async () => {
    const calls: string[] = [];
    let sent = false;
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      calls.push(`${init?.method ?? "GET"} ${url}`);
      if (url.endsWith("/approve")) { sent = true; return json({ ...prospect, status: "sent", link: "http://localhost/ngo-invite/tok" }); }
      return json(overview(sent ? { ...prospect, status: "sent", sent_message: "Dear ...\n\nhttp://localhost/ngo-invite/tok", decided_by: "reviewer:Priya" } : prospect));
    }));
    wrap(<DiscoveryPanel />);
    expect(await screen.findByText(/interested in education/)).toBeTruthy();
    expect(screen.getByText(/no message ever leaves Seva/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Approve and send (simulated)" }));
    expect(calls.some((c) => c.endsWith("/approve"))).toBe(false); // first press only asks
    fireEvent.click(screen.getByRole("button", { name: "Yes, continue" }));
    await waitFor(() => expect(calls.some((c) => c === "POST /api/platform/discovery/p1/approve")).toBe(true));
    expect(await screen.findByTestId("sent-message")).toBeTruthy();
    expect(screen.getByTestId("open-invite").getAttribute("href")).toBe("/ngo-invite/tok");
  });

  it("lets the organization say no for good", async () => {
    let declined = false;
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (init?.method === "POST") { declined = true; return json({ status: "declined" }); }
      return json(declined ? { status: "declined" } : { status: "open", name: "Sagara Reading Room Society (fictional)", district: "Shivamogga",
        causes: ["education"], message: "Dear team", source: "Fictional registry (demo data)" });
    }));
    wrap(<Routes><Route path="/ngo-invite/:token" element={<NgoInvitePage standalone />} /></Routes>, null, "/ngo-invite/tok");
    expect(await screen.findByText("Sagara Reading Room Society (fictional)")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Sign in and register" }).getAttribute("href")).toBe("/register-agency?invite=tok");
    fireEvent.click(screen.getByRole("button", { name: "No thanks, don't contact us again" }));
    fireEvent.click(screen.getByRole("button", { name: "Yes, continue" }));
    expect(await screen.findByText(/will not contact your organization again/)).toBeTruthy();
  });
});
