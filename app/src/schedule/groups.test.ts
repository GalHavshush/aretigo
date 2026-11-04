import { makeTranslator } from "@/i18n/translate";

import { canSave, forGroup, groupLabels, groupName, groupMessage, groupOutcome, type Group } from "./groups";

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

test("a group's name is looked up by id, and is null when it is not in the list", () => {
  expect(groupName([kids], "1")).toBe("Kids");
  expect(groupName([kids], "2")).toBeNull();
  expect(groupName([], "1")).toBeNull();
});

test("a refused move reads as the group's own outcomes", () => {
  expect(groupOutcome(404, "group_not_found")).toBe("gone");
  expect(groupOutcome(404, "participant_not_found")).toBe("gone");
  expect(groupOutcome(403, "insufficient_role")).toBe("notOwner");
});

test("the staff filter keeps the chosen group's classes and the ones for everyone", () => {
  const sessions = [
    { id: "a", class_type_id: "everyone" },
    { id: "b", class_type_id: "kids" },
    { id: "c", class_type_id: "adults" },
    { id: "d", class_type_id: "both" },
    { id: "e", class_type_id: "unknown" }, // a class type that did not load: treated as for everyone
  ];
  const groups = { everyone: [], kids: ["k"], adults: ["a"], both: ["k", "a"] };

  const ids = (groupId: string | null) => forGroup(sessions, groups, groupId).map((s) => s.id);

  expect(ids(null)).toEqual(["a", "b", "c", "d", "e"]);
  expect(ids("k")).toEqual(["a", "b", "d", "e"]);
  expect(ids("a")).toEqual(["a", "c", "d", "e"]);
});
