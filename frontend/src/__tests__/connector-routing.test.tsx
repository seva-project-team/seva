// @vitest-environment jsdom
// Covers: REQ-CON-002
// Integration: an account shows its owner, capabilities and disconnect effect, and saves routing through the API.
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ConnectorAccountDetails } from "../components/ConnectorAccountDetails";
import { I18nProvider } from "../i18n";

const json = (b: unknown) => new Response(JSON.stringify(b), { status: 200, headers: { "Content-Type": "application/json" } });
const OPTIONS = [{ route: "communications.send_message", purpose: "" }, { route: "manager.send_message", purpose: "" }];
const ACC = { id: "acc2", label: "Coordinators", status: "connected", owner: "Farah Khan", grant_expires_at: null,
  capabilities: [{ id: "send_message", name: "Send email" }], routes: ["manager.send_message"],
  disconnect_effect: { routes: [{ route: "manager.send_message", purpose: "", falls_back_to: "acc1", falls_back_to_label: "Main inbox" }] } };

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("connector account routing", () => {
  it("shows owner, capabilities, expiry and what moves on disconnect", () => {
    render(<I18nProvider><ConnectorAccountDetails base="/b" account={ACC} options={OPTIONS} onSaved={() => {}} /></I18nProvider>);
    expect(screen.getByText("Farah Khan")).toBeTruthy();
    expect(screen.getByText("Send email")).toBeTruthy();
    expect(screen.getByText("No expiry (simulated)")).toBeTruthy();
    expect(screen.getByTestId("effect-acc2").textContent).toContain("Notes to coordinators: moves to Main inbox");
    expect((screen.getByRole("checkbox", { name: "Notes to coordinators" }) as HTMLInputElement).checked).toBe(true);
  });

  it("saves the chosen routes", async () => {
    const bodies: any[] = [];
    vi.stubGlobal("fetch", vi.fn(async (_u: string, init?: RequestInit) => { bodies.push(JSON.parse(String(init?.body))); return json({ routes: [] }); }));
    const saved = vi.fn();
    render(<I18nProvider><ConnectorAccountDetails base="/b" account={ACC} options={OPTIONS} onSaved={saved} /></I18nProvider>);
    const save = screen.getByRole("button", { name: "Save routing" }) as HTMLButtonElement;
    expect(save.disabled).toBe(true);
    fireEvent.click(screen.getByRole("checkbox", { name: "Volunteer invitations and reminders" }));
    fireEvent.click(save);
    await vi.waitFor(() => expect(saved).toHaveBeenCalled());
    expect(bodies[0]).toEqual({ action: "route", routes: ["manager.send_message", "communications.send_message"] });
  });
});
