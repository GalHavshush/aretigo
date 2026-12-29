// What the owner's Home shows, worked out from the week's sessions and kept apart from the screen so it can be tested.
import { hasStarted, type Counts } from "./attendance-counts";
import { addDays, dayKey } from "./time";
import type { ScheduledSession } from "./use-schedule";

/** A class with fewer people going than this needs attention. */
export const FEW_GOING = 3;

const live = (s: ScheduledSession) => s.status !== "cancelled";
/** Who is going and waiting, per class id (from the attendance counts); a class without a row has nobody. */
export type Plans = Record<string, { going: number; waitlist: number }>;
const going = (s: ScheduledSession, plans: Plans) => plans[s.id]?.going ?? 0;
const byStart = (a: ScheduledSession, b: ScheduledSession) => Date.parse(a.starts_at) - Date.parse(b.starts_at);

/** Every coach's classes today that still count (not cancelled), in time order. */
export function studioToday(sessions: ScheduledSession[], now: number, timeZone: string) {
  const today = dayKey(now, timeZone);
  return sessions.filter((s) => live(s) && dayKey(Date.parse(s.starts_at), timeZone) === today).sort(byStart);
}

export type Attention = { session: ScheduledSession; kind: "full" | "few" };

/** Classes still to come in the shown week that are full with people waiting, or have few going. */
export function needsAttention(sessions: ScheduledSession[], plans: Plans, now: number): Attention[] {
  const found: Attention[] = [];
  for (const s of [...sessions].sort(byStart)) {
    if (!live(s) || Date.parse(s.starts_at) <= now) continue;
    const full = s.capacity !== null && going(s, plans) >= s.capacity && (plans[s.id]?.waitlist ?? 0) > 0;
    if (full) found.push({ session: s, kind: "full" });
    else if (going(s, plans) < FEW_GOING) found.push({ session: s, kind: "few" });
  }
  return found;
}

/** The week in numbers: classes held or to come, cancelled ones, people going, and classes per day from `weekStart`. */
export function weekGlance(sessions: ScheduledSession[], plans: Plans, weekStart: number, timeZone: string) {
  const held = sessions.filter(live);
  const days = Array.from({ length: 7 }, (_, i) => {
    const dayStart = addDays(weekStart, i, timeZone);
    return { dayStart, classes: held.filter((s) => dayKey(Date.parse(s.starts_at), timeZone) === dayKey(dayStart, timeZone)).length };
  });
  return {
    classes: held.length,
    cancelled: sessions.length - held.length,
    seatsTaken: held.reduce((n, s) => n + going(s, plans), 0),
    days,
  };
}

/** Per coach: how many classes they teach this week and how many people are going, busiest first. */
export function perCoach(sessions: ScheduledSession[], plans: Plans) {
  const by = new Map<string, { coachId: string; classes: number; going: number }>();
  for (const s of sessions.filter(live)) {
    const row = by.get(s.coach_id) ?? { coachId: s.coach_id, classes: 0, going: 0 };
    row.classes += 1;
    row.going += going(s, plans);
    by.set(s.coach_id, row);
  }
  return [...by.values()].sort((a, b) => b.classes - a.classes || b.going - a.going);
}

/** Share of marked people who came, in whole percent: came ÷ (came + didn't show). Nobody marked gives none. */
export function attendanceRate(came: number, didntShow: number): number | null {
  return came + didntShow === 0 ? null : Math.round((100 * came) / (came + didntShow));
}

/** Classes that count for attendance: not cancelled and already started. */
const happened = (sessions: ScheduledSession[], now: number) =>
  sessions.filter((s) => live(s) && hasStarted(s.starts_at, now));

/** The week's classes so far in one set of figures; people who planned to go and were never marked stay apart. */
export function attendanceGlance(sessions: ScheduledSession[], counts: Record<string, Counts>, now: number) {
  let came = 0;
  let didntShow = 0;
  let notMarked = 0;
  for (const s of happened(sessions, now)) {
    came += counts[s.id]?.came ?? 0;
    didntShow += counts[s.id]?.didntShow ?? 0;
    notMarked += counts[s.id]?.notMarked ?? 0;
  }
  return { came, didntShow, notMarked, rate: attendanceRate(came, didntShow) };
}

/** Each started class that has anyone to report on, the lowest rate first (no rate last), then the newest. */
export function attendanceByClass(sessions: ScheduledSession[], counts: Record<string, Counts>, now: number) {
  return happened(sessions, now)
    .flatMap((session) => {
      const c = counts[session.id];
      if (!c || c.came + c.didntShow + c.notMarked === 0) return [];
      return [{ session, came: c.came, didntShow: c.didntShow, notMarked: c.notMarked, rate: attendanceRate(c.came, c.didntShow) }];
    })
    .sort((a, b) => (a.rate ?? 101) - (b.rate ?? 101) || byStart(b.session, a.session));
}

/** Per coach, over the classes that have started: the rate and the number who did not show. */
export function coachAttendance(sessions: ScheduledSession[], counts: Record<string, Counts>, now: number) {
  const by = new Map<string, { came: number; didntShow: number }>();
  for (const s of happened(sessions, now)) {
    const row = by.get(s.coach_id) ?? { came: 0, didntShow: 0 };
    row.came += counts[s.id]?.came ?? 0;
    row.didntShow += counts[s.id]?.didntShow ?? 0;
    by.set(s.coach_id, row);
  }
  return new Map([...by].map(([id, r]) => [id, { didntShow: r.didntShow, rate: attendanceRate(r.came, r.didntShow) }]));
}

/** What a studio with an empty week needs next: its first class type, then a class; null once it has both. */
export const firstStep = (classTypes: number, classesThisWeek: number): "type" | "class" | null =>
  classTypes === 0 ? "type" : classesThisWeek === 0 ? "class" : null;
