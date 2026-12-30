import { loadChoice, needsRestart, parseChoice, saveChoice } from "./language";

const mockSaved = new Map<string, string>();
jest.mock("expo-secure-store", () => ({
  getItemAsync: async (key: string) => mockSaved.get(key) ?? null,
  setItemAsync: async (key: string, value: string) => void mockSaved.set(key, value),
}));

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

test("a language asked for by the link wins over the saved one, and is kept", async () => {
  await saveChoice("en");
  expect(await loadChoice(["en"], "he")).toBe("he");
  expect(await loadChoice(["en"])).toBe("he"); // the next start, without the link
});

test("a link asking for a language we do not have changes nothing", async () => {
  await saveChoice("he");
  expect(await loadChoice(["en"], "fr")).toBe("he");
});

test("only a change of direction needs a restart", () => {
  expect(needsRestart("he", false)).toBe(true); // English layout, switching to Hebrew
  expect(needsRestart("en", true)).toBe(true); // and back
  expect(needsRestart("en", false)).toBe(false);
  expect(needsRestart("he", true)).toBe(false);
});
