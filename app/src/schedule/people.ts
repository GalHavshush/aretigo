// The rules of the "People" screen, kept apart from the screen so they can be tested.
import type { components } from "@/api/schema";
import { roleLabel } from "@/auth/role";
import type { Translator } from "@/i18n/translate";

export type Member = components["schemas"]["MemberOut"];

/** What a row says: the name, the role, and the email when the server sent one (owners only). */
export const personRow = (t: Translator, m: Member) => ({
  label: m.name,
  value: roleLabel(t, m.role),
  note: m.email ?? undefined,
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
