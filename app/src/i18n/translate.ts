import { en, type Key } from "./en";
import { he } from "./he";

// One dictionary per language. A language may leave keys out; English fills the gaps.
export type Dictionary = Partial<Record<Key, string>>;

export const DICTIONARIES = { en, he } satisfies Record<string, Dictionary>;
export type Language = keyof typeof DICTIONARIES;

// What `Intl` is told for dates and plural rules ("en-GB" keeps the 24-hour clock and "Thu 30 Oct").
const LOCALES: Record<Language, string> = { en: "en-GB", he: "he-IL" };

// Written right to left. The layout direction follows the language (`direction.ts`).
const RTL_LANGUAGES: Language[] = ["he"];
export const isRtl = (language: Language) => RTL_LANGUAGES.includes(language);

// A language is always named in itself, so it stays readable to someone who picked the wrong one.
export const LANGUAGES: { value: Language; name: string }[] = [
  { value: "en", name: "English" },
  { value: "he", name: "עברית" },
];

type Params = Record<string, string | number>;
type PluralBase<K> = K extends `${infer B}.other` ? B : never;

export type Translator = {
  (key: Key, params?: Params): string;
  /** The wording for a number: `count("plan.seatsLeft", 3)` reads "plan.seatsLeft.other" in English. */
  count: (base: PluralBase<Key>, n: number, params?: Params) => string;
  /** Lines like "Morning Yoga · Tue 3 Nov": the parts joined by a dot, each one isolated where needed. */
  join: (parts: (string | undefined | false)[]) => string;
  language: Language;
  locale: string;
};

// A name typed in one script can sit inside a sentence of the other ("היי Olivia", "Class: יוגה"), and the text
// engine then reorders the words and punctuation around it. Unicode "isolates" (FSI ... PDI) tell it that what is
// between them is its own run and must not mix with the rest. They are added only when the sentence is right to
// left or the value itself has Hebrew/Arabic letters; plain Latin text in an English sentence stays untouched.
const FSI = "\u2068";
const PDI = "\u2069";
export const HAS_RTL_LETTERS = /[\u0590-\u08FF\uFB1D-\uFDFF\uFE70-\uFEFF]/;
/** Which way free text reads, by its first letter that has a direction; null when it has none (digits, signs). */
export function textDirection(value: string): "ltr" | "rtl" | null {
  const first = value.match(/[A-Za-z\u00C0-\u02AF\u0590-\u08FF\uFB1D-\uFDFF\uFE70-\uFEFF]/)?.[0];
  return first === undefined ? null : HAS_RTL_LETTERS.test(first) ? "rtl" : "ltr";
}

export const isolate = (value: string, language: Language): string =>
  isRtl(language) || HAS_RTL_LETTERS.test(value) ? `${FSI}${value}${PDI}` : value;

const fill = (text: string, language: Language, params: Params = {}) =>
  text.replace(/\{(\w+)\}/g, (hole, name: string) => {
    if (!(name in params)) return hole;
    const value = params[name];
    return typeof value === "string" ? isolate(value, language) : String(value); // numbers never mix
  });

export function makeTranslator(language: Language, dictionary: Dictionary = DICTIONARIES[language]): Translator {
  const locale = LOCALES[language];
  const lookup = (key: Key) => dictionary[key] ?? en[key];
  const t = (key: Key, params?: Params) => fill(lookup(key), language, params);
  t.count = (base: PluralBase<Key>, n: number, params?: Params) => {
    // ponytail: older engines may lack Intl.PluralRules; then only 1 is singular (right for English)
    const form = typeof Intl.PluralRules === "function" ? new Intl.PluralRules(locale).select(n) : n === 1 ? "one" : "other";
    const key = `${base}.${form}` as Key;
    return fill(lookup(key in en ? key : (`${base}.other` as Key)), language, { count: n, ...params });
  };
  // A line made only of isolated parts has no letter of its own to decide its direction, so iOS lays it out
  // left to right and the parts come out in reverse order. An RLM (a right-to-left mark) up front fixes that.
  const RLM = "\u200f";
  t.join = (parts: (string | undefined | false)[]) => {
    const line = parts
      .filter((part): part is string => !!part)
      .map((part) => isolate(part, language))
      .join(" \u00b7 ");
    return isRtl(language) && line ? RLM + line : line;
  };
  t.language = language;
  t.locale = locale;
  return t;
}
