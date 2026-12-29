import { reloadAppAsync } from "expo";
import * as SplashScreen from "expo-splash-screen";
import { useEffect, useState } from "react";
import { Platform, StyleSheet, View } from "react-native";

import { Button } from "@/components/button";
import { Screen } from "@/components/screen";
import { Text } from "@/components/text";
import { LanguageProvider, useLanguage } from "@/i18n/use-language";
import { space } from "@/theme/tokens";
import { PreferenceProvider, usePreference } from "@/theme/use-preference";

// The router's own `retry` always comes back at Home, so a browser loads the page again instead. A phone cannot
// open one page again: it can only start over, which is at Home.
const web = Platform.OS === "web";
const goHome = () => (web ? window.location.replace("/") : void reloadAppAsync());

function Message({ crashedAt }: { crashedAt: string | null }) {
  const { t, loaded } = useLanguage();
  const { loaded: preferenceLoaded } = usePreference();
  const ready = loaded && preferenceLoaded;

  useEffect(() => {
    if (ready) SplashScreen.hide(); // still up when the crash came before the first screen
  }, [ready]);

  if (!ready) return null;
  return (
    <Screen>
      <View style={styles.center}>
        <Text variant="title" accessibilityRole="alert">
          {t("crash.title")}
        </Text>
        <Text color="textMuted" style={styles.body}>
          {t("crash.body")}
        </Text>
        {crashedAt && <Button title={t("common.tryAgain")} onPress={() => window.location.replace(crashedAt)} />}
        <Button variant={crashedAt ? "link" : "primary"} title={t("crash.home")} onPress={goHome} />
      </View>
    </Screen>
  );
}

/** What is shown when drawing a screen fails. It replaces the whole app, so it brings its own language and colours. */
export function CrashScreen() {
  const [crashedAt] = useState(() => (web ? window.location.href : null)); // now, before the router clears it
  return (
    <PreferenceProvider>
      <LanguageProvider>
        <Message crashedAt={crashedAt} />
      </LanguageProvider>
    </PreferenceProvider>
  );
}

const styles = StyleSheet.create({
  center: { flex: 1, justifyContent: "center", padding: space.xl, gap: space.md },
  body: { marginBottom: space.md },
});
