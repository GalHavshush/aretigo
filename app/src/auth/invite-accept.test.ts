import { makeTranslator } from "@/i18n/translate";

import { acceptMessage, acceptOutcome, canAccept, sameEmail, type AcceptFailure } from "./invite-accept";

test("a new account needs a name and the password twice, an existing one only its password", () => {
  expect(canAccept(false, "Nina", "Abcdefgh1!", "Abcdefgh1!", true)).toBe(true);
  expect(canAccept(false, "  ", "Abcdefgh1!", "Abcdefgh1!", true)).toBe(false);
  expect(canAccept(false, "Nina", "Abcdefgh1!", "Abcdefgh1", true)).toBe(false);
  expect(canAccept(true, "", "secret", "", true)).toBe(true);
  expect(canAccept(true, "", "", "", true)).toBe(false);
});

test("nobody joins without agreeing to the user agreement and the privacy policy", () => {
  expect(canAccept(true, "", "secret", "", false)).toBe(false);
  expect(canAccept(false, "Nina", "Abcdefgh1!", "Abcdefgh1!", false)).toBe(false);
});

test("emails are compared without case or spaces", () => {
  expect(sameEmail(" Nina@Example.com", "nina@example.com ")).toBe(true);
  expect(sameEmail("nina@example.com", "olivia@example.com")).toBe(false);
});

test("each refusal of the server has its own outcome", () => {
  expect(acceptOutcome(404, "invite_not_found")).toBe("linkDead");
  expect(acceptOutcome(401, "invalid_credentials")).toBe("wrongPassword");
  expect(acceptOutcome(409, "already_member")).toBe("alreadyMember");
  expect(acceptOutcome(409, "account_conflict")).toBe("accountConflict");
  expect(acceptOutcome(422, "name_required")).toBe("nameRequired");
  expect(acceptOutcome(422, "legal_version_mismatch")).toBe("legalChanged");
  expect(acceptOutcome(422, "password_needs_symbol")).toBe("needsSymbol");
  expect(acceptOutcome(422, [{ type: "missing" }])).toBe("error");
  expect(acceptOutcome(500, undefined)).toBe("error");
});

test("every outcome has a message in both languages", () => {
  const all: AcceptFailure[] = [
    "tooShort", "tooLong", "needsLowercase", "needsUppercase", "needsDigit", "needsSymbol", "linkDead",
    "unreachable", "error", "nameRequired", "wrongPassword", "alreadyMember", "accountConflict", "legalChanged",
  ];
  for (const language of ["en", "he"] as const) {
    const t = makeTranslator(language);
    for (const outcome of all) expect(acceptMessage(t, outcome)).not.toMatch(/^(invitePage|reset|common)\./); // a missing key shows as itself
  }
});
