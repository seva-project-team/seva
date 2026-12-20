// @vitest-environment jsdom
// Covers: REQ-NGO-001
// Integration: the registration wizard resumes a saved draft at its step and walks to submit through the API.
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { RegisterAgency } from "../pages/RegisterWizard";
import { I18nProvider } from "../i18n";

const json = (b: unknown) => new Response(JSON.stringify(b), { status: 200, headers: { "Content-Type": "application/json" } });
const base = { id: "a1", name: "Kudli Club", state: "draft", data: { identity: { name: "Kudli Club" }, admin: { admin_role: "Secretary" } } };

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

function renderWizard() {
  render(<I18nProvider><MemoryRouter><RegisterAgency /></MemoryRouter></I18nProvider>);
}

describe("registration wizard", () => {
  it("starts at the organization step when there is no draft", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json([])));
    renderWizard();
    expect(await screen.findByRole("heading", { name: "Organization" })).toBeTruthy();
    expect(screen.getByText("1. Organization").closest("li")?.getAttribute("aria-current")).toBe("step");
  });

  it("resumes a saved draft at the same step and saves the next one", async () => {
    const calls: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      calls.push(`${init?.method ?? "GET"} ${url}`);
      if (init?.method === "PUT") return json({ ...base, step: "integrations", done: ["identity", "admin", "policies"], missing: ["test"] });
      return json([{ ...base, step: "policies", done: ["identity", "admin"], missing: ["policies", "test"] }]);
    }));
    renderWizard();
    expect(await screen.findByRole("heading", { name: "Policies" })).toBeTruthy();
    expect(screen.getByText(/close this page and continue later/)).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Offer a seat to a volunteer"), { target: { value: "ask" } });
    fireEvent.click(screen.getByRole("button", { name: "Save and continue" }));
    expect(await screen.findByRole("heading", { name: "Integrations" })).toBeTruthy();
    expect(calls).toContain("PUT /api/agencies/a1/wizard/policies");
    // finished steps are links back
    expect(screen.getByRole("button", { name: "2. Administrator and evidence" })).toBeTruthy();
  });

  it("runs the test, shows results and submits", async () => {
    const tested = { ...base, step: "test", done: ["identity", "admin", "policies", "test"], missing: [],
      test: { passed: true, checks: [{ id: "mode:seva.make_offer", ok: true, action: "seva.make_offer", mode: "ask", text: "" }, { id: "payments", ok: true, text: "" }] } };
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (url.endsWith("/wizard/test")) return json(tested);
      if (url.endsWith("/wizard/submit")) return json({ ...tested, state: "submitted" });
      if (url === "/api/agencies/wizard") return json([{ ...base, step: "test", done: ["identity", "admin", "policies"], missing: ["test"] }]);
      return json({});
    }));
    renderWizard();
    const submit = await screen.findByRole("button", { name: "Submit for review" });
    expect((submit as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Run the test workflow" }));
    expect(await screen.findByText(/Offer a seat to a volunteer: Ask a coordinator first/)).toBeTruthy();
    expect(screen.getByText(/Payments stay disabled/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Submit for review" }));
    expect(await screen.findByText(/Submitted for review/)).toBeTruthy();
  });
});
