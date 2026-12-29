import { useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Keyboard, KeyboardAvoidingView, Platform, StyleSheet, View } from "react-native";

import { Button } from "@/components/button";
import { Directed } from "@/components/directed";
import { Hero, Screen, Sheet } from "@/components/screen";
import { Text } from "@/components/text";
import { TextField } from "@/components/text-field";
import { useSession, type SignInResult } from "@/auth/session";
import type { Key } from "@/i18n/en";
import { useLanguage } from "@/i18n/use-language";
import { lineHeightFor } from "@/theme/fonts";
import { type } from "@/theme/tokens";

const MESSAGES: Record<Exclude<SignInResult, "ok">, Key> = {
  invalid: "login.invalid",
  unreachable: "common.cantReach",
  error: "common.wentWrong",
};

// The orange block shrinks when the keyboard opens: the big logo and the slogan go and the title gets smaller, so it still fits.
function useKeyboardOpen() {
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const ios = Platform.OS === "ios";
    const show = Keyboard.addListener(ios ? "keyboardWillShow" : "keyboardDidShow", () => setOpen(true));
    const hide = Keyboard.addListener(ios ? "keyboardWillHide" : "keyboardDidHide", () => setOpen(false));
    return () => {
      show.remove();
      hide.remove();
    };
  }, []);
  return open;
}

export default function Login() {
  const { signIn } = useSession();
  const router = useRouter();
  const { t, language } = useLanguage();
  const keyboardOpen = useKeyboardOpen();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // Hebrew lines are taller, which would push the slogan down: take that back so it sits where it does in English
  const titleExtra = 2 * (lineHeightFor(type.display.fontSize, type.display.lineHeight, language) - type.display.lineHeight);
  const canSubmit = email.trim() !== "" && password !== "" && !busy;

  async function submit() {
    if (!canSubmit) return;
    setBusy(true);
    setError(null);
    const result = await signIn(email.trim(), password);
    // On success this screen is replaced, so only a failure touches its state again.
    if (result !== "ok") {
      setError(t(MESSAGES[result]));
      setBusy(false);
    }
  }

  return (
    <Screen accent>
      {/* Lifts the sheet above the keyboard; the orange block shrinks to make room. */}
      <KeyboardAvoidingView
        style={{ flex: 1 }}
        behavior="padding"
      >
        <Hero logoSize={keyboardOpen ? undefined : 440}>
          <Text variant={keyboardOpen ? "heading" : "display"} color="onAccent">
            {keyboardOpen ? t("login.title").replace("\n", " ") : t("login.title")}
          </Text>
          {/* the brand line sits on the left in every language, clear of the figure's raised arm */}
          {!keyboardOpen && (
            <Directed style={{ alignSelf: "stretch", alignItems: "flex-start", marginTop: -titleExtra }}>
              <Text variant="eyebrow" color="onAccent">
                {t("brand.slogan")}
              </Text>
            </Directed>
          )}
        </Hero>
        <Sheet keyboardOpen={keyboardOpen}>
          <TextField
            label={t("login.email")}
            value={email}
            onChangeText={setEmail}
            autoCapitalize="none"
            autoCorrect={false}
            keyboardType="email-address"
            autoComplete="email"
          />
          <TextField
            label={t("login.password")}
            value={password}
            onChangeText={setPassword}
            secureTextEntry
            autoCapitalize="none"
            autoCorrect={false}
            autoComplete="current-password"
            onSubmitEditing={submit}
          />
          {error && (
            <Text color="danger" accessibilityRole="alert">
              {error}
            </Text>
          )}
          <Button
            title={t(busy ? "login.signingIn" : "login.signIn")}
            onPress={submit}
            disabled={!canSubmit}
          />
          <View style={styles.links}>
            <Button variant="link" title={t("login.forgot")} onPress={() => router.push("/forgot-password")} />
            <Button variant="link" title={t("login.createStudio")} onPress={() => router.push("/create-studio")} />
          </View>
        </Sheet>
      </KeyboardAvoidingView>
    </Screen>
  );
}

const styles = StyleSheet.create({
  // side by side, so the sheet is no taller; on a narrow phone or with large text the second one wraps
  links: { flexDirection: "row", flexWrap: "wrap", justifyContent: "center" },
});
