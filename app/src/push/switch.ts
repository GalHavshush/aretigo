// The Settings switch for notifications, decided from two facts: what the person chose (on this phone)
// and what the OS allows. Free of native modules so it can be tested without a phone.
import type { Permission } from "./logic";

// The switch reads "on" only when pushes can really arrive: chosen and allowed.
export const switchIsOn = (input: { enabled: boolean; permission: Permission }): boolean =>
  input.enabled && input.permission === "granted";

export type SwitchStep =
  | "unregister" // turned off: forget this phone's token
  | "register" // turned on and already allowed: send the token again
  | "ask" // turned on, never asked: the OS prompt (our own explainer would repeat the tap)
  | "settings"; // turned on but refused: iOS asks only once, only the phone's Settings can undo it

export function stepForToggle(input: { turningOn: boolean; permission: Permission }): SwitchStep {
  if (!input.turningOn) return "unregister";
  if (input.permission === "granted") return "register";
  return input.permission === "denied" ? "settings" : "ask";
}
