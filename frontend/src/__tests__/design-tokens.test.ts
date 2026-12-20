// Covers: REQ-UIX-001
// Unit: the design tokens match docs/design-system.md, and no stylesheet or screen uses raw colours.
import { describe, expect, it } from "vitest";
import tokens from "../styles/tokens.css?raw";
import styles from "../styles.css?raw";
import spec from "../../../docs/design-system.md?raw";

// every stylesheet and component in src (tests excluded), read as text
const sources = import.meta.glob(["../**/*.css", "../**/*.tsx", "!../__tests__/**"], { query: "?raw", import: "default", eager: true }) as Record<string, string>;

describe("design tokens", () => {
  it("defines every colour token from the spec with the same value", () => {
    const pairs = [...spec.matchAll(/`(--[a-z0-9-]+)`\s*\|?\s*(#[0-9A-Fa-f]{6})/g)].map((m) => [m[1], m[2]]);
    pairs.push(...[...spec.matchAll(/`(--navy-\d+)` (#[0-9A-Fa-f]{6})/g)].map((m) => [m[1], m[2]]));
    expect(pairs.length).toBeGreaterThanOrEqual(20);
    for (const [name, hex] of pairs) {
      expect(tokens, `${name} should be ${hex}`).toMatch(new RegExp(`${name}:\\s*${hex}`, "i"));
    }
  });

  it("keeps raw hex colours out of stylesheets and components (tokens only)", () => {
    const offenders = Object.entries(sources)
      .filter(([p]) => !p.endsWith("tokens.css"))
      .filter(([, text]) => /#[0-9a-fA-F]{3,8}\b/.test(text.replace(/&#\d+;/g, "")))
      .map(([p]) => p);
    expect(Object.keys(sources).length).toBeGreaterThan(10);
    expect(offenders).toEqual([]);
  });

  it("turns animation off for people who ask for reduced motion", () => {
    expect(styles).toMatch(/prefers-reduced-motion: reduce/);
  });
});
