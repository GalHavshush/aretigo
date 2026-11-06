import { makeTranslator } from "@/i18n/translate";

import { personRow, searchPeople, type Member } from "./people";

const t = makeTranslator("en");
const nina: Member = { user_id: "u1", participant_id: "p1", name: "Nina", role: "coach", email: "nina@example.com" };

test("a row shows the name, the role in words and the email an owner is sent", () => {
  expect(personRow(t, nina)).toEqual({ label: "Nina", value: "Coach", note: "nina@example.com" });
});

test("without an email (a coach is not sent one) there is no second line", () => {
  expect(personRow(t, { ...nina, email: null }).note).toBeUndefined();
});

const group: Member[] = [
  nina,
  { user_id: "u2", participant_id: "p2", name: "José Álvarez", role: "member", email: "jose@example.com" },
  { user_id: "u3", participant_id: "p3", name: "Maya", role: "member", email: null },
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
