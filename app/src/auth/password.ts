// The rules of the "Forgot password" and "Reset password" screens, kept apart from the screens so they can
// be tested. Every function that words something takes the translator `t` first.
import type { Translator } from "@/i18n/translate";

/** Something shaped like an address; the server does not say whether an account exists, so this is all we check. */
export const canRequest = (email: string) => /^\S+@\S+$/.test(email.trim());

/** The new password can be sent when it is typed twice the same way; the server judges the rules. */
export const canReset = (password: string, repeat: string) => password !== "" && password === repeat;

export type ResetOutcome =
  | "ok"
  | "tooShort"
  | "tooLong"
  | "needsLowercase"
  | "needsUppercase"
  | "needsDigit"
  | "needsSymbol"
  | "linkDead"
  | "unreachable"
  | "error";

export const PROBLEMS: Record<string, ResetOutcome> = {
  password_too_short: "tooShort",
  password_too_long: "tooLong",
  password_needs_lowercase: "needsLowercase",
  password_needs_uppercase: "needsUppercase",
  password_needs_digit: "needsDigit",
  password_needs_symbol: "needsSymbol",
};

/** What a refused `POST /auth/password-reset/confirm` is called, from the status and the `detail` code. */
export function resetOutcome(status: number, detail: unknown): ResetOutcome {
  if (status === 404 && detail === "reset_not_found") return "linkDead";
  if (status === 422 && typeof detail === "string" && detail in PROBLEMS) return PROBLEMS[detail];
  return "error";
}

/** The message under the fields after a try; null when it worked. */
export function resetMessage(t: Translator, outcome: ResetOutcome): string | null {
  switch (outcome) {
    case "ok":
      return null;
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
    case "linkDead":
      return t("reset.linkDead");
    case "unreachable":
      return t("common.cantReach");
    case "error":
      return t("common.wentWrong");
  }
}
