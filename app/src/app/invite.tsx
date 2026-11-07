import { useLocalSearchParams, useRouter } from "expo-router";
import { useCallback, useEffect, useState } from "react";
import { ActivityIndicator, KeyboardAvoidingView, Platform, ScrollView, StyleSheet, View } from "react-native";

import { acceptMessage, canAccept, sameEmail, type AcceptFailure } from "@/auth/invite-accept";
import { acceptInvite, previewInvite, type PreviewResult } from "@/auth/invite-link";
import { roleLabel } from "@/auth/role";
import { useSession } from "@/auth/session";
import { openPage, useLegal } from "@/auth/use-legal";
import { Checkbox } from "@/components/checkbox";
import { Button } from "@/components/button";
import { PageHeader } from "@/components/page-header";
import { Screen } from "@/components/screen";
import { Text } from "@/components/text";
import { TextField } from "@/components/text-field";
import { useLanguage } from "@/i18n/use-language";
import { space } from "@/theme/tokens";

// Opens from the link in the invitation email (aretigo://invite?token=...), signed in or out. It first asks the
// API what the link is for, then joins the studio and starts the session from the tokens the API returns.
export default function Invite() {
  const { token } = useLocalSearchParams<{ token?: string }>();
  // Keyed by the token: a second link opened while this screen is showing starts afresh.
  return <InviteScreen key={token ?? ""} token={token} />;
}

function InviteScreen({ token }: { token?: string }) {
  const router = useRouter();
  const { t } = useLanguage();
  const { legal, failed: legalFailed, reload: reloadLegal } = useLegal();
  const { user, signOut, signInWithTokens } = useSession();
  const [preview, setPreview] = useState<PreviewResult | null>(token ? null : { kind: "dead" });
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const [agreed, setAgreed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<AcceptFailure | null>(null);

  const load = useCallback(async () => {
    if (!token) return;
    setPreview(null);
    setPreview(await previewInvite(token));
  }, [token]);
  useEffect(() => {
    void load();
  }, [load]);

  async function join() {
    if (!token || preview?.kind !== "ok" || legal === null) return;
    setBusy(true);
    setFailure(null);
    const result = await acceptInvite(token, password, legal.version, preview.preview.has_account ? undefined : name);
    if (!result.ok) {
      setBusy(false);
      setFailure(result.outcome);
      if (result.outcome === "legalChanged") {
        // The documents changed since they were shown: show them again and ask again.
        setAgreed(false);
        reloadLegal();
      }
      return;
    }
    // Only now, with the invitation used, does another signed-in account give way.
    if (user && !sameEmail(user.email, preview.preview.email)) await signOut();
    const signedIn = await signInWithTokens(result.access, result.refresh);
    setBusy(false);
    if (signedIn === "ok") router.replace("/");
    else setFailure(signedIn === "unreachable" ? "unreachable" : "error");
  }

  const edit = (set: (v: string) => void) => (v: string) => {
    set(v);
    setFailure(null);
  };
  const goIn = () => router.replace("/");

  let body;
  if (preview === null || (preview.kind === "ok" && legal === null && !legalFailed)) {
    body = (
      <View style={styles.form}>
        <ActivityIndicator />
        <Text color="textMuted">{t("invitePage.checking")}</Text>
      </View>
    );
  } else if (preview.kind === "dead" || failure === "linkDead") {
    body = (
      <Text color="danger" accessibilityRole="alert">
        {t("invitePage.linkDead")}
      </Text>
    );
  } else if (preview.kind !== "ok") {
    body = (
      <>
        <Text color="danger" accessibilityRole="alert">
          {t(preview.kind === "unreachable" ? "common.cantReach" : "common.wentWrong")}
        </Text>
        <Button title={t("common.tryAgain")} onPress={() => void load()} />
      </>
    );
  } else if (preview.kind === "ok" && legalFailed) {
    body = (
      <>
        <Text color="danger" accessibilityRole="alert">
          {t("common.cantReach")}
        </Text>
        <Button title={t("common.tryAgain")} onPress={reloadLegal} />
      </>
    );
  } else if (failure === "alreadyMember") {
    body = (
      <>
        <Text accessibilityRole="alert">{t("invitePage.alreadyMember")}</Text>
        <Button title={t("invitePage.openApp")} onPress={goIn} />
      </>
    );
  } else {
    const { email, studio_name, role, has_account } = preview.preview;
    body = (
      <View style={styles.form}>
        <Text variant="title">{t("invitePage.joining", { studio: studio_name })}</Text>
        <Text>{t("invitePage.role", { role: roleLabel(t, role) })}</Text>
        <Text color="textMuted">{t(has_account ? "invitePage.existingIntro" : "invitePage.newIntro", { email })}</Text>
        {user && !sameEmail(user.email, email) && (
          <Text color="textMuted">{t("invitePage.otherAccount", { email: user.email })}</Text>
        )}
        {!has_account && (
          <TextField label={t("invitePage.name")} value={name} onChangeText={edit(setName)} autoComplete="name" editable={!busy} />
        )}
        <TextField
          label={t("invitePage.password")}
          value={password}
          onChangeText={edit(setPassword)}
          secureTextEntry
          autoCapitalize="none"
          autoCorrect={false}
          autoComplete={has_account ? "current-password" : "new-password"}
          editable={!busy}
        />
        {!has_account && (
          <>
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
          </>
        )}
        <Checkbox checked={agreed} onChange={setAgreed} disabled={busy} label={t("invitePage.agree")} />
        {legal && (
          <View style={styles.links}>
            <Text accessibilityRole="link" variant="label" color="primary" onPress={() => openPage(legal.terms_url)}>
              {t("legal.terms")}
            </Text>
            <Text accessibilityRole="link" variant="label" color="primary" onPress={() => openPage(legal.privacy_url)}>
              {t("legal.privacy")}
            </Text>
          </View>
        )}
        {failure && (
          <Text color="danger" accessibilityRole="alert">
            {acceptMessage(t, failure)}
          </Text>
        )}
        <Button
          title={t("invitePage.join")}
          onPress={() => void join()}
          busy={busy}
          disabled={busy || !canAccept(has_account, name, password, repeat, agreed)}
        />
      </View>
    );
  }

  return (
    <Screen>
      <PageHeader title={t("invitePage.title")} />
      <KeyboardAvoidingView style={styles.flex} behavior={Platform.OS === "ios" ? "padding" : undefined}>
        <ScrollView contentContainerStyle={styles.body} keyboardShouldPersistTaps="handled">
          {body}
        </ScrollView>
      </KeyboardAvoidingView>
    </Screen>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  body: { padding: space.xl, gap: space.md },
  form: { gap: space.md },
  links: { gap: space.xs, paddingStart: 26 + space.md },
});
