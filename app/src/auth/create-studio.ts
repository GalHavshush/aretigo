// Opening a studio (step 84b): the call, and the rules of its form, kept apart from the screen so they can be tested.
import { api } from "@/api/client";
import type { components } from "@/api/schema";
import type { Translator } from "@/i18n/translate";

import { canRequest, canReset, PROBLEMS, resetMessage, type ResetOutcome } from "./password";

export type NewStudio = components["schemas"]["StudioIn"];
export type CreateFailure =
  | Exclude<ResetOutcome, "ok" | "linkDead">
  | "emailTaken"
  | "emailInvalid"
  | "timezoneInvalid"
  | "legalChanged"
  | "notSignedIn"; // the studio was created, only the login did not follow
export type CreateResult = { ok: true; access: string; refresh: string } | { ok: false; outcome: CreateFailure };

type Form = { studioName: string; name: string; email: string; password: string; repeat: string; agreed: boolean };

/** Everything is filled in, the password twice the same way, and the documents agreed to; the server judges the rest. */
export const canCreateStudio = (f: Form) =>
  f.agreed && f.studioName.trim() !== "" && f.name.trim() !== "" && canRequest(f.email) && canReset(f.password, f.repeat);

/** What a refused `POST /studios` is called, from the status and the `detail` of the error body. */
export function createOutcome(status: number, detail: unknown): CreateFailure {
  if (status === 409 && detail === "email_taken") return "emailTaken";
  if (status !== 422) return "error";
  if (detail === "invalid_timezone") return "timezoneInvalid";
  if (detail === "legal_version_mismatch") return "legalChanged";
  if (typeof detail === "string" && detail in PROBLEMS) return PROBLEMS[detail] as CreateFailure;
  // A list names the fields that are not valid: the email is the one the form only checks loosely.
  if (Array.isArray(detail) && detail.some((d: { loc?: unknown[] }) => d.loc?.includes("email"))) return "emailInvalid";
  return "error";
}

/** The message under the fields after a refused try. */
export function createMessage(t: Translator, outcome: CreateFailure): string | null {
  switch (outcome) {
    case "emailTaken":
      return t("createStudio.emailTaken");
    case "emailInvalid":
      return t("createStudio.emailInvalid");
    case "timezoneInvalid":
      return t("createStudio.timezoneInvalid");
    case "legalChanged":
      return t("invitePage.legalChanged");
    case "notSignedIn":
      return t("createStudio.notSignedIn");
    default:
      return resetMessage(t, outcome);
  }
}

/** Opens the studio with its owner, and returns login tokens for them. */
export async function createStudio(body: NewStudio): Promise<CreateResult> {
  try {
    const { data, error, response } = await api.POST("/studios", { body });
    if (data) return { ok: true, access: data.access_token, refresh: data.refresh_token };
    return { ok: false, outcome: createOutcome(response.status, (error as { detail?: unknown } | undefined)?.detail) };
  } catch {
    return { ok: false, outcome: "unreachable" }; // fetch throws when there is no answer at all
  }
}
