// @vitest-environment jsdom
// Covers: REQ-UIX-003
// Integration: a disconnected connector's actions are shown disabled, with the reason in text.
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Connectors } from "../pages/Settings";
import { I18nProvider } from "../i18n";

const manifest = { id: "sim-mail", name: "Simulated mail", category: "mail", provider: "Seva", mcp: false, simulated: true, implemented: true, config_schema: { fields: [] } };
const DATA = [{ manifest, state: "connected", accounts: [
  { id: "a1", label: "Office mailbox", is_default: true, status: "connected", last_error: "" },
  { id: "a2", label: "Old mailbox", is_default: false, status: "disabled", last_error: "" },
] }];
const json = (b: unknown) => new Response(JSON.stringify(b), { status: 200, headers: { "Content-Type": "application/json" } });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("connector states", () => {
  it("disables Test on a disconnected account and says why", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json(DATA)));
    render(<I18nProvider><Connectors /></I18nProvider>);
    const tests = await screen.findAllByRole("button", { name: "Test" });
    expect(tests.map((b) => (b as HTMLButtonElement).disabled)).toEqual([false, true]);
    expect(screen.getByTestId("connector-reason-a2").textContent).toContain("Reconnect this account");
    expect(screen.queryByTestId("connector-reason-a1")).toBeNull();
    expect(screen.getByRole("button", { name: "Reconnect" })).toBeTruthy();
  });
});
