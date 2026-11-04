import { chevronAngle } from "./chevron";

test("forward points right in left-to-right and left in right-to-left", () => {
  expect(chevronAngle("forward", false)).toBe(45);
  expect(chevronAngle("forward", true)).toBe(225);
});

test("back is the opposite of forward", () => {
  expect(chevronAngle("back", false)).toBe(225);
  expect(chevronAngle("back", true)).toBe(45);
});

test("down does not depend on the direction", () => {
  expect(chevronAngle("down", false)).toBe(135);
  expect(chevronAngle("down", true)).toBe(135);
});
