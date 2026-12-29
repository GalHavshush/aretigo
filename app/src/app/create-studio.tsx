import { getCalendars } from "expo-localization";
import { useState } from "react";
import { KeyboardAvoidingView, Platform, ScrollView, StyleSheet, View } from "react-native";

import { canCreateStudio, createMessage, createStudio, type CreateFailure } from "@/auth/create-studio";
import { useSession } from "@/auth/session";
import { useLegal } from "@/auth/use-legal";
import { Button } from "@/components/button";
import { ChoiceSheet } from "@/components/choice-sheet";
import { LegalConsent } from "@/components/legal-consent";
import { ListGroup, ListRow } from "@/components/list-group";
import { PageHeader } from "@/components/page-header";
import { Screen } from "@/components/screen";
import { Text } from "@/components/text";
import { TextField } from "@/components/text-field";
import { useLanguage } from "@/i18n/use-language";
import { timezoneOptions } from "@/studio/details";
import { space } from "@/theme/tokens";

const MAX_NAME = 100; // as the API

// Opens a new studio, with the person filling this in as its owner, and signs them in. The studio's
// language is the app's, and its timezone starts as the phone's.
export default function CreateStudio() {
  const { t, language } = useLanguage();
  const { signInWithTokens } = useSession();
  const { legal, failed: legalFailed, reload: reloadLegal } = useLegal();
  const [studioName, setStudioName] = useState("");
  const [timezone, setTimezone] = useState(() => getCalendars()[0]?.timeZone ?? "UTC");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const [agreed, setAgreed] = useState(false);
  const [picking, setPicking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<CreateFailure | null>(null);

  async function create() {
    if (legal === null) return;
    setBusy(true);
    setFailure(null);
    const result = await createStudio({
      studio_name: studioName.trim(),
      timezone,
      locale: language,
      name: name.trim(),
      email: email.trim(),
      password,
      legal_version: legal.version,
    });
    if (!result.ok) {
      setBusy(false);
      setFailure(result.outcome);
      if (result.outcome === "legalChanged") {
        // The documents changed since they were shown: show them again and ask again.
        setAgreed(false);
        void reloadLegal();
      }
      return;
    }
    const signedIn = await signInWithTokens(result.access, result.refresh);
    // On success this screen is gone (it only exists signed out) and Home is shown.
    if (signedIn !== "ok") {
      setBusy(false);
      setFailure("notSignedIn");
    }
  }

  const edit = (set: (v: string) => void) => (v: string) => {
    set(v);
    setFailure(null);
  };

  return (
    <Screen>
      <PageHeader title={t("createStudio.title")} backLabel={t("forgot.back")} />
      <KeyboardAvoidingView style={styles.flex} behavior={Platform.OS === "ios" ? "padding" : undefined}>
        <ScrollView contentContainerStyle={styles.body} keyboardShouldPersistTaps="handled">
          <View style={styles.group}>
            <TextField
              label={t("studio.name")}
              value={studioName}
              onChangeText={edit(setStudioName)}
              maxLength={MAX_NAME}
              autoCorrect={false}
              editable={!busy}
            />
            <ListGroup>
              <ListRow
                label={t("studio.timezone")}
                value={timezone.replace(/_/g, " ")}
                onPress={() => !busy && setPicking(true)}
              />
            </ListGroup>
          </View>
          <View style={styles.group}>
            <Text variant="eyebrow" color="textMuted">
              {t("createStudio.you")}
            </Text>
            <TextField
              label={t("invitePage.name")}
              value={name}
              onChangeText={edit(setName)}
              maxLength={MAX_NAME}
              autoComplete="name"
              editable={!busy}
            />
            <TextField
              label={t("login.email")}
              value={email}
              onChangeText={edit(setEmail)}
              autoCapitalize="none"
              autoCorrect={false}
              keyboardType="email-address"
              autoComplete="email"
              editable={!busy}
            />
            <TextField
              label={t("login.password")}
              value={password}
              onChangeText={edit(setPassword)}
              secureTextEntry
              autoCapitalize="none"
              autoCorrect={false}
              autoComplete="new-password"
              editable={!busy}
            />
            <Text variant="caption" color="textMuted">
              {t("createStudio.passwordHint")}
            </Text>
            <TextField
              label={t("invitePage.repeat")}
              value={repeat}
              onChangeText={edit(setRepeat)}
              secureTextEntry
              autoCapitalize="none"
              autoCorrect={false}
              autoComplete="new-password"
              editable={!busy}
            />
            {repeat !== "" && password !== repeat && <Text color="danger">{t("reset.noMatch")}</Text>}
          </View>
          <View style={styles.group}>
            <LegalConsent legal={legal} agreed={agreed} onChange={setAgreed} disabled={busy} />
            {legalFailed && (
              <>
                <Text color="danger" accessibilityRole="alert">
                  {t("common.cantReach")}
                </Text>
                <Button variant="link" title={t("common.tryAgain")} onPress={() => void reloadLegal()} />
              </>
            )}
            {failure && (
              <Text color="danger" accessibilityRole="alert">
                {createMessage(t, failure)}
              </Text>
            )}
            <Button
              title={t("createStudio.create")}
              onPress={() => void create()}
              busy={busy}
              disabled={busy || legal === null || !canCreateStudio({ studioName, name, email, password, repeat, agreed })}
            />
          </View>
        </ScrollView>
      </KeyboardAvoidingView>
      {picking && (
        <ChoiceSheet
          title={t("studio.timezone")}
          options={timezoneOptions(timezone)}
          selected={timezone}
          onPick={(zone) => {
            setTimezone(zone);
            setFailure(null);
          }}
          onClose={() => setPicking(false)}
        />
      )}
    </Screen>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  body: { padding: space.xl, paddingBottom: space.xxl, gap: space.xl },
  group: { gap: space.md },
});
