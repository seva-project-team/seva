// @vitest-environment jsdom
// Covers: REQ-IDN-003
// Integration: an admin creates an invitation link; the join page lets only the verified owner accept.
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { InviteCard } from "../pages/Org";
import { Join } from "../pages/Join";
import { I18nProvider } from "../i18n";

const json = (b: unknown, status = 200) => new Response(JSON.stringify(b), { status, headers: { "Content-Type": "application/json" } });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("invitations", () => {
  it("creates a one-time link and lists the masked contact", async () => {
    let rows: any[] = [];
    const posts: any[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (init?.method === "POST") {
        posts.push(JSON.parse(init.body as string));
        rows = [{ id: "i1", hint: "+91 ••••• •4321", roles: ["volunteer"], status: "pending", expires_at: "2026-12-27T09:00:00Z" }];
        return json({ ...rows[0], token: "tok", link: "/join/tok" });
      }
      return json(rows);
    }));
    render(<I18nProvider><InviteCard /></I18nProvider>);
    fireEvent.change(await screen.findByLabelText("Mobile number"), { target: { value: "98450 54321" } });
    fireEvent.click(screen.getByRole("button", { name: "Create invitation link" }));
    expect((await screen.findByTestId("invite-link")).textContent).toContain("/join/tok");
    expect(posts[0]).toEqual({ channel: "phone", target: "98450 54321", roles: ["volunteer"] });
    expect(await screen.findByText("+91 ••••• •4321")).toBeTruthy();
  });

  it("hides the card from coordinators", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json({ detail: "Admins only." }, 403)));
    const { container } = render(<I18nProvider><InviteCard /></I18nProvider>);
    await new Promise((r) => setTimeout(r, 20));
    expect(container.textContent).not.toContain("Invite someone");
  });

  it("explains instead of accepting when the account has not verified the number", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json({ agency: "Tunga Digital Seva Foundation (fictional)", channel: "phone", hint: "+91 ••••• •4321", roles: ["volunteer"], status: "pending", expires_at: "2026-12-27T09:00:00Z", signed_in: true, can_accept: false })));
    render(<I18nProvider><MemoryRouter initialEntries={["/join/tok"]}><Routes><Route path="/join/:token" element={<Join />} /></Routes></MemoryRouter></I18nProvider>);
    expect(await screen.findByText(/has not verified/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Accept invitation" })).toBeNull();
  });
});
