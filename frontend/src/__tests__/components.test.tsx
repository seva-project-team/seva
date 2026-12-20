// @vitest-environment jsdom
// Covers: REQ-UIX-002
// Unit: shared components from the design system (docs/design-system.md §5).
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { ApiError } from "../api";
import { I18nProvider } from "../i18n";
import { Badge, EmptyState, errorRef, Pill, StatTile, State, Tabs } from "../components/ui";

const wrap = (ui: React.ReactNode) => render(<I18nProvider>{ui}</I18nProvider>);
afterEach(cleanup);

describe("Badge", () => {
  it("always shows a text label and picks the status tone", () => {
    wrap(<Badge status="waiting_human" />);
    const chip = screen.getByText("waiting human");
    expect(chip.className).toContain("badge warn");
  });
});

describe("State", () => {
  it("shows a busy skeleton while loading", () => {
    const { container } = wrap(<State loading>never</State>);
    expect(container.querySelector('[aria-busy="true"]')).not.toBeNull();
    expect(screen.queryByText("never")).toBeNull();
  });
  it("denied never says whether the record exists", () => {
    wrap(<State error={new ApiError(404, "Shift 123 not found")} />);
    expect(screen.getByRole("alert").textContent).not.toContain("123");
  });
  it("errors carry a reference code", () => {
    wrap(<State error={new ApiError(500, "boom")} />);
    expect(screen.getByRole("alert").textContent).toMatch(/ERR-[0-9A-Z]{1,6}/);
    expect(errorRef(0)).toBe("ERR-0");
  });
  it("empty state explains and offers the next step", () => {
    wrap(<EmptyState text="Nothing yet." action={<button>Create one</button>} />);
    expect(screen.getByRole("button", { name: "Create one" })).toBeTruthy();
  });
});

describe("Pill and StatTile", () => {
  it("pill exposes aria-pressed", () => {
    wrap(<Pill pressed onClick={() => {}}>Weekend</Pill>);
    expect(screen.getByRole("button", { name: "Weekend" }).getAttribute("aria-pressed")).toBe("true");
  });
  it("stat tile shows label and number", () => {
    wrap(<StatTile label="Hours" value={42} />);
    expect(screen.getByText("42")).toBeTruthy();
  });
});

describe("Tabs", () => {
  it("are real tabs with one selected", async () => {
    let value = "a";
    const { rerender } = wrap(<Tabs tabs={[["a", "First"], ["b", "Second"]]} value={value} onChange={(v) => { value = v; }}><p>panel a</p></Tabs>);
    expect(screen.getAllByRole("tab")).toHaveLength(2);
    expect(screen.getByRole("tab", { name: "First" }).getAttribute("aria-selected")).toBe("true");
    expect(screen.getByRole("tabpanel").textContent).toBe("panel a");
    await act(async () => { fireEvent.mouseDown(screen.getByRole("tab", { name: "Second" })); fireEvent.click(screen.getByRole("tab", { name: "Second" })); });
    rerender(<I18nProvider><Tabs tabs={[["a", "First"], ["b", "Second"]]} value={value} onChange={() => {}}><p>panel b</p></Tabs></I18nProvider>);
    expect(screen.getByRole("tab", { name: "Second" }).getAttribute("aria-selected")).toBe("true");
  });
});
