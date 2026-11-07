import { useState } from "react";
import { KeyboardAvoidingView, Platform, ScrollView, StyleSheet, View } from "react-native";

import { requestEmailChange } from "@/auth/email-change";
import { canChangeEmail, canChangePassword, canSaveName, profileMessage, type ProfileOutcome } from "@/auth/profile";
import { useSession } from "@/auth/session";
import { Button } from "@/components/button";
import { ListGroup, ListRow } from "@/components/list-group";
import { PageHeader } from "@/components/page-header";
import { ProfileSheet } from "@/components/profile-sheet";
import { Screen } from "@/components/screen";
import { Text } from "@/components/text";
import { TextField } from "@/components/text-field";
import { useT } from "@/i18n/use-language";
import { space } from "@/theme/tokens";

// Your own account: name (saved here), password and email (each in a sheet that asks for the current
// password). The email only changes when the link mailed to the new address is opened.
export default function Profile() {
  const t = useT();
  const { user, changeName, changePassword } = useSession();
  const saved = user?.name ?? "";
  const [name, setName] = useState(saved);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [sheet, setSheet] = useState<"password" | "email" | null>(null);

  async function saveName() {
    setBusy(true);
    setMessage(null);
    const outcome = await changeName(name.trim());
    setBusy(false);
    if (outcome === "ok") setName(name.trim());
    else setMessage(profileMessage(t, outcome));
  }

  return (
    <Screen>
      <PageHeader title={t("profile.title")} />
      <KeyboardAvoidingView style={styles.flex} behavior={Platform.OS === "ios" ? "padding" : undefined}>
        <ScrollView contentContainerStyle={styles.body} keyboardShouldPersistTaps="handled">
          <View style={styles.form}>
            <TextField
              label={t("profile.name")}
              value={name}
              onChangeText={(v) => {
                setName(v);
                setMessage(null);
              }}
              autoCorrect={false}
              editable={!busy}
              onSubmitEditing={() => canSaveName(name, saved) && void saveName()}
            />
            {message && (
              <Text color="danger" accessibilityRole="alert">
                {message}
              </Text>
            )}
            <Button title={t("profile.saveName")} onPress={() => void saveName()} busy={busy} disabled={busy || !canSaveName(name, saved)} />
          </View>
          <ListGroup title={t("profile.signIn")}>
            <ListRow label={t("profile.email")} value={user?.email} onPress={() => setSheet("email")} />
            <ListRow label={t("profile.password")} onPress={() => setSheet("password")} />
          </ListGroup>
        </ScrollView>
      </KeyboardAvoidingView>
      {sheet === "password" && <PasswordSheet onChange={changePassword} onClose={() => setSheet(null)} />}
      {sheet === "email" && <EmailSheet onClose={() => setSheet(null)} />}
    </Screen>
  );
}

function PasswordSheet({
  onChange,
  onClose,
}: {
  onChange: (current: string, next: string) => Promise<ProfileOutcome>;
  onClose: () => void;
}) {
  const t = useT();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [repeat, setRepeat] = useState("");
  return (
    <ProfileSheet
      title={t("profile.passwordTitle")}
      intro={t("reset.intro")}
      canSave={canChangePassword(current, next, repeat)}
      saveLabel={t("reset.save")}
      onSave={() => onChange(current, next)}
      done={t("profile.passwordDone")}
      onClose={onClose}
    >
      {(clear, busy) => (
        <>
          <TextField label={t("profile.currentPassword")} value={current} onChangeText={(v) => { setCurrent(v); clear(); }} secureTextEntry autoCapitalize="none" autoCorrect={false} autoComplete="current-password" editable={!busy} />
          <TextField label={t("reset.password")} value={next} onChangeText={(v) => { setNext(v); clear(); }} secureTextEntry autoCapitalize="none" autoCorrect={false} autoComplete="new-password" editable={!busy} />
          <TextField label={t("reset.repeat")} value={repeat} onChangeText={(v) => { setRepeat(v); clear(); }} secureTextEntry autoCapitalize="none" autoCorrect={false} autoComplete="new-password" editable={!busy} />
          {repeat !== "" && next !== repeat && <Text color="danger">{t("reset.noMatch")}</Text>}
        </>
      )}
    </ProfileSheet>
  );
}

function EmailSheet({ onClose }: { onClose: () => void }) {
  const t = useT();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  return (
    <ProfileSheet
      title={t("profile.emailTitle")}
      intro={t("profile.emailIntro")}
      canSave={canChangeEmail(email, password)}
      saveLabel={t("profile.emailSend")}
      onSave={() => requestEmailChange(email, password)}
      done={t("profile.emailDone", { email: email.trim() })}
      onClose={onClose}
    >
      {(clear, busy) => (
        <>
          <TextField label={t("profile.newEmail")} value={email} onChangeText={(v) => { setEmail(v); clear(); }} keyboardType="email-address" autoCapitalize="none" autoCorrect={false} autoComplete="email" editable={!busy} />
          <TextField label={t("profile.currentPassword")} value={password} onChangeText={(v) => { setPassword(v); clear(); }} secureTextEntry autoCapitalize="none" autoCorrect={false} autoComplete="current-password" editable={!busy} />
        </>
      )}
    </ProfileSheet>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  body: { padding: space.xl, gap: space.xl },
  form: { gap: space.md },
});
