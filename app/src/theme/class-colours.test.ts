import { classColour, classColours } from "./tokens";

test("a known colour name gives its shade in the scheme", () => {
  expect(classColour("light", "blue")).toBe(classColours.light.blue);
  expect(classColour("dark", "blue")).toBe(classColours.dark.blue);
});

test("an unknown or missing name falls back to orange", () => {
  expect(classColour("light", "hotpink")).toBe(classColours.light.orange);
  expect(classColour("dark", undefined)).toBe(classColours.dark.orange);
});
