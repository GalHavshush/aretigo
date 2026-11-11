import { nextPushAction } from "./logic";

test.each([
  ["granted", false, "register"],
  ["granted", true, "register"],
  ["denied", false, "none"],
  ["denied", true, "none"],
  ["undetermined", false, "explain"],
  ["undetermined", true, "none"],
] as const)("permission %s, explainer answered %s: %s", (permission, explainerAnswered, expected) => {
  expect(nextPushAction({ permission, explainerAnswered })).toBe(expected);
});
