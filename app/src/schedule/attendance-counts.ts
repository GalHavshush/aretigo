// The numbers a staff screen shows per class: the plan, and once the class has started, what happened.
import type { components } from "@/api/schema";

type ClassCounts = components["schemas"]["ClassCounts"];

export type Counts = {
  going: number;
  maybe: number;
  waitlist: number;
  came: number;
  didntShow: number;
  notMarked: number;
};

export const toCounts = (c: ClassCounts): Counts => ({
  going: c.going,
  maybe: c.maybe,
  waitlist: c.waitlist,
  came: c.came,
  didntShow: c.didnt_show,
  notMarked: c.not_marked,
});

/** What happened is only worth showing once the class has started; before that it is all zeros. */
export const hasStarted = (startsAt: string, now: number) => Date.parse(startsAt) <= now;

/** The three "what happened" figures, or none when the class has not started or has no numbers yet. */
export function happened(c: Counts | undefined, startsAt: string, now: number) {
  if (!c || !hasStarted(startsAt, now)) return [];
  return [
    { key: "came" as const, value: c.came },
    { key: "didntShow" as const, value: c.didntShow },
    { key: "notMarked" as const, value: c.notMarked },
  ];
}
