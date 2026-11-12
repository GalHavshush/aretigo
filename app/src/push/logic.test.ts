import { nextPushAction } from "./logic";

test.each([
  ["granted", false, "register"],
  ["granted", true, "register"],
  ["denied", false, "none"],
  ["denied", true, "none"],
  ["undetermined", false, "explain"],
  ["undetermined", true, "none"],
] as const)("permission %s, explainer answered %s: %s", (permission, explainerAnswered, expected) => {
  expect(nextPushAction({ permission, explainerAnswered, enabled: true })).toBe(expected);
});

test.each((["granted", "denied", "undetermined"] as const))("switched off in Settings, permission %s: nothing", (permission) => {
  expect(nextPushAction({ permission, explainerAnswered: false, enabled: false })).toBe("none");
});
