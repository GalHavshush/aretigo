// The rules of the Studio details screen (step 61b), kept apart from the screen so they can be tested.
import type { Translator } from "@/i18n/translate";

/** What `PATCH /tenant` takes: only what changed. */
export type StudioChange = {
  name?: string;
  timezone?: string;
  modules?: string[];
  report_summary_visibility?: "attendees" | "everyone";
};

export type StudioOutcome = "ok" | "bookingInUse" | "forbidden" | "unreachable" | "error";

/** A name can be saved when it is not blank and is not the one already saved. */
export const canSaveStudioName = (name: string, saved: string) => name.trim() !== "" && name.trim() !== saved;

/** What a refused `PATCH /tenant` is called, from the status and the `detail` code of the error body. */
export function studioOutcome(status: number, detail: unknown): StudioOutcome {
  if (status === 409 && detail === "booking_in_use") return "bookingInUse";
  if (status === 403) return "forbidden";
  return "error";
}

/** The message after a try; null when it worked. */
export function studioMessage(t: Translator, outcome: StudioOutcome): string | null {
  switch (outcome) {
    case "ok":
      return null;
    case "bookingInUse":
      return t("studio.bookingInUse");
    case "forbidden":
      return t("studio.forbidden");
    case "unreachable":
      return t("common.cantReach");
    case "error":
      return t("common.wentWrong");
  }
}

/** The modules after turning booking on or off; other modules are kept as they are. */
export const withBooking = (modules: string[], on: boolean) =>
  on ? (modules.includes("booking") ? modules : [...modules, "booking"]) : modules.filter((m) => m !== "booking");

// The zones offered in the picker: the common ones, not all 400. The studio's current zone is always
// offered too, so a studio set up with another one (by the seed script) still shows it.
const COMMON_ZONES = [
  "UTC",
  "Europe/London",
  "Europe/Paris",
  "Europe/Berlin",
  "Europe/Athens",
  "Europe/Moscow",
  "Asia/Jerusalem",
  "Asia/Dubai",
  "Asia/Kolkata",
  "Asia/Bangkok",
  "Asia/Tokyo",
  "Australia/Sydney",
  "Pacific/Auckland",
  "America/Sao_Paulo",
  "America/New_York",
  "America/Chicago",
  "America/Denver",
  "America/Los_Angeles",
];

export const timezoneOptions = (current: string) =>
  (COMMON_ZONES.includes(current) ? COMMON_ZONES : [current, ...COMMON_ZONES]).map((zone) => ({
    value: zone,
    label: zone.replace(/_/g, " "),
  }));
