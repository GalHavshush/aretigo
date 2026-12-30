import { makeTranslator } from "@/i18n/translate";

import { canRemove, personMessage, personOutcome } from "./person";
import type { Member } from "./people";

const nina: Member = { user_id: "u1", participant_id: "p1", name: "Nina", role: "coach", email: "nina@example.com", group_id: "g1", last_visit: null };

test("an owner can remove anyone but themselves", () => {
  expect(canRemove(nina, "someone-else")).toBe(true);
  expect(canRemove(nina, "u1")).toBe(false);
  expect(canRemove(nina, undefined)).toBe(true);
});

test("each refusal of the server has its own outcome", () => {
  expect(personOutcome(409, "last_owner")).toBe("lastOwner");
  expect(personOutcome(409, "coach_has_upcoming_classes")).toBe("coachBusy");
  expect(personOutcome(409, "cannot_remove_yourself")).toBe("self");
  expect(personOutcome(404, "member_not_found")).toBe("gone");
  expect(personOutcome(403, "insufficient_role")).toBe("notOwner");
  expect(personOutcome(403, "demo_account")).toBe("demo");
  expect(personOutcome(500, undefined)).toBe("error");
});

test("success has no message, every other outcome has one", () => {
  const t = makeTranslator("en");
  expect(personMessage(t, "ok")).toBeNull();
  for (const o of ["lastOwner", "coachBusy", "gone", "self", "notOwner", "demo", "unreachable", "error"] as const) {
    expect(personMessage(t, o)).toEqual(expect.any(String));
  }
});
