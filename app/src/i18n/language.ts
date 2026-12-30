import { preferences } from "@/storage";

import { LANGUAGES, isRtl, type Language } from "./translate";

const pick = (code: string | null) => LANGUAGES.find((l) => l.value === code)?.value;

/** A saved language, else the first of the phone's languages we have, else English. */
export function parseChoice(raw: string | null, phoneLanguages: (string | null)[]): Language {
  return pick(raw) ?? phoneLanguages.map(pick).find((l) => l !== undefined) ?? "en";
}

/** Whether showing `language` changes the layout direction, so the app has to restart to show it. */
export const needsRestart = (language: Language, currentlyRtl: boolean): boolean => isRtl(language) !== currentlyRtl;

// A choice about this phone, not about the account, so sign-out leaves it alone.
const KEY = "app.language";

export const saveChoice = (c: Language): Promise<void> => preferences.set(KEY, c);

/** The saved language. The first time (nothing saved) it starts from the phone's language and saves that,
 *  so from then on only the choice made in Settings decides, whatever the phone is set to.
 *  `asked` is the language a link asks for (`?lang=he`, from the website): it wins, and is saved like a choice. */
export async function loadChoice(phoneLanguages: (string | null)[], asked: string | null = null): Promise<Language> {
  const raw = await preferences.get(KEY);
  const choice = pick(asked) ?? parseChoice(raw, phoneLanguages);
  if (raw !== choice) await saveChoice(choice);
  return choice;
}
