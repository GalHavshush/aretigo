import { makeTranslator } from "@/i18n/translate";

import { canSave, groupLabels, groupMessage, groupOutcome, type Group } from "./groups";

const t = makeTranslator("en");
const kids: Group = { id: "1", name: "Kids" };

test("a name can be saved when it is not empty and, for an existing group, changed", () => {
  expect(canSave("", undefined)).toBe(false);
  expect(canSave("   ", undefined)).toBe(false);
  expect(canSave("Teens", undefined)).toBe(true);
  expect(canSave("Kids", kids)).toBe(false);
  expect(canSave("  Kids ", kids)).toBe(false);
  expect(canSave("Juniors", kids)).toBe(true);
});

test("each answer of the server becomes an outcome and a message", () => {
  expect(groupOutcome(409, "group_name_taken")).toBe("nameTaken");
  expect(groupOutcome(409, "last_group")).toBe("lastGroup");
  expect(groupOutcome(409, "group_in_use")).toBe("inUse");
  expect(groupOutcome(403, "insufficient_role")).toBe("notOwner");
  expect(groupOutcome(404, "group_not_found")).toBe("gone");
  expect(groupOutcome(500, undefined)).toBe("error");
  expect(groupMessage(t, "ok")).toBeNull();
  expect(groupMessage(t, "nameTaken")).toMatch(/already/);
  expect(groupMessage(t, "lastGroup")).toMatch(/last/);
  expect(groupMessage(t, "inUse")).toMatch(/move/i);
});

test("a class type's group labels follow its order, nothing means Everyone, a gone group is skipped", () => {
  const teens: Group = { id: "2", name: "Teens" };
  expect(groupLabels([kids, teens], [])).toEqual([]);
  expect(groupLabels([kids, teens], ["2"])).toEqual(["Teens"]);
  expect(groupLabels([kids, teens], ["2", "1"])).toEqual(["Teens", "Kids"]);
  expect(groupLabels([kids], ["1", "gone"])).toEqual(["Kids"]);
  expect(groupLabels([], ["1"])).toEqual([]);
});
