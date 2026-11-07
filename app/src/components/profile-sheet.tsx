import { type ReactNode, useState } from "react";
import { KeyboardAvoidingView, Modal, Platform, Pressable, ScrollView, StyleSheet, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { profileMessage, type ProfileOutcome } from "@/auth/profile";
import { Button } from "@/components/button";
import { Text } from "@/components/text";
import { useT } from "@/i18n/use-language";
import { radius, space } from "@/theme/tokens";
import { useTheme } from "@/theme/use-theme";

type Props = {
  title: string;
  intro?: string;
  // The fields; they are the caller's, so it can read what was typed.
  children: (clearMessage: () => void, busy: boolean) => ReactNode;
  canSave: boolean;
  saveLabel: string;
  // Sends the form. "ok" shows `done` in place of the form; anything else is worded under the fields.
  onSave: () => Promise<ProfileOutcome>;
  done: string;
  onClose: () => void;
};

// The sheet behind "Change password" and "Change email": a few fields, a save button, the server's
// refusal in words, and a closing note when it worked. Mounted only while open, so what was typed
// (passwords included) never outlives the sheet.
export function ProfileSheet({ title, intro, children, canSave, saveLabel, onSave, done, onClose }: Props) {
  const { colors } = useTheme();
  const insets = useSafeAreaInsets();
  const t = useT();
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [finished, setFinished] = useState(false);

  const close = () => {
    if (!busy) onClose();
  };

  async function save() {
    setBusy(true);
    setMessage(null);
    const outcome = await onSave();
    setBusy(false);
    if (outcome === "ok") setFinished(true);
    else setMessage(profileMessage(t, outcome));
  }

  return (
    <Modal transparent animationType="slide" visible onRequestClose={close}>
      <Pressable accessibilityLabel={t("common.cancel")} accessibilityRole="button" onPress={close} style={styles.backdrop} />
      <KeyboardAvoidingView behavior={Platform.OS === "ios" ? "padding" : undefined}>
        <View style={[styles.sheet, { backgroundColor: colors.background, paddingBottom: insets.bottom + space.xl }]}>
          <View style={[styles.grabber, { backgroundColor: colors.border }]} />
          <ScrollView style={styles.scroll} keyboardShouldPersistTaps="handled" contentContainerStyle={styles.content}>
            <Text variant="pageTitle">{title}</Text>
            {finished ? (
              <Text accessibilityRole="alert">{done}</Text>
            ) : (
              <>
                {intro && <Text color="textMuted">{intro}</Text>}
                {children(() => setMessage(null), busy)}
                {message && (
                  <Text color="danger" accessibilityRole="alert">
                    {message}
                  </Text>
                )}
              </>
            )}
          </ScrollView>
          {finished ? (
            <Button title={t("profile.close")} onPress={onClose} />
          ) : (
            <>
              <Button title={saveLabel} onPress={() => void save()} busy={busy} disabled={busy || !canSave} />
              <Button variant="outline" wide title={t("common.cancel")} onPress={close} disabled={busy} />
            </>
          )}
        </View>
      </KeyboardAvoidingView>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: "rgba(0,0,0,0.45)" },
  sheet: {
    borderTopLeftRadius: radius.xl,
    borderTopRightRadius: radius.xl,
    paddingHorizontal: space.xl,
    paddingTop: space.xl,
    gap: space.md,
  },
  grabber: { alignSelf: "center", width: 40, height: 5, borderRadius: 3, marginTop: -space.sm },
  scroll: { maxHeight: 460 },
  content: { gap: space.lg },
});
