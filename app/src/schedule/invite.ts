// The rules of the "Invite" sheet on the People screen, kept apart from the sheet so they can be tested.
import type { components } from "@/api/schema";
import type { Translator } from "@/i18n/translate";

export type InviteBody = components["schemas"]["InviteIn"];
// The API leaves the role out only for a walk-in's invite (step 57b); this sheet always sends one.
export type InviteRole = NonNullable<InviteBody["role"]>;

export const INVITE_ROLES: InviteRole[] = ["member", "coach", "owner"];

/** Whether the form can be sent: something shaped like an address and a group. The server judges the address itself. */
export const canInvite = (email: string, groupId: string | null) => groupId !== null && /^\S+@\S+$/.test(email.trim());

export const inviteBody = (email: string, role: InviteRole, groupId: string): InviteBody => ({
  email: email.trim(),
  role,
  group_id: groupId,
});

export type InviteOutcome =
  | "ok"
  | "alreadyMember"
  | "pending"
  | "badEmail"
  | "badGroup"
  | "emailFailed"
  | "notOwner"
  | "unreachable"
  | "error";

export function inviteOutcome(status: number, detail: unknown): InviteOutcome {
  if (status === 409 && detail === "already_member") return "alreadyMember";
  if (status === 409 && detail === "invite_already_pending") return "pending";
  if (status === 422 && detail === "invalid_group") return "badGroup";
  if (status === 422) return "badEmail"; // the framework's own check of the address
  if (status === 502) return "emailFailed";
  if (status === 403) return "notOwner";
  return "error";
}

/** The message under the button after a try; null when it worked. */
export function inviteMessage(t: Translator, outcome: InviteOutcome): string | null {
  switch (outcome) {
    case "ok":
      return null;
    case "alreadyMember":
      return t("invite.alreadyMember");
    case "pending":
      return t("invite.pending");
    case "badEmail":
      return t("invite.badEmail");
    case "badGroup":
      return t("invite.badGroup");
    case "emailFailed":
      return t("invite.emailFailed");
    case "notOwner":
      return t("invite.notOwner");
    case "unreachable":
      return t("common.cantReach");
    case "error":
      return t("common.wentWrong");
  }
}
