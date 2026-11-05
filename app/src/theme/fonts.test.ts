import { familyFor, fontLanguage, letterSpacingFor, lineHeightFor } from "./fonts";

test("English keeps its fonts", () => {
  expect(familyFor("Figtree_700Bold", "en")).toBe("Figtree_700Bold");
  expect(familyFor("BarlowCondensed_700Bold", "en")).toBe("BarlowCondensed_700Bold");
});

test("Hebrew text uses Heebo, in the matching weight", () => {
  expect(familyFor("Figtree_400Regular", "he")).toBe("Heebo_400Regular");
  expect(familyFor("Figtree_700Bold", "he")).toBe("Heebo_700Bold");
  expect(familyFor("BarlowCondensed_700Bold", "he")).toBe("Heebo_800ExtraBold");
});

test("numbers keep the condensed font in Hebrew too", () => {
  expect(familyFor("BarlowCondensed_700Bold", "he", true)).toBe("BarlowCondensed_700Bold");
});

test("a family it does not know is left alone", () => {
  expect(familyFor("System", "he")).toBe("System");
});

test("Hebrew lines are at least 1.25 times the size; English lines are untouched", () => {
  expect(lineHeightFor(56, 54, "he")).toBe(70);
  expect(lineHeightFor(16, 22, "he")).toBe(22);
  expect(lineHeightFor(56, 54, "en")).toBe(54);
});

test("in the Hebrew app only text with Hebrew letters is set in the Hebrew font", () => {
  expect(fontLanguage("he", "שיעור יוגה")).toBe("he");
  expect(fontLanguage("he", "Morning Yoga")).toBe("en");
  expect(fontLanguage("he", "07:00")).toBe("en");
  expect(fontLanguage("he", "היי Maya")).toBe("he");
  expect(fontLanguage("he", null)).toBe("he"); // unknown content follows the app
  expect(fontLanguage("en", "שיעור")).toBe("en");
});

test("Hebrew is never letter-spaced, English keeps its spacing", () => {
  expect(letterSpacingFor(1, "he")).toBe(0);
  expect(letterSpacingFor(1, "en")).toBe(1);
  expect(letterSpacingFor(undefined, "en")).toBeUndefined();
});
