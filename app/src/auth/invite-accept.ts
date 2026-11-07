// The rules of the invite screen (opened from the emailed link), kept apart from the screen so they can be
// tested. Every function that words something takes the translator `t` first.
import type { Translator } from "@/i18n/translate";

import { canReset, PROBLEMS, type ResetOutcome } from "./password";

/** Joining needs the legal documents agreed to; a new account also needs a name and the new password twice,
 * an existing one only its current password. */
export const canAccept = (hasAccount: boolean, name: string, password: string, repeat: string, agreed: boolean) =>
  agreed && (hasAccount ? password !== "" : name.trim() !== "" && canReset(password, repeat));

/** Emails are compared the way the API compares them: trimmed and lowercased. */
export const sameEmail = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase();

export type AcceptFailure =
  | Exclude<ResetOutcome, "ok" | "linkDead">
  | "linkDead"
  | "nameRequired"
  | "wrongPassword"
  | "alreadyMember"
  | "accountConflict"
  | "legalChanged";

/** What a refused `POST /invites/accept` is called, from the status and the `detail` code. */
export function acceptOutcome(status: number, detail: unknown): AcceptFailure {
  if (status === 404 && detail === "invite_not_found") return "linkDead";
  if (status === 401 && detail === "invalid_credentials") return "wrongPassword";
  if (status === 409 && detail === "already_member") return "alreadyMember";
  if (status === 409 && detail === "account_conflict") return "accountConflict";
  if (status === 422 && detail === "name_required") return "nameRequired";
  if (status === 422 && detail === "legal_version_mismatch") return "legalChanged";
  if (status === 422 && typeof detail === "string" && detail in PROBLEMS) return PROBLEMS[detail] as AcceptFailure;
  return "error";
}

/** The message under the fields after a refused try (the two states that replace the form have their own text). */
export function acceptMessage(t: Translator, outcome: AcceptFailure): string {
  switch (outcome) {
    case "tooShort":
      return t("reset.tooShort");
    case "tooLong":
      return t("reset.tooLong");
    case "needsLowercase":
      return t("reset.needsLowercase");
    case "needsUppercase":
      return t("reset.needsUppercase");
    case "needsDigit":
      return t("reset.needsDigit");
    case "needsSymbol":
      return t("reset.needsSymbol");
    case "nameRequired":
      return t("invitePage.nameRequired");
    case "wrongPassword":
      return t("invitePage.wrongPassword");
    case "alreadyMember":
      return t("invitePage.alreadyMember");
    case "accountConflict":
      return t("invitePage.accountConflict");
    case "legalChanged":
      return t("invitePage.legalChanged");
    case "linkDead":
      return t("invitePage.linkDead");
    case "unreachable":
      return t("common.cantReach");
    case "error":
      return t("common.wentWrong");
  }
}
