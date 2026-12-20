// @vitest-environment jsdom
// Covers: REQ-IDN-004
// Integration (issue #42): a staff-only account sees why it has no volunteer profile instead of an error, and a
// non-JSON server error turns into a readable message rather than a JSON parse error.
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "../api";
import { I18nProvider } from "../i18n";
import { Profile } from "../pages/Personal";

const json = (b: unknown) => new Response(JSON.stringify(b), { status: 200, headers: { "Content-Type": "application/json" } });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("staff-only accounts", () => {
  it("the profile page explains there is no volunteer profile and shows no form", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json({ has_profile: false, message: "x" })));
    render(<I18nProvider><Profile /></I18nProvider>);
    expect((await screen.findByTestId("no-profile")).textContent).toContain("NGO work only");
    expect(screen.queryByLabelText("Display name")).toBeNull();
  });

  it("an HTML error page becomes a readable ApiError", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response("<html>Internal Server Error</html>", { status: 500 })));
    const err = await api.get("/api/me/profile").catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(500);
    expect(err.message).toBe("The server had a problem (500). Please try again.");
  });

  it("a volunteer still gets the form", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json({ has_profile: true, display_name: "Asha Naik", skills: ["teaching"], languages: ["kn"], causes: [],
      locality: "", remote_ok: false, availability: [], weekly_hour_limit: 0, discoverable: true, assistant_mode: "discover_only", assistant_ai: {} })));
    render(<I18nProvider><Profile /></I18nProvider>);
    expect(((await screen.findByLabelText("Display name")) as HTMLInputElement).value).toBe("Asha Naik");
    expect(screen.queryByTestId("no-profile")).toBeNull();
  });
});
