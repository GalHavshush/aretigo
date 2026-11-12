import { stepForToggle, switchIsOn } from "./switch";

test.each([
  [true, "granted", true],
  [true, "denied", false],
  [true, "undetermined", false],
  [false, "granted", false],
  [false, "denied", false],
] as const)("chosen %s, permission %s: switch on is %s", (enabled, permission, expected) => {
  expect(switchIsOn({ enabled, permission })).toBe(expected);
});

test.each([
  [false, "granted", "unregister"],
  [false, "denied", "unregister"],
  [true, "granted", "register"],
  [true, "undetermined", "ask"],
  [true, "denied", "settings"],
] as const)("turning on %s, permission %s: %s", (turningOn, permission, expected) => {
  expect(stepForToggle({ turningOn, permission })).toBe(expected);
});
