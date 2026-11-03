import { happened, hasStarted, toCounts } from "./attendance-counts";

const counts = toCounts({
  session_id: "s",
  starts_at: "2026-11-04T10:00:00Z",
  going: 8,
  maybe: 2,
  waitlist: 1,
  came: 5,
  didnt_show: 1,
  not_marked: 2,
});
const NOW = Date.parse("2026-11-04T10:00:00Z");

test("the API's names become the app's", () => {
  expect(counts).toEqual({ going: 8, maybe: 2, waitlist: 1, came: 5, didntShow: 1, notMarked: 2 });
});

test("a class has started from its start time on", () => {
  expect(hasStarted("2026-11-04T10:00:00Z", NOW - 1)).toBe(false);
  expect(hasStarted("2026-11-04T10:00:00Z", NOW)).toBe(true);
});

test("before the class starts there is nothing that happened yet", () => {
  expect(happened(counts, "2026-11-04T10:00:00Z", NOW - 60_000)).toEqual([]);
});

test("once it has started: came, didn't show, not marked, in that order", () => {
  expect(happened(counts, "2026-11-04T10:00:00Z", NOW)).toEqual([
    { key: "came", value: 5 },
    { key: "didntShow", value: 1 },
    { key: "notMarked", value: 2 },
  ]);
});

test("without numbers there is nothing to show", () => {
  expect(happened(undefined, "2026-11-04T10:00:00Z", NOW)).toEqual([]);
});
