// @vitest-environment jsdom
// Covers: REQ-UIX-004 REQ-IDN-008
// Integration: the whole app (router, i18n, toasts, shell) against a stubbed API.
import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { I18nProvider } from "../i18n";
import { ToastProvider } from "../components/toast";

function me(over: Record<string, unknown> = {}) {
  return {
    user: { id: "u1", name: "Divya Rao", email: null, is_platform_reviewer: false, is_demo: false, language: "en" },
    workspace: "personal", memberships: [], staff_workspaces: [], demo: false, ...over,
  };
}

function stubApi(meBody: object) {
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    // only /api/me is stubbed; screens see "not found" for the rest, which shows their denied state
    if (url !== "/api/me") return new Response(JSON.stringify({ detail: "Not found." }), { status: 404 });
    return new Response(JSON.stringify(meBody), { status: 200, headers: { "Content-Type": "application/json" } });
  }));
}

const renderApp = () => render(<I18nProvider><ToastProvider><App /></ToastProvider></I18nProvider>);

beforeEach(() => { localStorage.clear(); window.history.pushState({}, "", "/"); });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("app shell", () => {
  it("a volunteer with no NGO sees the volunteer menu and no admin items", async () => {
    stubApi(me());
    renderApp();
    const [nav] = await screen.findAllByRole("navigation", { name: "Main" }); // side nav (the phone tab bar is the 2nd)
    expect(within(nav).getByRole("link", { name: /Discover/ })).toBeTruthy();
    expect(within(nav).queryByRole("link", { name: /Settings/ })).toBeNull();
    expect(within(nav).queryByRole("link", { name: /Decisions/ })).toBeNull();
    expect(document.querySelector(".band.personal")?.textContent).toContain("Personal mode");
    expect(document.querySelector(".app.personal")).not.toBeNull();
  });

  it("staff in an NGO workspace get the navy admin shell named after the NGO", async () => {
    stubApi(me({
      workspace: "a1",
      memberships: [{ agency_id: "a1", agency_name: "Malnad Learning Trust (fictional)", roles: ["admin"], status: "active", agency_state: "active" }],
      staff_workspaces: [{ agency_id: "a1", agency_name: "Malnad Learning Trust (fictional)", roles: ["admin"] }],
    }));
    renderApp();
    const navs = await screen.findAllByRole("navigation", { name: "Main" });
    expect(within(navs[0]).getByRole("link", { name: /Settings/ })).toBeTruthy();
    expect(document.querySelector(".app.admin")).not.toBeNull();
    expect(document.querySelector(".band.admin")?.textContent).toContain("Malnad Learning Trust");
  });

  it("signed-out visitors land on the sign-in page with phone first", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ detail: "Sign in" }), { status: 401 })));
    renderApp();
    expect(await screen.findByRole("heading", { name: "Sign in with your phone" })).toBeTruthy();
    expect(document.documentElement.lang).toBe("en");
  });
});
