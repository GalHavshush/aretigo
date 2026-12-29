import { makeTranslator } from "@/i18n/translate";

import { personRow, searchPeople, visitNote, type Member } from "./people";
import type { Group } from "./groups";

const t = makeTranslator("en");
const nina: Member = { user_id: "u1", participant_id: "p1", name: "Nina", role: "coach", email: "nina@example.com", group_id: "g1", last_visit: null };

test("a row shows the name and the role in words", () => {
  expect(personRow(t, nina)).toEqual({ label: "Nina", value: "Coach" });
});

const groups = [{ id: "g1", name: "Adults" }] as Group[];
const now = Date.parse("2026-12-29T10:00:00Z");
const note = (last_visit: string | null, group_id: string | null = "g1", tr = t) =>
  visitNote(tr, { group_id, last_visit }, groups, now, "Asia/Jerusalem");

test("the second line is the group and the last visit, or that there is none", () => {
  expect(note("2026-12-12T08:00:00Z")).toBe("Adults · Last visit 12 Dec");
  expect(note(null)).toBe("Adults · No visits yet");
  expect(note("2026-12-12T08:00:00Z", "g1", makeTranslator("he"))).toContain("ביקור אחרון");
});

test("a visit in an earlier year says which year, by the studio's clock", () => {
  expect(note("2025-11-03T08:00:00Z")).toBe("Adults · Last visit 3 Nov 2025");
  expect(note("2025-12-31T22:30:00Z")).toBe("Adults · Last visit 1 Jan"); // already 2026 in Jerusalem
});

test("a group that is not known (still loading) is left out", () => {
  expect(note(null, "g9")).toBe("No visits yet");
  expect(note(null, null)).toBe("No visits yet");
});

const group: Member[] = [
  nina,
  { user_id: "u2", participant_id: "p2", name: "José Álvarez", role: "member", email: "jose@example.com", group_id: "g1", last_visit: null },
  { user_id: "u3", participant_id: "p3", name: "Maya", role: "member", email: null, group_id: "g1", last_visit: null },
];

test("search finds a name or an email, in any case and without accents", () => {
  expect(searchPeople(group, "NINA").map((m) => m.name)).toEqual(["Nina"]);
  expect(searchPeople(group, "jose alv").map((m) => m.name)).toEqual(["José Álvarez"]); // a phrase inside the name
  expect(searchPeople(group, "alvarez").map((m) => m.name)).toEqual(["José Álvarez"]);
  expect(searchPeople(group, "jose@").map((m) => m.name)).toEqual(["José Álvarez"]);
});

test("an empty or blank search shows everyone, a miss shows no one", () => {
  expect(searchPeople(group, "")).toEqual(group);
  expect(searchPeople(group, "   ")).toEqual(group);
  expect(searchPeople(group, "zzz")).toEqual([]);
});

test("a person without an email is found by name only", () => {
  expect(searchPeople(group, "maya").map((m) => m.name)).toEqual(["Maya"]);
  expect(searchPeople(group, "null")).toEqual([]);
});
