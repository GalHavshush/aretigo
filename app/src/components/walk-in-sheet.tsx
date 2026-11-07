import { useState } from "react";
import { KeyboardAvoidingView, Modal, Platform, Pressable, StyleSheet, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { Button } from "@/components/button";
import { Text } from "@/components/text";
import { TextField } from "@/components/text-field";
import { useT } from "@/i18n/use-language";
import { canInviteWalkIn, walkInMessage, type WalkIn, type WalkInOutcome } from "@/schedule/walk-ins";
import { radius, space } from "@/theme/tokens";
import { useTheme } from "@/theme/use-theme";

type Props = {
  walkIn: WalkIn;
  onInvite: (email: string) => Promise<WalkInOutcome>; // saves the address if it changed, then invites
  onSent: (email: string) => void; // the invitation went out: the screen says so and the sheet closes
  onTimeline: () => void;
  onClose: () => void;
};

// An owner's sheet for one walk-in: fill in or fix the email and send the invitation, or open the timeline.
// The server judges every try; a refusal is shown here and the sheet stays open. Mounted only while open.
export function WalkInSheet({ walkIn, onInvite, onSent, onTimeline, onClose }: Props) {
  const { colors } = useTheme();
  const insets = useSafeAreaInsets();
  const t = useT();
  const [email, setEmail] = useState(walkIn.email ?? "");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  async function invite() {
    setBusy(true);
    setMessage(null);
    const outcome = await onInvite(email);
    setBusy(false);
    if (outcome === "ok") onSent(email.trim());
    else setMessage(walkInMessage(t, outcome));
  }

  return (
    <Modal transparent animationType="slide" visible onRequestClose={onClose}>
      <Pressable accessibilityLabel={t("common.cancel")} accessibilityRole="button" onPress={onClose} style={styles.backdrop} />
      <KeyboardAvoidingView behavior={Platform.OS === "ios" ? "padding" : undefined}>
        <View style={[styles.sheet, { backgroundColor: colors.background, paddingBottom: insets.bottom + space.xl }]}>
          <Text variant="title">{walkIn.name}</Text>
          <TextField
            label={t("invite.email")}
            value={email}
            onChangeText={(value) => {
              setEmail(value);
              setMessage(null); // an old refusal no longer describes what is typed
            }}
            keyboardType="email-address"
            autoCapitalize="none"
            autoCorrect={false}
            editable={!busy}
          />
          <Text variant="caption" color="textMuted">
            {t("walkIn.inviteHint")}
          </Text>
          {message && (
            <Text color="danger" accessibilityRole="alert">
              {message}
            </Text>
          )}
          <Button title={t("walkIn.sendInvite")} onPress={() => void invite()} busy={busy} disabled={busy || !canInviteWalkIn(email)} />
          <Button variant="outline" title={t("person.timeline")} onPress={onTimeline} disabled={busy} />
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
});
