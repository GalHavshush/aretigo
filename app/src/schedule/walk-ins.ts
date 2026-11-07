// The rules of the walk-ins on the People screen (people without an account, steps 57a to 57c), kept
// apart from the screen and the sheets so they can be tested.
import type { components } from "@/api/schema";
import type { Translator } from "@/i18n/translate";

export type WalkIn = components["schemas"]["WalkInOut"];

const SHAPED_LIKE_AN_ADDRESS = /^\S+@\S+$/;

/** A name and a group are needed; the email may be left out, but if one is typed it must look like an address. */
export const canAddWalkIn = (name: string, email: string, groupId: string | null) =>
  groupId !== null && name.trim() !== "" && (email.trim() === "" || SHAPED_LIKE_AN_ADDRESS.test(email.trim()));

/** An invitation goes to an address, so the button waits for something shaped like one. */
export const canInviteWalkIn = (email: string) => SHAPED_LIKE_AN_ADDRESS.test(email.trim());

/** A row: the name, a "No app" badge, and for an owner (the only one sent emails) the address or its lack. */
export const walkInRow = (t: Translator, w: WalkIn) => ({
  label: w.name,
  value: t("walkIn.noApp"),
  note: w.email ?? undefined,
});

export type WalkInOutcome =
  | "ok"
  | "badEmail"
  | "badGroup"
  | "noEmail"
  | "gone"
  | "alreadyMember"
  | "pending"
  | "emailFailed"
  | "notAllowed"
  | "unreachable"
  | "error";

export function walkInOutcome(status: number, detail: unknown): WalkInOutcome {
  if (status === 404) return "gone";
  if (status === 409 && detail === "already_member") return "alreadyMember";
  if (status === 409 && detail === "invite_already_pending") return "pending";
  if (status === 422 && detail === "invalid_group") return "badGroup";
  if (status === 422 && detail === "email_required") return "noEmail";
  if (status === 422) return "badEmail"; // the framework's own check of the address
  if (status === 502) return "emailFailed";
  if (status === 403) return "notAllowed";
  return "error";
}

/** The message in the sheet after a try; null when it worked. */
export function walkInMessage(t: Translator, outcome: WalkInOutcome): string | null {
  switch (outcome) {
    case "ok":
      return null;
    case "badEmail":
      return t("invite.badEmail");
    case "badGroup":
      return t("invite.badGroup");
    case "noEmail":
      return t("walkIn.noEmail");
    case "gone":
      return t("walkIn.gone");
    case "alreadyMember":
      return t("invite.alreadyMember");
    case "pending":
      return t("invite.pending");
    case "emailFailed":
      return t("invite.emailFailed");
    case "notAllowed":
      return t("person.notOwner");
    case "unreachable":
      return t("common.cantReach");
    case "error":
      return t("common.wentWrong");
  }
}
