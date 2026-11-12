// What the app does about push after sign-in, decided from three facts. Kept free of native modules
// so it can be tested without a phone.

// The OS's answer: never asked, allowed, or refused. (iOS asks only once; after a refusal only the
// phone's Settings can change it.)
export type Permission = "undetermined" | "granted" | "denied";

export type PushAction =
  | "register" // allowed already: get the token and tell the server
  | "explain" // never asked and not yet explained: show our own sheet first
  | "none";

export function nextPushAction(input: { permission: Permission; explainerAnswered: boolean; enabled: boolean }): PushAction {
  if (!input.enabled) return "none"; // the person turned notifications off in Settings
  if (input.permission === "granted") return "register";
  if (input.permission === "denied") return "none";
  return input.explainerAnswered ? "none" : "explain";
}
