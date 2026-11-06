import { makeTranslator } from "@/i18n/translate";

import { canRequest, canReset, resetMessage, resetOutcome } from "./password";

test("a reset link can be requested for an address-shaped email", () => {
  expect(canRequest("nina@example.com")).toBe(true);
  expect(canRequest("  nina@example.com ")).toBe(true);
  expect(canRequest("nina")).toBe(false);
  expect(canRequest("")).toBe(false);
});

test("the new password is sent only when typed twice the same way", () => {
  expect(canReset("Abcdefgh1!", "Abcdefgh1!")).toBe(true);
  expect(canReset("Abcdefgh1!", "Abcdefgh1")).toBe(false);
  expect(canReset("", "")).toBe(false);
});

test("each refusal of the server has its own outcome", () => {
  expect(resetOutcome(404, "reset_not_found")).toBe("linkDead");
  expect(resetOutcome(422, "password_too_short")).toBe("tooShort");
  expect(resetOutcome(422, "password_too_long")).toBe("tooLong");
  expect(resetOutcome(422, "password_needs_lowercase")).toBe("needsLowercase");
  expect(resetOutcome(422, "password_needs_uppercase")).toBe("needsUppercase");
  expect(resetOutcome(422, "password_needs_digit")).toBe("needsDigit");
  expect(resetOutcome(422, "password_needs_symbol")).toBe("needsSymbol");
  expect(resetOutcome(422, [{ type: "missing" }])).toBe("error");
  expect(resetOutcome(500, undefined)).toBe("error");
});

test("success has no message, every other outcome has one", () => {
  const t = makeTranslator("en");
  expect(resetMessage(t, "ok")).toBeNull();
  for (const o of ["tooShort", "tooLong", "needsLowercase", "needsUppercase", "needsDigit", "needsSymbol", "linkDead", "unreachable", "error"] as const) {
    expect(resetMessage(t, o)).toEqual(expect.any(String));
  }
});
