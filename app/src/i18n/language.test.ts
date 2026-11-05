import { needsRestart, parseChoice } from "./language";

jest.mock("expo-secure-store", () => ({}));

test("a saved language is kept, whatever the phone says", () => {
  expect(parseChoice("en", ["he"])).toBe("en");
  expect(parseChoice("he", ["en"])).toBe("he");
});

test("nothing saved starts from the first phone language the app has, else English", () => {
  expect(parseChoice(null, ["fr", "he"])).toBe("he");
  expect(parseChoice(null, ["en"])).toBe("en");
  expect(parseChoice(null, ["fr", null])).toBe("en");
});

test("a saved value that is not a language we have is treated as nothing saved", () => {
  expect(parseChoice("system", ["he"])).toBe("he");
  expect(parseChoice("klingon", ["fr"])).toBe("en");
});

test("only a change of direction needs a restart", () => {
  expect(needsRestart("he", false)).toBe(true); // English layout, switching to Hebrew
  expect(needsRestart("en", true)).toBe(true); // and back
  expect(needsRestart("en", false)).toBe(false);
  expect(needsRestart("he", true)).toBe(false);
});
