import { useState } from "react";
import { KeyboardAvoidingView, Platform, StyleSheet, View } from "react-native";

import { canRequest } from "@/auth/password";
import { requestReset } from "@/auth/password-reset";
import { Button } from "@/components/button";
import { PageHeader } from "@/components/page-header";
import { Screen } from "@/components/screen";
import { Text } from "@/components/text";
import { TextField } from "@/components/text-field";
import { useLanguage } from "@/i18n/use-language";
import { space } from "@/theme/tokens";

// Asks for a reset link by email. Whatever the address, the answer on screen is the same: the server
// does not say whether an account exists, and neither does this screen.
export default function ForgotPassword() {
  const { t } = useLanguage();
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const [failed, setFailed] = useState(false);

  async function send() {
    setBusy(true);
    setFailed(false);
    const ok = await requestReset(email);
    setBusy(false);
    if (ok) setSent(true);
    else setFailed(true);
  }

  return (
    <Screen>
      <PageHeader title={t("forgot.title")} backLabel={t("forgot.back")} />
      <KeyboardAvoidingView style={styles.flex} behavior={Platform.OS === "ios" ? "padding" : undefined}>
        <View style={styles.body}>
          {sent ? (
            <Text accessibilityRole="alert">{t("forgot.sent")}</Text>
          ) : (
            <>
              <Text color="textMuted">{t("forgot.intro")}</Text>
              <TextField
                label={t("login.email")}
                value={email}
                onChangeText={setEmail}
                autoCapitalize="none"
                autoCorrect={false}
                keyboardType="email-address"
                autoComplete="email"
                editable={!busy}
                autoFocus
              />
              {failed && (
                <Text color="danger" accessibilityRole="alert">
                  {t("common.cantReach")}
                </Text>
              )}
              <Button title={t("forgot.send")} onPress={() => void send()} busy={busy} disabled={busy || !canRequest(email)} />
            </>
          )}
        </View>
      </KeyboardAvoidingView>
    </Screen>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  body: { padding: space.xl, gap: space.md },
});
