// What leaving the current studio can end in, kept apart from the screen so it can be tested.
import type { Translator } from "@/i18n/translate";

export type LeaveOutcome = "ok" | "lastOwner" | "coachBusy" | "demo" | "unreachable" | "error";

/** What a refused `DELETE /members/me` is called, from the status and the `detail` code of the error body. */
export function leaveOutcome(status: number, detail: unknown): LeaveOutcome {
  if (status === 409 && detail === "last_owner") return "lastOwner";
  if (status === 409 && detail === "coach_has_upcoming_classes") return "coachBusy";
  if (status === 403 && detail === "demo_account") return "demo";
  return "error";
}

/** The message after a try; null when it worked. */
export function leaveMessage(t: Translator, outcome: LeaveOutcome): string | null {
  switch (outcome) {
    case "ok":
      return null;
    case "lastOwner":
      return t("leave.lastOwner");
    case "coachBusy":
      return t("leave.coachBusy");
    case "demo":
      return t("common.demoAccount");
    case "unreachable":
      return t("common.cantReach");
    case "error":
      return t("common.wentWrong");
  }
}
