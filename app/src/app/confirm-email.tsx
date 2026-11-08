import { useLocalSearchParams, useRouter } from "expo-router";
import { useState } from "react";
import { ScrollView, StyleSheet } from "react-native";

import { confirmEmailChange } from "@/auth/email-change";
import { profileMessage } from "@/auth/profile";
import { useSession } from "@/auth/session";
import { Button } from "@/components/button";
import { PageHeader } from "@/components/page-header";
import { Screen } from "@/components/screen";
import { Text } from "@/components/text";
import { useLanguage } from "@/i18n/use-language";
import { space } from "@/theme/tokens";

// Opens from the link mailed to the new address (aretigo://confirm-email?token=...). It confirms only on a
// tap: a mail scanner or link preview that opens the link must not change the email. Success ends every
// login of the account, this one included, so the person signs in again with the new address.
export default function ConfirmEmail() {
  const { token } = useLocalSearchParams<{ token?: string }>();
  // Keyed by the token: a second link opened while this screen is showing starts fresh, not on the old result.
  return <ConfirmForm key={token ?? ""} token={token} />;
}

function ConfirmForm({ token }: { token?: string }) {
  const router = useRouter();
  const { t } = useLanguage();
  const { signOut } = useSession();
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [dead, setDead] = useState(!token);
  const [done, setDone] = useState(false);

  async function confirm() {
    if (!token) return;
    setBusy(true);
    setMessage(null);
    const outcome = await confirmEmailChange(token);
    setBusy(false);
    if (outcome === "ok") setDone(true);
    else if (outcome === "linkDead") setDead(true);
    else setMessage(profileMessage(t, outcome));
  }

  // Drop this phone's session (the server already ended it) so "/" is the sign-in screen, not the app.
  async function goIn() {
    await signOut();
    router.replace("/");
  }

  return (
    <Screen>
      <PageHeader title={t("confirmEmail.title")} />
      <ScrollView contentContainerStyle={styles.body}>
        {done ? (
          <>
            <Text accessibilityRole="alert">{t("confirmEmail.done")}</Text>
            <Button title={t("reset.signIn")} onPress={() => void goIn()} />
          </>
        ) : dead ? (
          <Text color="danger" accessibilityRole="alert">
            {t("confirmEmail.linkDead")}
          </Text>
        ) : (
          <>
            <Text color="textMuted">{t("confirmEmail.intro")}</Text>
            {message && (
              <Text color="danger" accessibilityRole="alert">
                {message}
              </Text>
            )}
            <Button title={t("confirmEmail.confirm")} onPress={() => void confirm()} busy={busy} disabled={busy} />
          </>
        )}
      </ScrollView>
    </Screen>
  );
}

const styles = StyleSheet.create({
  body: { padding: space.xl, gap: space.md },
});
