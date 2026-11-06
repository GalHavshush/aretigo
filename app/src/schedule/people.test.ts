import { makeTranslator } from "@/i18n/translate";

import { personRow, type Member } from "./people";

const t = makeTranslator("en");
const nina: Member = { user_id: "u1", participant_id: "p1", name: "Nina", role: "coach", email: "nina@example.com" };

test("a row shows the name, the role in words and the email an owner is sent", () => {
  expect(personRow(t, nina)).toEqual({ label: "Nina", value: "Coach", note: "nina@example.com" });
});

test("without an email (a coach is not sent one) there is no second line", () => {
  expect(personRow(t, { ...nina, email: null }).note).toBeUndefined();
});
