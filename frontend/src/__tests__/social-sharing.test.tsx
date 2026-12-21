// @vitest-environment jsdom
// Covers: REQ-INS-004, REQ-INS-003, REQ-PAS-006
// Social share cards: public fields only, a share link's own rule, "fewer than 10", and the share sheet.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MeCtx } from "../App";
import { I18nProvider } from "../i18n";
import { ImpactShare, PublicOpportunity, ShareCard, ShareLinkCard } from "../components/ShareCard";

const json = (b: unknown, status = 200) => new Response(JSON.stringify(b), { status, headers: { "Content-Type": "application/json" } });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
const me = { user: { id: "u", name: "Asha Rao", email: "asha@seva.demo", is_platform_reviewer: false, is_demo: true },
  workspace: "personal", memberships: [], staff_workspaces: [], demo: true } as any;
const wrap = (ui: React.ReactNode, who: any = me, path = "/") => render(
  <I18nProvider><MeCtx.Provider value={{ me: who, refresh: async () => {} }}><MemoryRouter initialEntries={[path]}>{ui}</MemoryRouter></MeCtx.Provider></I18nProvider>);
const card = { id: "o1", title: "Saturday maths tutoring", organization: "Malnad Learning Trust (fictional)", verification: "simulated",
  cause: "education", description: "Help Class 7 students with fractions.", skills: ["maths"], languages: ["kn"], mode: "onsite",
  area: "Shivamogga", url: "/o/o1", next: [{ starts_at: "2026-12-26T03:30:00Z", ends_at: "2026-12-26T05:30:00Z", places_left: 2 }] };

describe("social share cards", () => {
  it("opens a shared activity without signing in and offers sign-up", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json(card)));
    wrap(<Routes><Route path="/o/:id" element={<PublicOpportunity standalone />} /></Routes>, null, "/o/o1");
    expect(await screen.findByRole("heading", { name: "Saturday maths tutoring" })).toBeTruthy();
    expect(screen.getByText("Create an account to apply")).toBeTruthy();
    expect(screen.getByText(/exact place is shared with confirmed volunteers only/)).toBeTruthy();
    expect(screen.getByText(/Volunteer with Malnad Learning Trust/)).toBeTruthy();
  });

  it("builds a share link's card from that link's organizations and verified records only", async () => {
    const rec = (organization: string, minutes: number, date: string, status = "verified") => ({ organization, title: `${organization} work`, date, minutes, status });
    vi.stubGlobal("fetch", vi.fn(async () => json({ records: [rec("Malnad", 120, "2026-12-01"), rec("Malnad", 60, "2026-12-10", "revoked"),
      rec("Sahyadri", 90, "2026-12-12")] })));
    wrap(<ShareLinkCard url="https://seva.test/verify/abc" organizations={["Malnad"]} />);
    fireEvent.click(screen.getByText("Make a share card"));
    const preview = await screen.findByLabelText("Card preview");
    expect(preview.textContent).toContain("Asha Rao");
    expect(preview.textContent).toContain("2h");
    expect(preview.textContent).not.toContain("Sahyadri");
    expect(screen.getByText(/seva.test\/verify\/abc/)).toBeTruthy();
  });

  it("shows a small NGO's volunteers only as fewer than 10", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json({ organization: "Tunga", month: "2026-12", hours: 6.5, activities: 2,
      volunteers: { count: null, fewer_than: 10 } })));
    wrap(<ImpactShare />, { ...me, workspace: "a" });
    expect(await screen.findByText("Fewer than 10 volunteers")).toBeTruthy();
    expect(screen.getByText("6.5")).toBeTruthy();
  });

  it("uses the phone's share sheet, and falls back to copying the link", async () => {
    const share = vi.fn(async () => {});
    vi.stubGlobal("navigator", { ...navigator, share, canShare: () => false });
    const content = { heading: "Malnad", title: "Tutoring", lines: [], url: "https://seva.test/o/o1", text: "Volunteer with Malnad" };
    wrap(<ShareCard content={content} fileName="x" />);
    fireEvent.click(screen.getByRole("button", { name: "Share" }));
    await waitFor(() => expect(share).toHaveBeenCalledWith({ title: "Tutoring", text: "Volunteer with Malnad", url: "https://seva.test/o/o1" }));
    cleanup();
    const writeText = vi.fn(async () => {});
    vi.stubGlobal("navigator", { ...navigator, share: undefined, clipboard: { writeText } });
    wrap(<ShareCard content={content} fileName="x" />);
    fireEvent.click(screen.getByRole("button", { name: "Share" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith("Volunteer with Malnad https://seva.test/o/o1"));
    expect(await screen.findByRole("status")).toBeTruthy();
  });
});
