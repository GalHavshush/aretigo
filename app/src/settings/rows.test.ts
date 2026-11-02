import { makeTranslator } from "@/i18n/translate";

import { languageValue, studioCounts } from "./rows";

const t = makeTranslator("en");

test("the phone's language is named next to System; a pick is just its name", () => {
  expect(languageValue(t, "system", ["en"])).toBe("System (English)");
  expect(languageValue(t, "en", ["fr"])).toBe("English");
});

test("a phone in a language we do not have shows what the app falls back to", () => {
  expect(languageValue(t, "system", ["fr", null])).toBe("System (English)");
});

test("archived class types are not counted, weekly classes all are", () => {
  const types = [{ archived_at: null }, { archived_at: "2026-10-01T00:00:00Z" }, { archived_at: null }];
  expect(studioCounts(types, [1, 2, 3])).toEqual({ types: 2, weekly: 3 });
  expect(studioCounts([], [])).toEqual({ types: 0, weekly: 0 });
});
