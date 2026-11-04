import type { Language } from "@/i18n/translate";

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
