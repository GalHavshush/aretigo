import { makeTranslator } from "@/i18n/translate";

import { authorLabel, canChange, canSaveNote, noteMessage, noteOutcome, standaloneNotes, type StandaloneNote } from "./notes";

const t = makeTranslator("en");
const note = (over: Partial<StandaloneNote> = {}): StandaloneNote => ({
  id: "n1",
  session_id: null,
  author_id: "me",
  author_name: "Priya Nair",
  body: "Knee is better.",
  shared_with_member: false,
  created_at: "2026-11-08T10:00:00Z",
  ...over,
});

test("notes written inside a class report are left out, the order is kept", () => {
  const list = [note({ id: "a" }), note({ id: "b", session_id: "s1" }), note({ id: "c" })];
  expect(standaloneNotes(list).map((n) => n.id)).toEqual(["a", "c"]);
});

test("an owner changes any note, a coach only their own, anyone else nothing", () => {
  expect(canChange("owner", note({ author_id: "other" }), "me")).toBe(true);
  expect(canChange("coach", note(), "me")).toBe(true);
  expect(canChange("coach", note({ author_id: "other" }), "me")).toBe(false);
  expect(canChange("member", note(), "me")).toBe(false);
  expect(canChange("coach", note(), undefined)).toBe(false);
  expect(canChange(undefined, note(), "me")).toBe(false);
});

test("a new note needs text; an existing one needs a change", () => {
  expect(canSaveNote("", false)).toBe(false);
  expect(canSaveNote("   ", true)).toBe(false);
  expect(canSaveNote("Hello", false)).toBe(true);
  const saved = note();
  expect(canSaveNote("Knee is better.", false, saved)).toBe(false);
  expect(canSaveNote("  Knee is better.  ", false, saved)).toBe(false); // spaces alone are no change
  expect(canSaveNote("Knee is better.", true, saved)).toBe(true);
  expect(canSaveNote("Knee is worse.", false, saved)).toBe(true);
  expect(canSaveNote("", false, saved)).toBe(false);
});

test("your own note says You, someone else's says their name", () => {
  expect(authorLabel(t, note(), "me")).toBe("You");
  expect(authorLabel(t, note({ author_id: "other", author_name: "Daniel Cohen" }), "me")).toBe("Daniel Cohen");
  expect(authorLabel(t, note(), undefined)).toBe("Priya Nair"); // not signed in as anyone: the name
});

test("each refusal has its own outcome and its own message", () => {
  expect(noteOutcome(403)).toBe("notYours");
  expect(noteOutcome(404)).toBe("gone");
  expect(noteOutcome(500)).toBe("error");
  expect(noteOutcome(422)).toBe("error");
  expect(noteMessage(t, "ok")).toBeNull();
  const texts = (["notYours", "gone", "unreachable", "error"] as const).map((o) => noteMessage(t, o));
  expect(new Set(texts).size).toBe(4);
  expect(texts.every((x) => typeof x === "string" && x.length > 0)).toBe(true);
});
