import { en } from "./en";
import { DICTIONARIES, isRtl, makeTranslator } from "./translate";

const t = makeTranslator("en");

test("a key gives its English text", () => {
  expect(t("login.signIn")).toBe("Sign in");
});

test("{holes} are filled from the values given, and an unfilled one is left visible", () => {
  expect(t("studios.cardLabel", { name: "Dojo", role: "Coach" })).toBe("Dojo, Coach");
  expect(t("studios.cardLabel", { name: "Dojo" })).toBe("Dojo, {role}");
});

test("a count picks the singular or plural wording and fills in the number", () => {
  expect(t.count("plan.seatsLeft", 1)).toBe("1 seat left");
  expect(t.count("plan.seatsLeft", 5)).toBe("5 seats left");
  expect(t.count("plan.seatsLeft", 0)).toBe("0 seats left");
});

test("a key a language leaves out falls back to English", () => {
  const partial = makeTranslator("en", { "login.signIn": "Enter" });

  expect(partial("login.signIn")).toBe("Enter");
  expect(partial("login.email")).toBe("Email");
});

test("a plural form a language leaves out falls back to its .other form", () => {
  const partial = makeTranslator("en", { "plan.seatsLeft.other": "{count} places" });

  expect(partial.count("plan.seatsLeft", 5)).toBe("5 places");
});

// Hebrew is translated screen by screen (steps 78a to 78b): until it is complete it may leave keys out and
// English fills them in. Move "he" in here when 78b is done.
const COMPLETE = ["en"];

test("every complete language has every key, and no language has a key English does not have", () => {
  for (const [language, dictionary] of Object.entries(DICTIONARIES)) {
    if (COMPLETE.includes(language))
      expect({ language, missing: Object.keys(en).filter((k) => !(k in dictionary)) }).toEqual({
        language,
        missing: [],
      });
    expect({ language, extra: Object.keys(dictionary).filter((k) => !(k in en)) }).toEqual({
      language,
      extra: [],
    });
  }
});

test("Hebrew is written right to left and English is not", () => {
  expect(isRtl("he")).toBe(true);
  expect(isRtl("en")).toBe(false);
});

test("Hebrew falls back to English for a key it has not translated yet", () => {
  const he = makeTranslator("he");

  expect(he("tabs.home")).toBe("בית");
  expect(he("login.email")).toBe("Email");
  expect(he.locale).toBe("he-IL");
});

test("Hebrew numbers pick their plural form (one, two and other), falling back to .other", () => {
  const he = makeTranslator("he", { "plan.seatsLeft.other": "{count} מקומות" });

  expect(he.count("plan.seatsLeft", 5)).toBe("5 מקומות");
  expect(he.count("plan.seatsLeft", 2)).toBe("2 מקומות"); // Hebrew's "two" form has no wording yet: .other
});
