import type { Counts } from "./attendance-counts";
import { attendanceByClass, attendanceGlance, attendanceRate, coachAttendance, FEW_GOING, firstStep, needsAttention, perCoach, studioToday, weekGlance, type Plans } from "./owner-home";
import type { ScheduledSession } from "./use-schedule";

const at = (d: number, h: number) => `2026-11-${String(d).padStart(2, "0")}T${String(h).padStart(2, "0")}:00:00Z`;
const make = (id: string, d: number, h: number, over: Partial<ScheduledSession> = {}) =>
  ({
    id,
    coach_id: "a",
    status: "scheduled",
    capacity: 10,
    starts_at: at(d, h),
    ends_at: at(d, h + 1),
    ...over,
  }) as ScheduledSession;
const plan = (going: number, waitlist = 0) => ({ going, waitlist });
const now = Date.parse(at(3, 8));
const five: Plans = { full: plan(5, 2) };
const plans = (p: Plans): Plans => p;

test("today holds every coach's classes that are not cancelled, in time order", () => {
  const list = [make("late", 3, 19), make("early", 3, 7, { coach_id: "b" }), make("gone", 3, 10, { status: "cancelled" }), make("tomorrow", 4, 7)];
  expect(studioToday(list, now, "UTC").map((s) => s.id)).toEqual(["early", "late"]);
});

test("a full class with people waiting needs attention as full", () => {
  const list = [make("full", 4, 7, { capacity: 5 })];
  expect(needsAttention(list, five, now)).toEqual([{ session: list[0], kind: "full" }]);
});

test("a full class with nobody waiting is fine", () => {
  expect(needsAttention([make("full", 4, 7, { capacity: 5 })], plans({ full: plan(5) }), now)).toEqual([]);
});

test("fewer than the threshold going is few; exactly the threshold is not", () => {
  const list = [make("few", 4, 7), make("ok", 4, 9)];
  const p = plans({ few: plan(FEW_GOING - 1), ok: plan(FEW_GOING) });
  expect(needsAttention(list, p, now).map((a) => [a.session.id, a.kind])).toEqual([["few", "few"]]);
});

test("a class nobody answered about has no row and counts as nobody going", () => {
  expect(needsAttention([make("empty", 4, 7)], {}, now)).toHaveLength(1);
});

test("a class with no seat limit can still have few going", () => {
  expect(needsAttention([make("open", 4, 7, { capacity: null })], plans({ open: plan(1) }), now)).toHaveLength(1);
});

test("cancelled and past classes never need attention", () => {
  const list = [make("c", 4, 7, { status: "cancelled" }), make("past", 3, 6)];
  expect(needsAttention(list, {}, now)).toEqual([]);
});

test("the week counts held classes, cancelled ones, people going and classes per day", () => {
  const list = [make("m", 2, 7), make("m2", 2, 18), make("w", 4, 7), make("x", 4, 9, { status: "cancelled" })];
  const p = plans({ m: plan(5), m2: plan(5), w: plan(5), x: plan(9) });
  const g = weekGlance(list, p, Date.parse(at(2, 0)), "UTC");
  expect([g.classes, g.cancelled, g.seatsTaken]).toEqual([3, 1, 15]);
  expect(g.days.map((d) => d.classes)).toEqual([2, 0, 1, 0, 0, 0, 0]);
});

test("coaches are listed busiest first with their classes and people going", () => {
  const list = [make("1", 2, 7), make("2", 3, 7, { coach_id: "b" }), make("3", 4, 7, { coach_id: "b" })];
  const p = plans({ "1": plan(5), "2": plan(5), "3": plan(5) });
  expect(perCoach(list, p)).toEqual([
    { coachId: "b", classes: 2, going: 10 },
    { coachId: "a", classes: 1, going: 5 },
  ]);
});

const seen = (came: number, didntShow: number, notMarked = 0): Counts => ({ going: 0, maybe: 0, waitlist: 0, came, didntShow, notMarked });
const after = Date.parse(at(3, 12));

test("the rate is the share of marked people who came; nobody marked gives none", () => {
  expect(attendanceRate(3, 1)).toBe(75);
  expect(attendanceRate(0, 0)).toBeNull();
  expect(attendanceRate(0, 2)).toBe(0);
});

test("the week so far adds up started classes only and keeps not marked apart", () => {
  const list = [make("a", 2, 7), make("b", 3, 7), make("later", 3, 19), make("x", 2, 9, { status: "cancelled" })];
  const c = { a: seen(3, 1), b: seen(2, 0, 2), later: seen(9, 9), x: seen(9, 9) };
  expect(attendanceGlance(list, c, after)).toEqual({ came: 5, didntShow: 1, notMarked: 2, rate: 83 });
});

test("a week with nobody marked has no rate", () => {
  expect(attendanceGlance([make("a", 2, 7)], { a: seen(0, 0, 4) }, after).rate).toBeNull();
});

test("classes come lowest rate first, with no rate last, and empty classes are left out", () => {
  const list = [make("good", 2, 7), make("bad", 2, 9), make("unmarked", 2, 11), make("empty", 2, 13)];
  const c = { good: seen(4, 0), bad: seen(1, 3), unmarked: seen(0, 0, 2), empty: seen(0, 0) };
  expect(attendanceByClass(list, c, after).map((r) => r.session.id)).toEqual(["bad", "good", "unmarked"]);
});

test("each coach gets a rate and their no-shows from started classes", () => {
  const list = [make("1", 2, 7), make("2", 3, 7, { coach_id: "b" }), make("3", 2, 9, { coach_id: "b" }), make("later", 3, 19)];
  const c = { "1": seen(4, 1), "2": seen(1, 1), "3": seen(3, 0), later: seen(0, 5) };
  expect(coachAttendance(list, c, after)).toEqual(
    new Map([
      ["a", { didntShow: 1, rate: 80 }],
      ["b", { didntShow: 1, rate: 80 }],
    ]),
  );
});

test("a new studio is asked for a class type first, then for a class, then for nothing", () => {
  expect(firstStep(0, 0)).toBe("type");
  expect(firstStep(1, 0)).toBe("class");
  expect(firstStep(1, 1)).toBeNull();
});
