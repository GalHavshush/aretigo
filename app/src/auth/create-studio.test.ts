import { makeTranslator } from "@/i18n/translate";

import { canCreateStudio, createMessage, createOutcome, type CreateFailure } from "./create-studio";

const form = {
  studioName: "Riverside Yoga",
  name: "Dana",
  email: "dana@example.com",
  password: "Abcdefgh1!",
  repeat: "Abcdefgh1!",
  agreed: true,
};

test("the form can be sent once everything is filled in and agreed to", () => {
  expect(canCreateStudio(form)).toBe(true);
  expect(canCreateStudio({ ...form, studioName: "  " })).toBe(false);
  expect(canCreateStudio({ ...form, name: "  " })).toBe(false);
  expect(canCreateStudio({ ...form, email: "dana" })).toBe(false);
  expect(canCreateStudio({ ...form, password: "", repeat: "" })).toBe(false);
  expect(canCreateStudio({ ...form, repeat: "Abcdefgh1" })).toBe(false);
  expect(canCreateStudio({ ...form, agreed: false })).toBe(false);
});

test("each refusal of the server has its own outcome", () => {
  expect(createOutcome(409, "email_taken")).toBe("emailTaken");
  expect(createOutcome(422, "invalid_timezone")).toBe("timezoneInvalid");
  expect(createOutcome(422, "legal_version_mismatch")).toBe("legalChanged");
  expect(createOutcome(422, "password_too_short")).toBe("tooShort");
  expect(createOutcome(422, [{ loc: ["body", "email"], type: "value_error" }])).toBe("emailInvalid");
  expect(createOutcome(422, [{ loc: ["body", "name"], type: "string_too_long" }])).toBe("error");
  expect(createOutcome(500, undefined)).toBe("error");
});

test("every outcome has a message in both languages", () => {
  const all: CreateFailure[] = [
    "tooShort", "tooLong", "needsLowercase", "needsUppercase", "needsDigit", "needsSymbol", "unreachable", "error",
    "emailTaken", "emailInvalid", "timezoneInvalid", "legalChanged", "notSignedIn",
  ];
  for (const language of ["en", "he"] as const) {
    const t = makeTranslator(language);
    for (const outcome of all) expect(createMessage(t, outcome)).not.toMatch(/^(createStudio|invitePage|reset|common)\./); // a missing key shows as itself
  }
});
