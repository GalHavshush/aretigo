import { getLocales } from "expo-localization";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { Platform } from "react-native";

import { Directed } from "@/components/directed";

import { matchDirection, startPage } from "./direction";
import { loadChoice, saveChoice } from "./language";
import { isRtl, makeTranslator, type Language, type Translator } from "./translate";

type Value = {
  language: Language;
  t: Translator;
  // false until the saved choice has been read, so the first frame is not in the wrong language
  loaded: boolean;
  setLanguage: (l: Language) => void;
};

const Context = createContext<Value | null>(null);

export function LanguageProvider({ children }: { children: ReactNode }) {
  const [language, setState] = useState<Language>("en");
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    // Only a browser has an address to read; the router drops the `?lang` when it moves to the first screen.
    const asked = Platform.OS === "web" ? new URLSearchParams(window.location.search).get("lang") : null;
    loadChoice(getLocales().map((l) => l.languageCode), asked)
      .then((choice) => {
        startPage(choice, isRtl(choice));
        setState(choice);
      })
      .finally(() => setLoaded(true));
  }, []);

  const setLanguage = useCallback((l: Language) => {
    setState(l);
    void saveChoice(l);
  }, []);

  // Once the saved choice is known, make the layout direction match it (a restart when it does not).
  useEffect(() => {
    if (loaded) void matchDirection(isRtl(language));
  }, [loaded, language]);

  const value = useMemo(() => ({ language, t: makeTranslator(language), loaded, setLanguage }), [language, loaded, setLanguage]);
  return (
    <Context.Provider value={value}>
      {/* The page's `dir` turns the rows round; this one also tells react-native-web which side `start` is. */}
      {Platform.OS === "web" ? (
        <Directed direction={isRtl(language) ? "rtl" : "ltr"} style={{ flex: 1 }}>
          {children}
        </Directed>
      ) : (
        children
      )}
    </Context.Provider>
  );
}

export function useLanguage(): Value {
  const value = useContext(Context);
  if (!value) throw new Error("useLanguage needs a LanguageProvider");
  return value;
}

/** The translator for the current language: `const t = useT(); t("login.signIn")`. */
export const useT = (): Translator => useLanguage().t;
