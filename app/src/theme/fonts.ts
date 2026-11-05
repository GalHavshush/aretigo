import { HAS_RTL_LETTERS, type Language } from "@/i18n/translate";

// Figtree and Barlow Condensed have no Hebrew letters, so Hebrew text is set in Heebo. Times and big numbers
// ("18:00", counts) are digits only: they keep the condensed face in every language.
const HEBREW: Record<string, string> = {
  BarlowCondensed_700Bold: "Heebo_800ExtraBold", // the big titles: Hebrew has no capitals, so just heavy
  BarlowCondensed_600SemiBold: "Heebo_700Bold",
  Figtree_400Regular: "Heebo_400Regular",
  Figtree_600SemiBold: "Heebo_600SemiBold",
  Figtree_700Bold: "Heebo_700Bold",
  Figtree_800ExtraBold: "Heebo_800ExtraBold",
};

/** The font family to use for `family` (one of tokens' `fontFamily`) in this language. */
export const familyFor = (family: string, language: Language, digitsOnly = false): string =>
  language === "he" && !digitsOnly ? (HEBREW[family] ?? family) : family;

/**
 * The big titles have lines as tight as their size (Barlow Condensed is short); Heebo is taller and would be
 * clipped, so in Hebrew a line is never less than 1.25 times the size.
 */
export const lineHeightFor = (fontSize: number, lineHeight: number, language: Language): number =>
  language === "he" ? Math.max(lineHeight, Math.round(fontSize * 1.25)) : lineHeight;

/**
 * The language whose font a piece of text is set in. In the Hebrew app only text with Hebrew letters needs Heebo;
 * English text (a class name, a note) keeps the English faces, as in the English app. Text we cannot read
 * (several children, not a plain string) follows the app language.
 */
/** Letter spacing for the small capitals: Hebrew is never spaced out, it only breaks up the words. */
export const letterSpacingFor = (spacing: number | undefined, face: Language): number | undefined => (face === "he" ? 0 : spacing);

export const fontLanguage = (language: Language, text: string | null): Language =>
  language === "he" && text !== null && !HAS_RTL_LETTERS.test(text) ? "en" : language;
