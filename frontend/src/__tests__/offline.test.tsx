// @vitest-environment jsdom
// Covers: REQ-UIX-001
// Unit + integration: offline check-ins are kept on the phone, synced once online, and conflicts are shown.
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { OfflineBar } from "../components/OfflineBar";
import { checkIn, enqueue, flush, pending } from "../offline";
import { I18nProvider } from "../i18n";

const json = (b: unknown, status = 200) => new Response(JSON.stringify(b), { status, headers: { "Content-Type": "application/json" } });
const setOnline = (v: boolean) => Object.defineProperty(navigator, "onLine", { configurable: true, get: () => v });

beforeEach(() => { localStorage.clear(); setOnline(true); });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("offline check-in queue", () => {
  it("keeps a tap made offline, one per placement, without names or tokens", async () => {
    setOnline(false);
    const fetcher = vi.fn();
    vi.stubGlobal("fetch", fetcher);
    expect(await checkIn("c1", true, 90)).toBe("queued");
    expect(await checkIn("c1", false)).toBe("queued"); // changed their mind: replaces the first tap
    expect(fetcher).not.toHaveBeenCalled();
    const items = pending();
    expect(items).toHaveLength(1);
    for (const k of Object.keys(items[0])) expect(["cid", "key", "minutes", "present", "recorded_at"]).toContain(k);
    expect(items[0].present).toBe(false);
  });

  it("queues when the request fails for lack of a network, and sends when online", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("Failed to fetch"); }));
    expect(await checkIn("c2", true, 60)).toBe("queued");
    const calls: any[] = [];
    vi.stubGlobal("fetch", vi.fn(async (_u: string, init?: RequestInit) => { calls.push(JSON.parse(String(init?.body))); return json({ synced: "recorded" }); }));
    expect(await flush()).toEqual([{ key: expect.any(String), outcome: "recorded" }]);
    expect(calls[0]).toMatchObject({ present: true, minutes: 60, offline: true });
    expect(pending()).toEqual([]);
  });

  it("drops a check-in the server refused as already recorded, and keeps the rest when still offline", async () => {
    enqueue({ cid: "a", present: true, minutes: 30 }, new Date("2026-12-26T10:00:00Z"));
    enqueue({ cid: "b", present: true, minutes: 30 }, new Date("2026-12-26T10:01:00Z"));
    let n = 0;
    vi.stubGlobal("fetch", vi.fn(async () => {
      n += 1;
      if (n === 1) return json({ detail: { code: "already_recorded", message: "kept theirs" } }, 409);
      throw new TypeError("offline again");
    }));
    const r = await flush();
    expect(r).toEqual([{ key: expect.stringMatching(/^a:/), outcome: "conflict", message: "kept theirs" }]);
    expect(pending().map((p) => p.cid)).toEqual(["b"]);
  });

  it("shows the offline band and syncs from it when the connection returns", async () => {
    setOnline(false);
    vi.stubGlobal("fetch", vi.fn(async () => json({ synced: "recorded" })));
    enqueue({ cid: "c3", present: true, minutes: 45 });
    render(<I18nProvider><OfflineBar /></I18nProvider>);
    expect(screen.getByTestId("offline-bar").textContent).toMatch(/You're offline.*waiting to sync: 1/);
    setOnline(true);
    await act(async () => { window.dispatchEvent(new Event("online")); });
    await vi.waitFor(() => expect(pending()).toEqual([]));
    expect(screen.queryByTestId("offline-bar")).toBeNull();
  });

  it("offers Sync now when online with something waiting", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("down"); }));
    enqueue({ cid: "c4", present: false });
    render(<I18nProvider><OfflineBar /></I18nProvider>);
    await vi.waitFor(() => expect(screen.getByRole("button", { name: "Sync now" })).toBeTruthy());
    vi.stubGlobal("fetch", vi.fn(async () => json({ synced: "already_recorded" })));
    await new Promise((r) => setTimeout(r, 0)); // let the automatic sync attempt on mount finish
    fireEvent.click(screen.getByRole("button", { name: "Sync now" }));
    await vi.waitFor(() => expect(pending()).toEqual([]));
  });
});
