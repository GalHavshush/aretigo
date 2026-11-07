import { useState } from "react";
import { KeyboardAvoidingView, Modal, Platform, Pressable, StyleSheet, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { Button } from "@/components/button";
import { ChoiceChip } from "@/components/choice-chip";
import { Text } from "@/components/text";
import { TextField } from "@/components/text-field";
import { useT } from "@/i18n/use-language";
import type { Group } from "@/schedule/groups";
import { canAddWalkIn, walkInMessage, type WalkInOutcome } from "@/schedule/walk-ins";
import { radius, space } from "@/theme/tokens";
import { useTheme } from "@/theme/use-theme";

type Props = {
  groups: Group[];
  onAdd: (name: string, groupId: string, email: string) => Promise<WalkInOutcome>;
  onClose: () => void;
};

// Adds someone who has no account (coaches and owners). The server judges every try; a refusal is shown
// here and the sheet stays open. Mounted only while open, so every opening starts clean.
export function AddWalkInSheet({ groups, onAdd, onClose }: Props) {
  const { colors } = useTheme();
  const insets = useSafeAreaInsets();
  const t = useT();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [groupId, setGroupId] = useState<string | null>(groups.length === 1 ? groups[0].id : null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  async function add() {
    if (groupId === null) return;
    setBusy(true);
    setMessage(null);
    const outcome = await onAdd(name, groupId, email);
    setBusy(false);
    if (outcome === "ok") onClose();
    else setMessage(walkInMessage(t, outcome));
  }

  return (
    <Modal transparent animationType="slide" visible onRequestClose={onClose}>
      <Pressable accessibilityLabel={t("common.cancel")} accessibilityRole="button" onPress={onClose} style={styles.backdrop} />
      <KeyboardAvoidingView behavior={Platform.OS === "ios" ? "padding" : undefined}>
        <View style={[styles.sheet, { backgroundColor: colors.background, paddingBottom: insets.bottom + space.xl }]}>
          <Text variant="eyebrow">{t("walkIn.title")}</Text>
          <Text variant="caption" color="textMuted">
            {t("walkIn.hint")}
          </Text>
          <TextField label={t("walkIn.name")} value={name} onChangeText={setName} editable={!busy} autoFocus />
          <TextField
            label={t("walkIn.emailOptional")}
            value={email}
            onChangeText={setEmail}
            keyboardType="email-address"
            autoCapitalize="none"
            autoCorrect={false}
            editable={!busy}
          />
          {groups.length > 1 && (
            <>
              <Text variant="label">{t("invite.group")}</Text>
              <View style={styles.chips}>
                {groups.map((g) => (
                  <ChoiceChip key={g.id} label={g.name} selected={groupId === g.id} onPress={() => setGroupId(g.id)} />
                ))}
              </View>
            </>
          )}
          {message && (
            <Text color="danger" accessibilityRole="alert">
              {message}
            </Text>
          )}
          <Button title={t("walkIn.add")} onPress={() => void add()} busy={busy} disabled={busy || !canAddWalkIn(name, email, groupId)} />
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
