// The rules of the Profile screen (step 58c), kept apart from the screens so they can be tested.
// Every function that words something takes the translator `t` first.
import type { Translator } from "@/i18n/translate";

import { canReset, PROBLEMS, resetMessage, type ResetOutcome } from "./password";

export type ProfileOutcome =
  | ResetOutcome
  | "wrongPassword"
  | "unchanged"
  | "emailTaken"
  | "emailUnchanged"
  | "emailFailed"
  | "noPassword"
  | "demo";

/** A name can be saved when it is not blank and is not the one already saved. */
export const canSaveName = (name: string, saved: string) => name.trim() !== "" && name.trim() !== saved;

/** The password can be changed when the current one is typed and the new one is typed twice the same way. */
export const canChangePassword = (current: string, next: string, repeat: string) =>
  current !== "" && canReset(next, repeat);

/** An address can be sent when something is shaped like one and the current password is typed. */
export const canChangeEmail = (email: string, password: string) =>
  /^\S+@\S+$/.test(email.trim()) && password !== "";

/** What a refused `PUT /me/password` or `POST /me/email` is called, from the status and the `detail` code. */
export function profileOutcome(status: number, detail: unknown): ProfileOutcome {
  if (status === 403 && detail === "invalid_password") return "wrongPassword";
  if (status === 403 && detail === "demo_account") return "demo";
  if (status === 409 && detail === "reauthentication_unavailable") return "noPassword";
  if (status === 409 && detail === "email_taken") return "emailTaken";
  if (status === 404 && detail === "email_change_not_found") return "linkDead";
  if (status === 422 && detail === "password_unchanged") return "unchanged";
  if (status === 422 && detail === "email_unchanged") return "emailUnchanged";
  if (status === 502 && detail === "email_failed") return "emailFailed";
  if (status === 422 && typeof detail === "string" && detail in PROBLEMS) return PROBLEMS[detail];
  return "error";
}

/** The message under the fields after a try; null when it worked. */
export function profileMessage(t: Translator, outcome: ProfileOutcome): string | null {
  switch (outcome) {
    case "wrongPassword":
      return t("profile.wrongPassword");
    case "unchanged":
      return t("profile.unchanged");
    case "emailTaken":
      return t("profile.emailTaken");
    case "emailUnchanged":
      return t("profile.emailUnchanged");
    case "emailFailed":
      return t("profile.emailFailed");
    case "noPassword":
      return t("profile.noPassword");
    case "demo":
      return t("common.demoAccount");
    default:
      return resetMessage(t, outcome);
  }
}
