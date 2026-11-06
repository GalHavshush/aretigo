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
