// The rules of the "Groups" screen, kept apart from the screen so they can be tested.
import type { components } from "@/api/schema";
import type { Translator } from "@/i18n/translate";

export type Group = components["schemas"]["GroupOut"];

/** The names of the groups a class type is for, in the order given; empty for Everyone (no groups). A group id that is gone is skipped. */
export const groupLabels = (groups: Group[], ids: string[]): string[] =>
  ids.flatMap((id) => groups.find((g) => g.id === id)?.name ?? []);

/**
 * What a staff member's group filter lets through: everything when no group is chosen, otherwise the
 * classes made for that group and the ones made for everyone (a class type with no groups).
 * `typeGroupIds` maps a class type id to the ids of its groups.
 */
export function forGroup<S extends { class_type_id: string }>(
  sessions: S[],
  typeGroupIds: Record<string, string[]>,
  groupId: string | null,
): S[] {
  if (groupId === null) return sessions;
  return sessions.filter((s) => {
    const ids = typeGroupIds[s.class_type_id] ?? [];
    return ids.length === 0 || ids.includes(groupId);
  });
}

/** The name of a group by id, or null when it is not in the list (gone, or the list has not loaded). */
export const groupName = (groups: Group[], id: string): string | null => groups.find((g) => g.id === id)?.name ?? null;

/** Whether the name can be sent: not empty, and for an existing group different from the one it has. */
export const canSave = (name: string, group: Group | undefined) => {
  const trimmed = name.trim();
  return trimmed !== "" && trimmed !== group?.name;
};

export type GroupOutcome = "ok" | "nameTaken" | "lastGroup" | "inUse" | "gone" | "notOwner" | "unreachable" | "error";

export function groupOutcome(status: number, detail: unknown): GroupOutcome {
  if (status === 409 && detail === "group_name_taken") return "nameTaken";
  if (status === 409 && detail === "last_group") return "lastGroup";
  if (status === 409 && detail === "group_in_use") return "inUse";
  if (status === 403) return "notOwner";
  if (status === 404) return "gone";
  return "error";
}

/** The message under the buttons after a try; null when it worked. */
export function groupMessage(t: Translator, outcome: GroupOutcome): string | null {
  switch (outcome) {
    case "ok":
      return null;
    case "nameTaken":
      return t("groups.nameTaken");
    case "lastGroup":
      return t("groups.lastGroup");
    case "inUse":
      return t("groups.inUse");
    case "gone":
      return t("groups.gone");
    case "notOwner":
      return t("groups.notOwner");
    case "unreachable":
      return t("common.cantReach");
    case "error":
      return t("common.wentWrong");
  }
}
