// Covers: REQ-IDN-004
// Unit tests: the phone number check the sign-in form uses before asking for a code.
import { describe, expect, it } from "vitest";
import { looksLikeMobile } from "../api";

describe("looksLikeMobile", () => {
  it("accepts common ways of writing an Indian mobile number", () => {
    for (const p of ["9876543210", "+91 98765 43210", "098765-43210", "919876543210"]) expect(looksLikeMobile(p)).toBe(true);
  });
  it("rejects landline-like, short and foreign numbers", () => {
    for (const p of ["", "12345", "5876543210", "+1 415 555 0100", "98765432101"]) expect(looksLikeMobile(p)).toBe(false);
  });
});

import { fill } from "../i18n";

describe("fill", () => {
  it("puts values into {placeholders} and leaves unknown ones alone", () => {
    expect(fill("Code sent to {phone}.", { phone: "+91 ••••••3210" })).toBe("Code sent to +91 ••••••3210.");
    expect(fill("Hello {name}", {})).toBe("Hello {name}");
    expect(fill("No vars")).toBe("No vars");
  });
});
