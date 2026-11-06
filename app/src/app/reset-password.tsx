import { useLocalSearchParams, useRouter } from "expo-router";
import { useState } from "react";
import { KeyboardAvoidingView, Platform, ScrollView, StyleSheet, View } from "react-native";

import { canReset, resetMessage } from "@/auth/password";
import { confirmReset } from "@/auth/password-reset";
import { Button } from "@/components/button";
import { PageHeader } from "@/components/page-header";
import { Screen } from "@/components/screen";
import { Text } from "@/components/text";
import { TextField } from "@/components/text-field";
import { useLanguage } from "@/i18n/use-language";
import { space } from "@/theme/tokens";

// Opens from the link in the reset email (aretigo://reset-password?token=...). The token is read from the
// link and only sent back: never shown or logged. Success does not sign anyone in, because the server ends
// every login of that account; the person signs in with the new password.
export default function ResetPassword() {
  const { token } = useLocalSearchParams<{ token?: string }>();
  // Keyed by the token: a second link opened while this screen is showing starts a fresh form, not the old result.
  return <ResetForm key={token ?? ""} token={token} />;
}

function ResetForm({ token }: { token?: string }) {
  const router = useRouter();
  const { t } = useLanguage();
  const [password, setPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [dead, setDead] = useState(!token);
  const [done, setDone] = useState(false);

  async function save() {
    if (!token) return;
    setBusy(true);
    setMessage(null);
    const outcome = await confirmReset(token, password);
    setBusy(false);
    if (outcome === "ok") setDone(true);
    else if (outcome === "linkDead") setDead(true);
    else setMessage(resetMessage(t, outcome));
  }

  // "/" is the app when signed in and the sign-in screen when not
  const goIn = () => router.replace("/");

  return (
    <Screen>
      <PageHeader title={t("reset.title")} />
      <KeyboardAvoidingView style={styles.flex} behavior={Platform.OS === "ios" ? "padding" : undefined}>
        <ScrollView contentContainerStyle={styles.body} keyboardShouldPersistTaps="handled">
          {done ? (
            <>
              <Text accessibilityRole="alert">{t("reset.done")}</Text>
              <Button title={t("reset.signIn")} onPress={goIn} />
            </>
          ) : dead ? (
            <>
              <Text color="danger" accessibilityRole="alert">
                {t("reset.linkDead")}
              </Text>
              <Button title={t("reset.requestNew")} onPress={() => router.replace("/forgot-password")} />
            </>
          ) : (
            <View style={styles.form}>
              <Text color="textMuted">{t("reset.intro")}</Text>
              <TextField
                label={t("reset.password")}
                value={password}
                onChangeText={(v) => {
                  setPassword(v);
                  setMessage(null);
                }}
                secureTextEntry
                autoCapitalize="none"
                autoCorrect={false}
                autoComplete="new-password"
                editable={!busy}
                autoFocus
              />
              <TextField
                label={t("reset.repeat")}
                value={repeat}
                onChangeText={(v) => {
                  setRepeat(v);
                  setMessage(null);
                }}
                secureTextEntry
                autoCapitalize="none"
                autoCorrect={false}
                autoComplete="new-password"
                editable={!busy}
                onSubmitEditing={() => canReset(password, repeat) && void save()}
              />
              {repeat !== "" && password !== repeat && <Text color="danger">{t("reset.noMatch")}</Text>}
              {message && (
                <Text color="danger" accessibilityRole="alert">
                  {message}
                </Text>
              )}
              <Button title={t("reset.save")} onPress={() => void save()} busy={busy} disabled={busy || !canReset(password, repeat)} />
            </View>
          )}
        </ScrollView>
      </KeyboardAvoidingView>
    </Screen>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  body: { padding: space.xl, gap: space.md },
  form: { gap: space.md },
});
