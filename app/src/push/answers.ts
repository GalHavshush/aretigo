// The three buttons on the "Are you coming?" notification. Free of native modules so it can be tested
// without a phone. The button ids are also what the phone hands back when one is pressed.
import type { Choice } from "@/schedule/plan";

// Must match `CATEGORIES` in api/app/push.py: the server names the category, the app defines its buttons.
export const RSVP_CATEGORY = "rsvp";

export const RSVP_BUTTONS: { id: string; choice: Choice; labelKey: "push.going" | "push.maybe" | "push.notGoing" }[] = [
  { id: "going", choice: "going", labelKey: "push.going" },
  { id: "maybe", choice: "maybe", labelKey: "push.maybe" },
  { id: "not_going", choice: "not_going", labelKey: "push.notGoing" },
];

// The answer a pressed button stands for; null for a plain tap on the notification or an unknown id.
export const answerForButton = (actionIdentifier: string): Choice | null =>
  RSVP_BUTTONS.find((b) => b.id === actionIdentifier)?.choice ?? null;
