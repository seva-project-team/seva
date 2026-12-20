// @vitest-environment jsdom
// Covers: REQ-IDN-004
// Integration: turning two-step sign-in on shows recovery codes once; the sign-in challenge sends the code.
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MeCtx } from "../App";
import { MfaChallengeForm, TwoStepCard } from "../components/TwoStep";
import { I18nProvider } from "../i18n";

const json = (b: unknown, status = 200) => new Response(JSON.stringify(b), { status, headers: { "Content-Type": "application/json" } });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

const me = (mfa: object) => ({
  user: { id: "u", name: "Lakshmi Rao", email: "lakshmi@seva.demo", is_platform_reviewer: false, is_demo: true },
  mfa: { enabled: false, setup_started: false, recovery_codes_left: 0, is_admin: true, required: false, pending: false, ...mfa },
  workspace: "personal", memberships: [], staff_workspaces: [], demo: true,
}) as any;

describe("two-step sign-in", () => {
  it("sets up with the simulated authenticator and shows recovery codes once", async () => {
    const calls: [string, any][] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      calls.push([url, init?.body ? JSON.parse(init.body as string) : null]);
      if (url.endsWith("/setup")) return json({ secret: "ABCDEFGHIJKLMNOP", otpauth_uri: "otpauth://totp/Seva:x?secret=ABCDEFGHIJKLMNOP", simulated_authenticator: true });
      if (url.endsWith("/demo-code")) return json({ code: "123456", simulated: true });
      if (url.endsWith("/confirm")) return json({ ok: true, recovery_codes: ["aaaaa-bbbbb", "ccccc-ddddd"] });
      return json({});
    }));
    const refresh = vi.fn(async () => {});
    render(<I18nProvider><MeCtx.Provider value={{ me: me({}), refresh }}><TwoStepCard /></MeCtx.Provider></I18nProvider>);
    expect(screen.getByText("Recommended for administrators.")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Set up two-step sign-in" }));
    expect((await screen.findByTestId("totp-secret")).textContent).toBe("ABCD EFGH IJKL MNOP");
    expect(screen.getByRole("link", { name: "Open in authenticator app" }).getAttribute("href")).toContain("otpauth://totp/");
    fireEvent.click(screen.getByRole("button", { name: "Show the current code" }));
    expect((await screen.findByTestId("demo-totp")).textContent).toBe("123456");
    fireEvent.change(screen.getByLabelText("Code from your authenticator app"), { target: { value: "123456" } });
    fireEvent.click(screen.getByRole("button", { name: "Turn on" }));
    expect((await screen.findByTestId("recovery-codes")).textContent).toContain("aaaaa-bbbbb");
    expect(calls.find(([u]) => u.endsWith("/confirm"))![1]).toEqual({ code: "123456" });
    expect(refresh).toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "I have saved them" }));
    expect(screen.queryByTestId("recovery-codes")).toBeNull();
  });

  it("asks for the second factor and can switch to a recovery code", async () => {
    const bodies: any[] = [];
    vi.stubGlobal("fetch", vi.fn(async (_url: string, init?: RequestInit) => {
      bodies.push(JSON.parse(init!.body as string));
      return bodies.length === 1 ? json({ detail: "That code is not right. 4 tries left." }, 400) : json({ ok: true });
    }));
    const refresh = vi.fn(async () => {});
    render(<I18nProvider><MeCtx.Provider value={{ me: { ...me({ enabled: true, pending: true }), demo: false }, refresh }}><MfaChallengeForm /></MeCtx.Provider></I18nProvider>);
    fireEvent.change(screen.getByLabelText("Code from your authenticator app"), { target: { value: "000000" } });
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    expect((await screen.findByRole("alert")).textContent).toContain("4 tries left");
    fireEvent.click(screen.getByRole("button", { name: "Use a recovery code" }));
    fireEvent.change(screen.getByLabelText("Recovery code"), { target: { value: "aaaaa-bbbbb" } });
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    await vi.waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(bodies).toEqual([{ code: "000000" }, { recovery_code: "aaaaa-bbbbb" }]);
  });
});
