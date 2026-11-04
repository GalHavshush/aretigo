import { makeTranslator } from "@/i18n/translate";

import {
  modeChoices,
  splitTypes,
  toBody,
  toggleGroup,
  typeRows,
  typeForm,
  typeMessage,
  typeOutcome,
  type ClassType,
} from "./class-types";

const t = makeTranslator("en");
const type = (over: Partial<ClassType> = {}): ClassType => ({
  id: "1",
  name: "Yoga",
  attendance_mode: "rsvp",
  colour: "orange",
  description: null,
  archived_at: null,
  group_ids: [],
  ...over,
});

test("archived types are kept apart, order kept", () => {
  const a = type({ id: "a", name: "A" });
  const b = type({ id: "b", name: "B", archived_at: "2026-10-01T00:00:00Z" });
  const c = type({ id: "c", name: "C" });

  expect(splitTypes([a, b, c])).toEqual({ active: [a, c], archived: [b] });
});

test("booking is offered only with the module, or when the type already is one", () => {
  expect(modeChoices([], "rsvp")).toEqual(["rsvp"]);
  expect(modeChoices(["booking"], "rsvp")).toEqual(["rsvp", "booking"]);
  expect(modeChoices([], "booking")).toEqual(["rsvp", "booking"]);
});

test("a new type sends the name, and the mode only when it is not the default", () => {
  expect(toBody({ name: "  Pilates ", mode: "rsvp", colour: "orange", description: "", groupIds: [] }, undefined)).toEqual({
    name: "Pilates",
  });
  expect(toBody({ name: "Pilates", mode: "booking", colour: "orange", description: "", groupIds: [] }, undefined)).toEqual({
    name: "Pilates",
    attendance_mode: "booking",
  });
  expect(toBody({ name: "   ", mode: "rsvp", colour: "orange", description: "", groupIds: [] }, undefined)).toBeNull();
});

test("an edit sends only what changed, and nothing when nothing did", () => {
  const yoga = type();

  expect(toBody(typeForm(yoga), yoga)).toBeNull();
  expect(toBody({ name: " Yoga ", mode: "rsvp", colour: "orange", description: "", groupIds: [] }, yoga)).toBeNull();
  expect(toBody({ name: "Hot yoga", mode: "rsvp", colour: "orange", description: "", groupIds: [] }, yoga)).toEqual({
    name: "Hot yoga",
  });
  expect(toBody({ name: "Yoga", mode: "booking", colour: "orange", description: "", groupIds: [] }, yoga)).toEqual({
    name: "Yoga",
    attendance_mode: "booking",
  });
});

test("the colour is sent when it differs: from the default on a new type, from the current one on an edit", () => {
  expect(toBody({ name: "Pilates", mode: "rsvp", colour: "blue", description: "", groupIds: [] }, undefined)).toEqual({
    name: "Pilates",
    colour: "blue",
  });
  const yoga = type({ colour: "green" });
  expect(toBody(typeForm(yoga), yoga)).toBeNull();
  expect(toBody({ ...typeForm(yoga), colour: "peach" }, yoga)).toEqual({ name: "Yoga", colour: "peach" });
});

test("the description is sent when new or changed, and empty text clears it", () => {
  expect(toBody({ name: "Pilates", mode: "rsvp", colour: "orange", description: " Bring a mat. ", groupIds: [] }, undefined)).toEqual(
    {
      name: "Pilates",
      description: "Bring a mat.",
    },
  );
  const yoga = type({ description: "Bring a mat." });
  expect(toBody(typeForm(yoga), yoga)).toBeNull();
  expect(toBody({ ...typeForm(yoga), description: "Shoes provided." }, yoga)).toEqual({
    name: "Yoga",
    description: "Shoes provided.",
  });
  expect(toBody({ ...typeForm(yoga), description: "  " }, yoga)).toEqual({ name: "Yoga", description: "" });
  expect(typeForm(type()).description).toBe("");
});

test("the groups are sent when they differ, in any order, and Everyone is the empty list", () => {
  const body = (groupIds: string[], t?: ClassType) => toBody({ ...typeForm(t), name: "Yoga", groupIds }, t);
  expect(body([], undefined)).toEqual({ name: "Yoga" });
  expect(body(["k"], undefined)).toEqual({ name: "Yoga", group_ids: ["k"] });
  const kids = type({ group_ids: ["k", "t"] });
  expect(body(["t", "k"], kids)).toBeNull();
  expect(body([], kids)).toEqual({ name: "Yoga", group_ids: [] });
  expect(typeForm(kids).groupIds).toEqual(["k", "t"]);
});

test("a group chip toggles in the list", () => {
  expect(toggleGroup([], "k")).toEqual(["k"]);
  expect(toggleGroup(["k", "t"], "k")).toEqual(["t"]);
});

test("a row names the groups, or nothing for Everyone", () => {
  const groups = [
    { id: "k", name: "Kids" },
    { id: "t", name: "Teens" },
  ];
  const [row] = typeRows(t, [type({ group_ids: ["k", "t", "gone"] })], [{ class_type_id: "1" }], groups);
  expect(row.note).toBe("RSVP \u00b7 Kids, Teens \u00b7 1 weekly class");
  expect(typeRows(t, [type()], [], groups)[0].note).toBe("RSVP");
});

test("a row carries its type's colour", () => {
  expect(typeRows(t, [type({ colour: "purple" })], [])[0].colour).toBe("purple");
});

test("the API's refusals become outcomes with a message", () => {
  expect(typeOutcome(409, "class_type_name_taken")).toBe("nameTaken");
  expect(typeOutcome(403, "module_disabled")).toBe("noModule");
  expect(typeOutcome(403, "insufficient_role")).toBe("notOwner");
  expect(typeOutcome(404, "class_type_not_found")).toBe("gone");
  expect(typeOutcome(422, "invalid_group")).toBe("badGroup");
  expect(typeOutcome(500, undefined)).toBe("error");
  expect(typeMessage(t, "ok")).toBeNull();
  expect(typeMessage(t, "nameTaken")).toMatch(/already/);
});

test("each row says how people join and how many weekly classes use the type", () => {
  const types = [
    type({ id: "a", name: "Yoga" }),
    type({ id: "b", name: "Spin", attendance_mode: "booking" }),
    type({ id: "c", name: "Pilates" }),
  ];
  const series = [{ class_type_id: "a" }, { class_type_id: "a" }, { class_type_id: "b" }];

  expect(typeRows(t, types, series)).toEqual([
    { id: "a", name: "Yoga", colour: "orange", note: "RSVP \u00b7 2 weekly classes" },
    { id: "b", name: "Spin", colour: "orange", note: "Booking \u00b7 1 weekly class" },
    { id: "c", name: "Pilates", colour: "orange", note: "RSVP" },
  ]);
  expect(typeRows(t, types, [])[0].note).toBe("RSVP"); // without the weekly list (it did not load)
});
