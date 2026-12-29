// The rules of the "People" screen, kept apart from the screen so they can be tested.
import type { components } from "@/api/schema";
import { roleLabel } from "@/auth/role";
import type { Translator } from "@/i18n/translate";

import type { Group } from "./groups";
import { pastDate } from "./time";

export type Member = components["schemas"]["MemberOut"];

/** The second line of a row: "Adults · Last visit 12 Dec". Without the group while the groups are not loaded. */
export function visitNote(
  t: Translator,
  person: Pick<Member, "group_id" | "last_visit">,
  groups: Group[],
  now: number,
  timeZone: string,
): string {
  const visit = person.last_visit
    ? t("people.lastVisit", { date: pastDate(Date.parse(person.last_visit), now, timeZone, t.locale) })
    : t("people.noVisits");
  return t.join([groups.find((g) => g.id === person.group_id)?.name, visit]);
}

/** What a row says: the name and the role. */
export const personRow = (t: Translator, m: Member) => ({
  label: m.name,
  value: roleLabel(t, m.role),
});

/** The search box appears once the list is long enough to need it. */
export const SEARCH_FROM = 5;

// Lower case and without accents, so "jose" finds "José".
const plain = (value: string) => value.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

/** People whose name, or email (only owners are sent one), contains what was typed. Empty search: everyone. */
export function searchPeople<T extends { name: string; email?: string | null }>(people: T[], query: string): T[] {
  const wanted = plain(query.trim());
  if (wanted === "") return people;
  return people.filter((m) => plain(m.name).includes(wanted) || plain(m.email ?? "").includes(wanted));
}
