import { makeTranslator } from "@/i18n/translate";

import { searchPeople } from "./people";
import { canAddWalkIn, canInviteWalkIn, walkInMessage, walkInOutcome, walkInRow, type WalkIn } from "./walk-ins";

const t = makeTranslator("en");
const dana: WalkIn = { id: "p1", name: "Dana", group_id: "g1", email: "dana@example.com" };

test("a walk-in needs a name and a group; an email is optional but must look like one", () => {
  expect(canAddWalkIn("Dana", "", "g1")).toBe(true);
  expect(canAddWalkIn("  ", "", "g1")).toBe(false);
  expect(canAddWalkIn("Dana", "", null)).toBe(false);
  expect(canAddWalkIn("Dana", "dana@example.com", "g1")).toBe(true);
  expect(canAddWalkIn("Dana", "dana", "g1")).toBe(false);
});

test("an invitation waits for something shaped like an address", () => {
  expect(canInviteWalkIn("dana@example.com")).toBe(true);
  expect(canInviteWalkIn(" dana@example.com ")).toBe(true);
  expect(canInviteWalkIn("")).toBe(false);
  expect(canInviteWalkIn("dana")).toBe(false);
});

test("a row shows the name, the No app badge and the address an owner is sent", () => {
  expect(walkInRow(t, dana)).toEqual({ label: "Dana", value: "No app", note: "dana@example.com" });
  expect(walkInRow(t, { ...dana, email: null }).note).toBeUndefined();
});

test("the server's refusals become outcomes with their own words", () => {
  expect(walkInOutcome(404, "participant_not_found")).toBe("gone");
  expect(walkInOutcome(409, "already_member")).toBe("alreadyMember");
  expect(walkInOutcome(409, "invite_already_pending")).toBe("pending");
  expect(walkInOutcome(422, "invalid_group")).toBe("badGroup");
  expect(walkInOutcome(422, "email_required")).toBe("noEmail");
  expect(walkInOutcome(422, [{ type: "value_error" }])).toBe("badEmail");
  expect(walkInOutcome(502, "email_failed")).toBe("emailFailed");
  expect(walkInOutcome(403, "insufficient_role")).toBe("notAllowed");
  expect(walkInOutcome(500, undefined)).toBe("error");
  expect(walkInMessage(t, "ok")).toBeNull();
  for (const outcome of ["badEmail", "badGroup", "noEmail", "gone", "alreadyMember", "pending", "emailFailed", "notAllowed", "unreachable", "error"] as const) {
    expect(walkInMessage(t, outcome)).toEqual(expect.any(String));
  }
});

test("the search box finds a walk-in by name or address", () => {
  expect(searchPeople([dana], "DAN")).toEqual([dana]);
  expect(searchPeople([dana], "dana@")).toEqual([dana]);
  expect(searchPeople([dana], "zed")).toEqual([]);
});
