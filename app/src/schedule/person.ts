// The rules of the owner's "person" sheet on the People screen, kept apart from the sheet so they can be tested.
import type { Translator } from "@/i18n/translate";

import type { Member } from "./people";

/** An owner may remove anyone but themselves (leaving a studio is its own action). */
export const canRemove = (member: Member, myUserId: string | undefined) => member.user_id !== myUserId;

export type PersonOutcome =
  | "ok"
  | "lastOwner"
  | "coachBusy"
  | "gone"
  | "self"
  | "notOwner"
  | "demo"
  | "unreachable"
  | "error";

export function personOutcome(status: number, detail: unknown): PersonOutcome {
  if (status === 409 && detail === "last_owner") return "lastOwner";
  if (status === 409 && detail === "coach_has_upcoming_classes") return "coachBusy";
  if (status === 409 && detail === "cannot_remove_yourself") return "self";
  if (status === 404) return "gone";
  if (status === 403 && detail === "demo_account") return "demo";
  if (status === 403) return "notOwner";
  return "error";
}

/** The message in the sheet after a try; null when it worked. */
export function personMessage(t: Translator, outcome: PersonOutcome): string | null {
  switch (outcome) {
    case "ok":
      return null;
    case "lastOwner":
      return t("person.lastOwner");
    case "coachBusy":
      return t("person.coachBusy");
    case "gone":
      return t("person.gone");
    case "self":
      return t("person.self");
    case "notOwner":
      return t("person.notOwner");
    case "demo":
      return t("common.demoAccount");
    case "unreachable":
      return t("common.cantReach");
    case "error":
      return t("common.wentWrong");
  }
}
