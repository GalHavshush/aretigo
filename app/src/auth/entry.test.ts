import { needsChooser } from "./entry";

test("someone with a studio, or not signed in, is left alone", () => {
  expect(needsChooser(true, true, "/", false)).toBe(false);
  expect(needsChooser(false, false, "/login", false)).toBe(false);
});

test("signed in with no studio, the screens left over go to the chooser", () => {
  expect(needsChooser(true, false, "/", false)).toBe(true);
  expect(needsChooser(true, false, "/invite", false)).toBe(true);
  expect(needsChooser(true, false, "/reset-password", false)).toBe(true);
  expect(needsChooser(true, false, "/confirm-email", false)).toBe(true);
  expect(needsChooser(true, false, "/settings", false)).toBe(true);
});

test("the chooser stays, and so does a link with a token", () => {
  expect(needsChooser(true, false, "/select-studio", false)).toBe(false);
  expect(needsChooser(true, false, "/invite", true)).toBe(false);
  expect(needsChooser(true, false, "/reset-password", true)).toBe(false);
  expect(needsChooser(true, false, "/confirm-email", true)).toBe(false);
});

test("a token on any other page is not a link", () => {
  expect(needsChooser(true, false, "/settings", true)).toBe(true);
});
