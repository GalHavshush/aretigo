import { makeTranslator } from "@/i18n/translate";

import { canInvite, inviteBody, inviteMessage, inviteOutcome } from "./invite";

test("the form needs an address-shaped email and a group", () => {
  expect(canInvite("nina@example.com", "g1")).toBe(true);
  expect(canInvite("  nina@example.com ", "g1")).toBe(true);
  expect(canInvite("nina", "g1")).toBe(false);
  expect(canInvite("", "g1")).toBe(false);
  expect(canInvite("nina@example.com", null)).toBe(false);
});

test("the request trims the email and carries the role and group", () => {
  expect(inviteBody(" nina@example.com ", "coach", "g1")).toEqual({ email: "nina@example.com", role: "coach", group_id: "g1" });
});

test("each refusal of the server has its own outcome", () => {
  expect(inviteOutcome(409, "already_member")).toBe("alreadyMember");
  expect(inviteOutcome(409, "invite_already_pending")).toBe("pending");
  expect(inviteOutcome(422, "invalid_group")).toBe("badGroup");
  expect(inviteOutcome(422, [{ type: "value_error" }])).toBe("badEmail");
  expect(inviteOutcome(502, "email_failed")).toBe("emailFailed");
  expect(inviteOutcome(403, "insufficient_role")).toBe("notOwner");
  expect(inviteOutcome(500, undefined)).toBe("error");
});

test("success has no message, every other outcome has one", () => {
  const t = makeTranslator("en");
  expect(inviteMessage(t, "ok")).toBeNull();
  for (const o of ["alreadyMember", "pending", "badEmail", "badGroup", "emailFailed", "notOwner", "unreachable", "error"] as const) {
    expect(inviteMessage(t, o)).toEqual(expect.any(String));
  }
});
