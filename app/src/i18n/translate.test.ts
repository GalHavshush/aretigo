import { en } from "./en";
import { DICTIONARIES, isRtl, makeTranslator, textDirection } from "./translate";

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

// A language listed here must have every key. (A language being translated can be left out of the list and
// English fills the gaps; Hebrew was until step 78b.)
const COMPLETE = ["en", "he"];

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
  const he = makeTranslator("he", { "tabs.home": "בית" });

  expect(he("tabs.home")).toBe("בית");
  expect(he("login.email")).toBe("Email");
  expect(he.locale).toBe("he-IL");
});

test("Hebrew numbers pick their plural form (one, two and other), falling back to .other", () => {
  const he = makeTranslator("he", { "plan.seatsLeft.other": "{count} מקומות" });

  expect(he.count("plan.seatsLeft", 5)).toBe("5 מקומות");
  expect(he.count("plan.seatsLeft", 2)).toBe("2 מקומות"); // Hebrew's "two" form has no wording yet: .other
});

test("Hebrew counted texts use the .one form for 1 and .other otherwise", () => {
  const he = makeTranslator("he");

  expect(he.count("plan.seatsLeft", 1)).toBe("נשאר מקום אחד");
  expect(he.count("plan.seatsLeft", 5)).toBe("נשארו 5 מקומות");
});

test("every Hebrew text fills in the same values as the English one (a .one form may drop the number)", () => {
  const holes = (text: string, key: string) =>
    [...text.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).filter((name) => !(key.endsWith(".one") && name === "count")).sort();
  for (const [key, text] of Object.entries(DICTIONARIES.he)) {
    expect({ key, holes: holes(text, key) }).toEqual({ key, holes: holes(en[key as keyof typeof en], key) });
  }
});

test("a Hebrew sentence isolates the name inside it, numbers stay plain", () => {
  const he = makeTranslator("he");

  expect(he("home.hi", { name: "Olivia" })).toBe("היי ⁨Olivia⁩");
  expect(he("roll.marked", { n: 2, total: 9 })).toBe("2 מתוך 9 סומנו");
});

test("an English sentence isolates a Hebrew name but leaves a Latin one alone", () => {
  const en = makeTranslator("en");

  expect(en("home.hi", { name: "Olivia" })).toBe("Hi Olivia");
  expect(en("home.hi", { name: "מאיה" })).toBe("Hi ⁨מאיה⁩");
});

test("join puts a dot between the parts, skips empty ones and isolates where needed", () => {
  expect(makeTranslator("en").join(["Morning Yoga", "Tue 3 Nov", undefined, false])).toBe("Morning Yoga · Tue 3 Nov");
  expect(makeTranslator("en").join(["יוגה", "Tue 3 Nov"])).toBe("⁨יוגה⁩ · Tue 3 Nov");
  expect(makeTranslator("he").join(["Pilot Studio", "בעלים"])).toBe("\u200f⁨Pilot Studio⁩ · ⁨בעלים⁩"); // starts with a right-to-left mark
});

test("free text reads by its first letter that has a direction", () => {
  expect(textDirection("A slow, gentle start")).toBe("ltr");
  expect(textDirection("שיעור איטי ורגוע")).toBe("rtl");
  expect(textDirection("12:30 שיעור")).toBe("rtl"); // digits have no direction of their own
  expect(textDirection("12:30")).toBeNull();
});
