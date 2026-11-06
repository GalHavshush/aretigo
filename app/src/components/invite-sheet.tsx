import { useState } from "react";
import { KeyboardAvoidingView, Modal, Platform, Pressable, StyleSheet, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { roleLabel } from "@/auth/role";
import { Button } from "@/components/button";
import { ChoiceChip } from "@/components/choice-chip";
import { Text } from "@/components/text";
import { TextField } from "@/components/text-field";
import { useT } from "@/i18n/use-language";
import type { Group } from "@/schedule/groups";
import { canInvite, INVITE_ROLES, inviteMessage, type InviteOutcome, type InviteRole } from "@/schedule/invite";
import { radius, space } from "@/theme/tokens";
import { useTheme } from "@/theme/use-theme";

type Props = {
  groups: Group[];
  onSend: (email: string, role: InviteRole, groupId: string) => Promise<InviteOutcome>;
  onSent: (email: string) => void; // the invitation went out: the screen says so and the sheet closes
  onClose: () => void;
};

// Invites an email to the studio as an owner, coach or member. The server judges every try; a refusal
// is shown here and the sheet stays open. Mounted only while open, so every opening starts clean.
export function InviteSheet({ groups, onSend, onSent, onClose }: Props) {
  const { colors } = useTheme();
  const insets = useSafeAreaInsets();
  const t = useT();
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<InviteRole>("member");
  const [groupId, setGroupId] = useState<string | null>(groups.length === 1 ? groups[0].id : null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  async function send() {
    if (groupId === null) return;
    setBusy(true);
    setMessage(null);
    const outcome = await onSend(email, role, groupId);
    setBusy(false);
    if (outcome === "ok") onSent(email.trim());
    else setMessage(inviteMessage(t, outcome));
  }

  return (
    <Modal transparent animationType="slide" visible onRequestClose={onClose}>
      <Pressable accessibilityLabel={t("common.cancel")} accessibilityRole="button" onPress={onClose} style={styles.backdrop} />
      <KeyboardAvoidingView behavior={Platform.OS === "ios" ? "padding" : undefined}>
        <View style={[styles.sheet, { backgroundColor: colors.background, paddingBottom: insets.bottom + space.xl }]}>
          <Text variant="eyebrow">{t("invite.title")}</Text>
          <TextField
            label={t("invite.email")}
            value={email}
            onChangeText={setEmail}
            keyboardType="email-address"
            autoCapitalize="none"
            autoCorrect={false}
            editable={!busy}
            autoFocus
          />
          <Text variant="label">{t("invite.role")}</Text>
          <View style={styles.chips}>
            {INVITE_ROLES.map((r) => (
              <ChoiceChip key={r} label={roleLabel(t, r)} selected={role === r} onPress={() => setRole(r)} />
            ))}
          </View>
          <Text variant="label">{t("invite.group")}</Text>
          <View style={styles.chips}>
            {groups.map((g) => (
              <ChoiceChip key={g.id} label={g.name} selected={groupId === g.id} onPress={() => setGroupId(g.id)} />
            ))}
          </View>
          {message && (
            <Text color="danger" accessibilityRole="alert">
              {message}
            </Text>
          )}
          <Button title={t("invite.send")} onPress={() => void send()} busy={busy} disabled={busy || !canInvite(email, groupId)} />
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
  chips: { flexDirection: "row", flexWrap: "wrap", gap: space.sm },
});
