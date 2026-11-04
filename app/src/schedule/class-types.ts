// The rules of the "Class types" screens, kept apart from the screens so they can be tested.
import type { components } from "@/api/schema";
import type { Translator } from "@/i18n/translate";
import type { ClassColour } from "@/theme/tokens";

import type { Group } from "./groups";

export type ClassType = components["schemas"]["ClassTypeOut"];
export type Mode = "rsvp" | "booking";
export type ClassTypeForm = { name: string; mode: Mode; colour: ClassColour; description: string; groupIds: string[] };
export type ClassTypeBody = {
  name: string;
  attendance_mode?: Mode;
  colour?: ClassColour;
  description?: string;
  group_ids?: string[];
};

/** The list is fetched with the archived ones; active first-class, archived kept apart (already sorted by name). */
export const splitTypes = (types: ClassType[]) => ({
  active: types.filter((c) => c.archived_at === null),
  archived: types.filter((c) => c.archived_at !== null),
});

export type TypeRow = { id: string; name: string; note: string; colour: string };

/** "RSVP · 3 weekly classes" for each class type on offer; the weekly part only when there is one. */
export function typeRows(
  t: Translator,
  types: ClassType[],
  series: { class_type_id: string }[],
  groups: Group[] = [],
): TypeRow[] {
  return types.map((c) => {
    const weekly = series.filter((s) => s.class_type_id === c.id).length;
    const mode = t(c.attendance_mode === "booking" ? "classTypes.booking" : "classTypes.rsvp");
    const parts = [mode, groupNames(groups, c.group_ids), weekly > 0 ? t.count("classTypes.weekly", weekly) : ""];
    return { id: c.id, name: c.name, colour: c.colour, note: parts.filter(Boolean).join(" \u00b7 ") };
  });
}

/** "Kids, Teens" for the groups a class type is for, in the order given; empty for Everyone (no groups). A group that is gone is skipped. */
export const groupNames = (groups: Group[], ids: string[]) =>
  ids
    .map((id) => groups.find((g) => g.id === id)?.name)
    .filter(Boolean)
    .join(", ");

/** Tapping a group chip adds or removes it; the "Everyone" chip is the empty list. */
export const toggleGroup = (ids: string[], id: string) => (ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id]);

const sameIds = (a: string[], b: string[]) => a.length === b.length && a.every((id) => b.includes(id));

export const typeForm = (type: ClassType | undefined): ClassTypeForm => ({
  name: type?.name ?? "",
  mode: type?.attendance_mode === "booking" ? "booking" : "rsvp",
  colour: (type?.colour ?? "orange") as ClassColour,
  description: type?.description ?? "",
  groupIds: type?.group_ids ?? [],
});

/** Booking is offered when the studio has the module, or when the type already is one (so it shows as chosen). */
export const modeChoices = (modules: string[], current: Mode): Mode[] =>
  modules.includes("booking") || current === "booking" ? ["rsvp", "booking"] : ["rsvp"];

/** The body of POST (type undefined) or PUT: the name, and the mode, colour and description only when new (and not the default) or changed. Empty text clears the description. Null = nothing to save. */
export function toBody(form: ClassTypeForm, type: ClassType | undefined): ClassTypeBody | null {
  const name = form.name.trim();
  if (name === "") return null;
  const was = typeForm(type);
  const description = form.description.trim();
  if (
    type &&
    name === type.name &&
    form.mode === was.mode &&
    form.colour === was.colour &&
    description === was.description &&
    sameIds(form.groupIds, was.groupIds)
  )
    return null;
  const body: ClassTypeBody = { name };
  if (form.mode !== was.mode) body.attendance_mode = form.mode;
  if (form.colour !== was.colour) body.colour = form.colour;
  if (description !== was.description) body.description = description;
  if (!sameIds(form.groupIds, was.groupIds)) body.group_ids = form.groupIds;
  return body;
}

export type TypeOutcome = "ok" | "nameTaken" | "noModule" | "badGroup" | "gone" | "notOwner" | "unreachable" | "error";

export function typeOutcome(status: number, detail: unknown): TypeOutcome {
  if (status === 409 && detail === "class_type_name_taken") return "nameTaken";
  if (status === 403 && detail === "module_disabled") return "noModule";
  if (status === 422 && detail === "invalid_group") return "badGroup";
  if (status === 403) return "notOwner";
  if (status === 404) return "gone";
  return "error";
}

/** The message under the Save or Archive button after a try; null when it worked. */
export function typeMessage(t: Translator, outcome: TypeOutcome): string | null {
  switch (outcome) {
    case "ok":
      return null;
    case "nameTaken":
      return t("classTypes.nameTaken");
    case "noModule":
      return t("classTypes.noModule");
    case "badGroup":
      return t("classTypes.badGroup");
    case "gone":
      return t("classTypes.gone");
    case "notOwner":
      return t("classTypes.notOwner");
    case "unreachable":
      return t("common.cantReach");
    case "error":
      return t("common.wentWrong");
  }
}
