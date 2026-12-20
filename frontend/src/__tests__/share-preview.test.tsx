// @vitest-environment jsdom
// Covers: REQ-PRV-001
// Integration (issue #44): the Privacy preview shows what an NGO receives with readable labels, language names,
// the never-shared list, and an empty state, with no raw data on screen.
import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { SharePreview } from "../components/SharePreview";
import { I18nProvider } from "../i18n";

const NEVER = ["email", "phone", "other organizations", "calendar", "AI settings", "locality"];
const wrap = (fields: Record<string, string | string[]>) =>
  render(<MemoryRouter><I18nProvider><SharePreview preview={{ fields, never_shared: NEVER }} /></I18nProvider></MemoryRouter>);
afterEach(cleanup);

describe("share preview", () => {
  it("shows name, skills and languages with labels, never JSON", () => {
    wrap({ display_name: "Asha", skills: ["maths", "teaching"], languages: ["kn", "en"] });
    const box = screen.getByTestId("share-preview");
    expect(within(box).getByText("Asha")).toBeTruthy();
    expect(within(box).getByText("teaching")).toBeTruthy();
    expect(within(box).getByText("Kannada")).toBeTruthy();
    expect(within(box).getByText("English")).toBeTruthy();
    expect(box.textContent).not.toMatch(/[{}"]|display_name/);
  });

  it("lists what is never shared in plain words", () => {
    wrap({ display_name: "Asha", skills: [], languages: [] });
    const never = screen.getByTestId("never-shared");
    expect(within(never).getByText("Phone number")).toBeTruthy();
    expect(within(never).getByText("Your calendar and other commitments")).toBeTruthy();
    expect(screen.getAllByText("Nothing added yet")).toHaveLength(2);
  });

  it("says so when nothing is shared (no volunteer profile)", () => {
    wrap({});
    expect(screen.getByTestId("share-preview-empty")).toBeTruthy();
    expect(screen.getByTestId("never-shared")).toBeTruthy();
  });
});
