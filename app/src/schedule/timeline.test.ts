import { makeTranslator } from "@/i18n/translate";

import { entryStatus, loadedEnough, mergePages, noteMeta, sharedNotes, statusLabel, type TimelineEntry } from "./timeline";

const t = makeTranslator("en");
const NOW = Date.parse("2026-10-29T12:00:00Z");

const entry = (over: Partial<TimelineEntry> = {}): TimelineEntry => ({
  session_id: "s1",
  starts_at: "2026-10-28T12:00:00Z",
  class_type_name: "Pilates",
  status: "scheduled",
  booking: null,
  attended: null,
  summary: null,
  notes: [],
  ...over,
});

test("a recorded answer decides, and a cancelled class is cancelled whatever else is recorded", () => {
  expect(entryStatus(entry({ attended: true }), NOW)).toBe("attended");
  expect(entryStatus(entry({ attended: false }), NOW)).toBe("missed");
  expect(entryStatus(entry({ status: "cancelled", attended: true }), NOW)).toBe("cancelled");
});

test("with nothing recorded a class ahead is upcoming and one that is over has no record", () => {
  expect(entryStatus(entry({ starts_at: "2026-10-29T12:00:01Z" }), NOW)).toBe("upcoming");
  expect(entryStatus(entry({ starts_at: "2026-10-29T12:00:00Z" }), NOW)).toBe("noRecord"); // started
  expect(entryStatus(entry({ starts_at: "2026-10-01T12:00:00Z" }), NOW)).toBe("noRecord");
});

test("each status has its own words", () => {
  const labels = (["cancelled", "attended", "missed", "upcoming", "noRecord"] as const).map((s) => statusLabel(t, s));

  expect(new Set(labels).size).toBe(5);
  expect(statusLabel(t, "missed")).toBe("Didn't attend");
});

test("a new page is added after the ones shown, and a class already shown is not repeated", () => {
  const a = entry({ session_id: "a" });
  const b = entry({ session_id: "b" });
  const c = entry({ session_id: "c" });

  expect(mergePages([a, b], [c]).map((e) => e.session_id)).toEqual(["a", "b", "c"]);
  expect(mergePages([a, b], [b, c]).map((e) => e.session_id)).toEqual(["a", "b", "c"]);
  expect(mergePages([], [a])).toEqual([a]);
  expect(mergePages([a], [])).toEqual([a]);
});

test("future classes alone are not enough: pages are loaded until they pass the last month", () => {
  const at = (id: string, starts_at: string) => entry({ session_id: id, starts_at });
  const ahead = at("ahead", "2026-11-05T12:00:00Z");
  const thisMonth = at("recent", "2026-10-01T12:00:00Z");
  const older = at("older", "2026-09-26T12:00:00Z");
  expect(loadedEnough([], NOW)).toBe(false);
  expect(loadedEnough([ahead], NOW)).toBe(false);
  expect(loadedEnough([ahead, thisMonth], NOW)).toBe(false);
  expect(loadedEnough([ahead, thisMonth, older], NOW)).toBe(true);
});

test("a screen about one class needs that class, however old it is", () => {
  const older = entry({ session_id: "older", starts_at: "2026-01-01T12:00:00Z" });
  const wanted = entry({ session_id: "wanted", starts_at: "2025-12-01T12:00:00Z" });
  expect(loadedEnough([older], NOW, "wanted")).toBe(false);
  expect(loadedEnough([older, wanted], NOW, "wanted")).toBe(true);
});

test("staff see who wrote a note and whether it is shared, a member sees who wrote it", () => {
  expect(noteMeta(t, { author_name: "Cody", shared_with_member: true })).toBe("Cody · Shared");
  expect(noteMeta(t, { author_name: "Olivia", shared_with_member: false })).toBe("Olivia · Staff only");
  expect(noteMeta(t, { author_name: "Cody" })).toBe("From Cody");
});

const note = (id: string, shared?: boolean) => ({ id, body: id, created_at: "x", author_name: "Cody", shared_with_member: shared });

test("a note with no flag is kept, one marked private is not", () => {
  expect(sharedNotes({ notes: [note("a"), note("b", true), note("c", false)] }).map((n) => n.id)).toEqual(["a", "b"]);
});
