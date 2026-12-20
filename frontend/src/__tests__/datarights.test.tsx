// @vitest-environment jsdom
// Covers: REQ-PRV-007
// Integration: Privacy → Your data offers a download, a name correction and a guarded deletion that can be cancelled.
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { YourData } from "../pages/Personal";
import { I18nProvider } from "../i18n";

const json = (b: unknown) => new Response(JSON.stringify(b), { status: 200, headers: { "Content-Type": "application/json" } });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("your data", () => {
  it("downloads, corrects the name, deletes only after typing DELETE, then can be kept", async () => {
    let status: any = { deletion_requested_at: null, purge_on: null, purged: false };
    const calls: { url: string; method?: string; body?: string }[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      calls.push({ url, method: init?.method, body: init?.body as string | undefined });
      if (url.endsWith("/data/name")) return json({ name: "Nila K." });
      if (url.endsWith("/data/delete")) { status = { deletion_requested_at: "2026-12-20T09:00:00Z", purge_on: "2027-01-19T09:00:00Z", purged: false }; return json(status); }
      if (url.endsWith("/data/delete/cancel")) { status = { deletion_requested_at: null, purge_on: null, purged: false }; return json(status); }
      if (url.endsWith("/api/me/data")) return json(status);
      return new Response("{}", { status: 404 });
    }));
    render(<I18nProvider><YourData /></I18nProvider>);
    const link = await screen.findByRole("link", { name: "Download my data" });
    expect(link.getAttribute("href")).toBe("/api/me/data/export");

    fireEvent.change(screen.getByLabelText("Full name"), { target: { value: "Nila  K." } });
    fireEvent.click(screen.getByRole("button", { name: "Save name" }));
    expect(await screen.findByText(/Saved: Nila K\./)).toBeTruthy();

    const del = screen.getByRole("button", { name: "Delete my account" }) as HTMLButtonElement;
    expect(del.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("Type DELETE to confirm"), { target: { value: "DELETE" } });
    expect(del.disabled).toBe(false);
    fireEvent.click(del);
    expect(await screen.findByTestId("deletion-scheduled")).toBeTruthy();
    expect(JSON.parse(calls.find((c) => c.url.endsWith("/data/delete"))!.body!)).toEqual({ confirm: "DELETE" });

    fireEvent.click(screen.getByRole("button", { name: "Keep my account" }));
    expect(await screen.findByRole("button", { name: "Delete my account" })).toBeTruthy();
    expect(screen.queryByTestId("deletion-scheduled")).toBeNull();
  });
});
