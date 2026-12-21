// @vitest-environment jsdom
// Covers: REQ-NGO-009
// The NGO network page: an admin answers a request and co-hosts; a coordinator only looks; the public page names co-hosts.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MeCtx } from "../App";
import { I18nProvider } from "../i18n";
import { NetworkPage, type NetworkOverview } from "../components/NgoNetwork";
import { PublicOpportunity } from "../components/ShareCard";

const json = (b: unknown, status = 200) => new Response(JSON.stringify(b), { status, headers: { "Content-Type": "application/json" } });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
const me = (roles: string[]) => ({ user: { name: "Lakshmi" }, workspace: "a", staff_workspaces: [{ agency_id: "a", roles }] });
const wrap = (ui: React.ReactNode, who: any, path = "/network") => render(
  <I18nProvider><MeCtx.Provider value={{ me: who, refresh: async () => {} }}><MemoryRouter initialEntries={[path]}>{ui}</MemoryRouter></MeCtx.Provider></I18nProvider>);
const org = (id: string, name: string) => ({ id, name, agency_type: "ngo", region: "Shivamogga", causes: ["environment"], verification: "verified" });
const card = { id: "o9", title: "Riverbank tree planting", organization: "Sahyadri Green", verification: "verified", cause: "environment",
  description: "", skills: [], languages: [], mode: "onsite", area: "Thirthahalli", url: "/o/o9",
  next: [{ starts_at: "2027-01-02T03:30:00Z", ends_at: "2027-01-02T06:30:00Z", places_left: 4 }] };
const base: NetworkOverview = { me: org("a", "Malnad Learning"), eligible: true, why_not: "", directory: [org("b", "Tunga Digital")],
  cohosts: [], my_activities: [{ id: "o1", title: "Saturday reading club" }],
  connections: [{ id: "c1", status: "pending", direction: "incoming", message: "Shall we plan volunteer activities together?",
    requested_by: "user:Sunita Kamath", decided_by: "", created_at: "2026-12-20T10:00:00Z", partner: org("c", "Sahyadri Green") }] };
const connected: NetworkOverview = { ...base, connections: [{ ...base.connections[0], status: "connected", activities: [card] }] };

describe("NGO network", () => {
  it("lets an admin accept a request, then see the partner's public activities and invite them to co-host", async () => {
    const calls: string[] = [];
    let state = base;
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      calls.push(`${init?.method ?? "GET"} ${url} ${init?.body ?? ""}`);
      if (url.endsWith("/c1/decide")) state = connected;
      if (url.endsWith("/cohosts")) state = { ...connected, cohosts: [{ id: "i1", opportunity_id: "o1", title: "Saturday reading club",
        status: "pending", role: "host", host: "Malnad Learning", partner: "Sahyadri Green", created_by: "user:Lakshmi", decided_by: "" }] };
      return json(state);
    }));
    wrap(<NetworkPage />, me(["admin"]));
    expect(await screen.findByText("Shall we plan volunteer activities together?")).toBeTruthy();
    expect(screen.getByText(/volunteer names, contacts and hours are never shared/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Accept" }));
    expect(await screen.findByRole("link", { name: "Riverbank tree planting" })).toBeTruthy();
    expect(calls.some((c) => c.startsWith("POST /api/agency/network/c1/decide") && c.includes('"accept"'))).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Send co-host invitation" }));
    expect(await screen.findByText("You host; Sahyadri Green is invited")).toBeTruthy();
    expect(calls.some((c) => c.startsWith("POST /api/agency/network/cohosts") && c.includes('"opportunity_id":"o1"'))).toBe(true);
  });

  it("asks before ending a connection, and sends a request with an optional note", async () => {
    const calls: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => { calls.push(`${init?.method ?? "GET"} ${url} ${init?.body ?? ""}`); return json(connected); }));
    wrap(<NetworkPage />, me(["admin"]));
    fireEvent.click(await screen.findByRole("button", { name: "End connection" }));
    expect(calls.some((c) => c.includes("/decide"))).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: "Yes, continue" }));
    await waitFor(() => expect(calls.some((c) => c.includes("/c1/decide") && c.includes('"end"'))).toBe(true));
    fireEvent.click(screen.getByRole("button", { name: "Ask to connect" }));
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "Join our digital literacy weekend?" } });
    fireEvent.click(screen.getByRole("button", { name: "Send request" }));
    await waitFor(() => expect(calls.some((c) => c.startsWith("POST /api/agency/network/requests") && c.includes('"agency_id":"b"'))).toBe(true));
  });

  it("shows a coordinator the network without any buttons", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json(base)));
    wrap(<NetworkPage />, me(["coordinator"]));
    expect(await screen.findByText("Shall we plan volunteer activities together?")).toBeTruthy();
    expect(screen.getByText(/Only an admin can connect/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Accept" })).toBeNull();
    expect(screen.queryByText("Find organizations to connect with")).toBeNull();
  });

  it("names co-hosting partners on the public activity page", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json({ ...card, cohosts: ["Malnad Learning"] })));
    wrap(<Routes><Route path="/o/:id" element={<PublicOpportunity standalone />} /></Routes>, null, "/o/o9");
    expect((await screen.findByTestId("cohosts")).textContent).toBe("Together with Malnad Learning");
  });
});
