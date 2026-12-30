import { makeTranslator } from "@/i18n/translate";

import { canChangeEmail, canChangePassword, canSaveName, profileMessage, profileOutcome, type ProfileOutcome } from "./profile";

test("a name can be saved when it is new and not blank", () => {
  expect(canSaveName("Dana Levi", "Dana")).toBe(true);
  expect(canSaveName("  Dana ", "Dana")).toBe(false);
  expect(canSaveName("   ", "Dana")).toBe(false);
});

test("the password changes only with the current one and the new one typed twice", () => {
  expect(canChangePassword("Old-pass-1!x", "New-pass-2!y", "New-pass-2!y")).toBe(true);
  expect(canChangePassword("", "New-pass-2!y", "New-pass-2!y")).toBe(false);
  expect(canChangePassword("Old-pass-1!x", "New-pass-2!y", "New-pass-2")).toBe(false);
});

test("the email changes only with an address-shaped one and the current password", () => {
  expect(canChangeEmail(" a@b.co ", "pw")).toBe(true);
  expect(canChangeEmail("a@b.co", "")).toBe(false);
  expect(canChangeEmail("nope", "pw")).toBe(false);
});

test("each refusal of the server has its own outcome", () => {
  expect(profileOutcome(403, "invalid_password")).toBe("wrongPassword");
  expect(profileOutcome(403, "demo_account")).toBe("demo");
  expect(profileOutcome(409, "reauthentication_unavailable")).toBe("noPassword");
  expect(profileOutcome(409, "email_taken")).toBe("emailTaken");
  expect(profileOutcome(404, "email_change_not_found")).toBe("linkDead");
  expect(profileOutcome(422, "password_unchanged")).toBe("unchanged");
  expect(profileOutcome(422, "email_unchanged")).toBe("emailUnchanged");
  expect(profileOutcome(502, "email_failed")).toBe("emailFailed");
  expect(profileOutcome(422, "password_needs_digit")).toBe("needsDigit");
  expect(profileOutcome(422, [{ type: "missing" }])).toBe("error");
  expect(profileOutcome(500, undefined)).toBe("error");
});

test("every refusal has a message, in both languages", () => {
  const outcomes: ProfileOutcome[] = [
    "wrongPassword", "unchanged", "emailTaken", "emailUnchanged", "emailFailed", "noPassword", "demo",
    "tooShort", "needsSymbol", "unreachable", "error",
  ];
  for (const language of ["en", "he"] as const) {
    const t = makeTranslator(language);
    for (const outcome of outcomes) expect(profileMessage(t, outcome)).toEqual(expect.any(String));
  }
});
