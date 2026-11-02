// What the Settings rows say, kept apart from the screen so it can be tested.
import type { Translator } from "@/i18n/translate";
import { LANGUAGES } from "@/i18n/translate";
import { resolveLanguage, type LanguageChoice } from "@/i18n/language";

/** "English", or "System (English)" when the phone decides: the language the app is showing now. */
export function languageValue(t: Translator, choice: LanguageChoice, phoneLanguages: (string | null)[]): string {
  const language = resolveLanguage(choice, phoneLanguages);
  const name = LANGUAGES.find((l) => l.value === language)?.name ?? language;
  return choice === "system" ? t("settings.languageSystem", { name }) : name;
}

/** The two counts of the Studio group: class types on offer (archived ones are not) and weekly classes. */
export const studioCounts = (types: { archived_at: string | null }[], series: unknown[]) => ({
  types: types.filter((c) => c.archived_at === null).length,
  weekly: series.length,
});
