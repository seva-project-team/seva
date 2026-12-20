// @vitest-environment jsdom
// Covers: REQ-PAS-002 REQ-PAS-003
// Integration: share links (create once, copy, QR, switch off), the public verify page (active, revoked, expired),
// the printable certificate, and the NGO's withdraw form that needs a reason.
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { CertificatePage, OrgCertificates, ShareLinks, VerifyPage } from "../components/PassportSharing";
import { I18nProvider } from "../i18n";

const json = (b: unknown, status = 200) => new Response(JSON.stringify(b), { status, headers: { "Content-Type": "application/json" } });
const ORGS = [{ id: "a", name: "Malnad Learning Trust (fictional)" }, { id: "s", name: "Sahyadri Green Collective (fictional)" }];
const LINK = { id: "l1", label: "College", status: "active", organizations: ["Malnad Learning Trust (fictional)"], expires_at: "2027-01-19T00:00:00Z", views: 2 };
const wrap = (ui: React.ReactNode, path = "/") => render(<MemoryRouter initialEntries={[path]}><I18nProvider>{ui}</I18nProvider></MemoryRouter>);

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("share links", () => {
  it("creates a link for one NGO, shows it once with a QR code, and lists it", async () => {
    let links: any[] = [];
    const fetch = vi.fn(async (u: string, init?: RequestInit) => {
      if (init?.method === "POST" && String(u).endsWith("/share-links")) {
        links = [LINK];
        return json({ ...LINK, link: "/verify/tok123", qr_svg: "<svg xmlns='http://www.w3.org/2000/svg'/>" });
      }
      return json({ links, organizations: ORGS, expiry_days: [7, 30, 90, 365] });
    });
    vi.stubGlobal("fetch", fetch);
    wrap(<ShareLinks />);
    fireEvent.click(await screen.findByLabelText("Malnad Learning Trust (fictional)"));
    fireEvent.change(screen.getByLabelText("Link works for"), { target: { value: "7" } });
    fireEvent.click(screen.getByRole("button", { name: "Create link" }));
    const made = await screen.findByTestId("share-made");
    expect(within(made).getByTestId("share-url").textContent).toMatch(/\/verify\/tok123$/);
    expect(within(made).getByAltText("QR code for this link")).toBeTruthy();
    const body = JSON.parse(String(fetch.mock.calls.find((c) => (c[1] as RequestInit)?.method === "POST")![1]!.body));
    expect(body).toEqual({ label: "", organizations: ["a"], days: 7 });
    const list = await screen.findByTestId("share-list");
    expect(within(list).getByText("College")).toBeTruthy();
    expect(within(list).getByRole("button", { name: "Switch off" })).toBeTruthy();
  });
});

describe("verify page", () => {
  it("shows only the shared records and no contact details", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json({ status: "active", name: "Asha K", total_minutes: 150, organizations: ["Malnad Learning Trust (fictional)"],
      checked_at: "2026-12-20T10:00:00Z", expires_at: "2027-01-19T00:00:00Z", issuers: { "Malnad Learning Trust (fictional)": "active" },
      records: [{ organization: "Malnad Learning Trust (fictional)", title: "Reading circle", date: "2026-11-22T09:30:00Z", minutes: 150, status: "verified", certificate: "SEVA-1234ABCD" }] })));
    wrap(<Routes><Route path="/verify/:token" element={<VerifyPage standalone />} /></Routes>, "/verify/tok123");
    const v = await screen.findByTestId("verify-view");
    expect(within(v).getByText("Asha K")).toBeTruthy();
    expect(within(v).getAllByText("2h 30m").length).toBe(2); // the total and the one record
    expect(within(v).getByText("SEVA-1234ABCD")).toBeTruthy();
    expect(v.textContent).not.toMatch(/@|\+91/);
  });

  it.each([["revoked", "The volunteer switched this link off."], ["expired", "This link has expired. Ask the volunteer for a new one."]])(
    "a %s link says only that", async (status, text) => {
      vi.stubGlobal("fetch", vi.fn(async () => json({ status })));
      wrap(<Routes><Route path="/verify/:token" element={<VerifyPage />} /></Routes>, "/verify/tok123");
      expect((await screen.findByTestId("verify-closed")).textContent).toContain(text);
    });
});

describe("certificate", () => {
  it("prints the issuing NGO, hours and number; a withdrawn one shows the reason and no print button", async () => {
    const cert = { id: "r1", certificate: "SEVA-1234ABCD", name: "Asha K", organization: "Malnad Learning Trust (fictional)", title: "Reading circle",
      cause: "education", skills: ["teaching"], date: "2026-11-22T09:30:00Z", minutes: 150, status: "verified", verified_by: "Lakshmi", revoked_reason: "" };
    vi.stubGlobal("fetch", vi.fn(async () => json(cert)));
    wrap(<Routes><Route path="/passport/certificate/:id" element={<CertificatePage />} /></Routes>, "/passport/certificate/r1");
    const c = await screen.findByTestId("certificate");
    expect(within(c).getByText("Asha K")).toBeTruthy();
    expect(within(c).getAllByText("SEVA-1234ABCD").length).toBe(1);
    expect(screen.getByRole("button", { name: "Print or save as PDF" })).toBeTruthy();
    cleanup();
    vi.stubGlobal("fetch", vi.fn(async () => json({ ...cert, status: "revoked", revoked_reason: "Entered twice" })));
    wrap(<Routes><Route path="/passport/certificate/:id" element={<CertificatePage />} /></Routes>, "/passport/certificate/r1");
    expect((await screen.findByTestId("certificate")).textContent).toContain("Withdrawn by Malnad Learning Trust (fictional): Entered twice");
    expect(screen.queryByRole("button", { name: "Print or save as PDF" })).toBeNull();
  });
});

describe("NGO certificates", () => {
  const LIST = { certificates: [{ id: "r1", certificate: "SEVA-1234ABCD", person: "Asha K", title: "Reading circle", date: "2026-11-22T09:30:00Z", minutes: 150, status: "verified", revoked_reason: "" }] };

  it("an admin withdraws with a reason; the button waits for one", async () => {
    const fetch = vi.fn(async (_u: string, _init?: RequestInit) => json(LIST));
    vi.stubGlobal("fetch", fetch);
    wrap(<OrgCertificates isAdmin />);
    fireEvent.click(await screen.findByRole("button", { name: "Withdraw…" }));
    const go = screen.getByRole("button", { name: "Withdraw" });
    expect((go as HTMLButtonElement).disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("Reason (the volunteer sees this)"), { target: { value: "Entered twice" } });
    fireEvent.click(go);
    await waitFor(() => expect(fetch.mock.calls.some((c) => String(c[0]).endsWith("/api/agency/certificates/r1/revoke"))).toBe(true));
  });

  it("a coordinator sees the list but cannot withdraw", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json(LIST)));
    wrap(<OrgCertificates isAdmin={false} />);
    expect(await screen.findByText("Asha K")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Withdraw…" })).toBeNull();
  });
});
