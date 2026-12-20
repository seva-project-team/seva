// @vitest-environment jsdom
// Covers: REQ-REL-002
// Integration: Agent activity → Needs review lists failed work and replays an item through the API.
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Agents } from "../pages/Org";
import { I18nProvider } from "../i18n";

const ITEMS = [
  { kind: "outbox", id: "o1", what: "sim-mail.send_message", error: "Gave up after 5 attempts: down.", attempts: 5, replays: 0, key: "k1", at: "2026-12-19T10:00:00Z" },
];
const json = (b: unknown) => new Response(JSON.stringify(b), { status: 200, headers: { "Content-Type": "application/json" } });

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("dead-letter review", () => {
  it("lists failed work and replays it", async () => {
    const posts: string[] = [];
    let items = ITEMS;
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (init?.method === "POST") { posts.push(url); items = []; return json({ replays: 1 }); }
      if (url.endsWith("/dead-letter")) return json(items);
      if (url.endsWith("/runs")) return json([]);
      return new Response("{}", { status: 404 });
    }));
    render(<I18nProvider><MemoryRouter><Agents /></MemoryRouter></I18nProvider>);
    fireEvent.mouseDown(screen.getByRole("tab", { name: "Needs review" }), { button: 0 });
    const region = await screen.findByRole("region", { name: "Needs review" });
    expect(within(region).getByText("sim-mail.send_message")).toBeTruthy();
    expect(within(region).getByText(/Gave up after 5 attempts/)).toBeTruthy();
    fireEvent.click(within(region).getByRole("button", { name: "Replay" }));
    expect(await screen.findByText("Nothing is waiting for review.")).toBeTruthy();
    expect(posts).toEqual(["/api/agency/dead-letter/outbox/o1/replay"]);
  });
});
