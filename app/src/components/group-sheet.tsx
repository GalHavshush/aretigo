import { useState } from "react";
import { KeyboardAvoidingView, Modal, Platform, Pressable, StyleSheet, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { Button } from "@/components/button";
import { Text } from "@/components/text";
import { TextField } from "@/components/text-field";
import { useT } from "@/i18n/use-language";
import { canSave, groupMessage, type Group, type GroupOutcome } from "@/schedule/groups";
import { radius, space } from "@/theme/tokens";
import { useTheme } from "@/theme/use-theme";

type Props = {
  group?: Group; // none: a new group
  onSave: (name: string) => Promise<GroupOutcome>;
  onDelete: (id: string) => Promise<GroupOutcome>;
  onClose: () => void;
};

// Adds a group or renames and deletes one. The server judges every try; a refusal is shown here and
// the sheet stays open, success closes it. Mounted only while open, so every opening starts clean.
export function GroupSheet({ group, onSave, onDelete, onClose }: Props) {
  const { colors } = useTheme();
  const insets = useSafeAreaInsets();
  const t = useT();
  const [name, setName] = useState(group?.name ?? "");
  const [busy, setBusy] = useState<"save" | "delete" | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  async function run(kind: "save" | "delete", call: () => Promise<GroupOutcome>) {
    setBusy(kind);
    setMessage(null);
    const outcome = await call();
    setBusy(null);
    if (outcome === "ok") onClose();
    else setMessage(groupMessage(t, outcome));
  }

  return (
    <Modal transparent animationType="slide" visible onRequestClose={onClose}>
      <Pressable accessibilityLabel={t("common.cancel")} accessibilityRole="button" onPress={onClose} style={styles.backdrop} />
      <KeyboardAvoidingView behavior={Platform.OS === "ios" ? "padding" : undefined}>
        <View style={[styles.sheet, { backgroundColor: colors.background, paddingBottom: insets.bottom + space.xl }]}>
          <Text variant="eyebrow">{t(group ? "groups.sheetEdit" : "groups.sheetNew")}</Text>
          <TextField
            label={t("groups.name")}
            value={name}
            onChangeText={setName}
            maxLength={100}
            editable={busy === null}
            autoFocus={!group}
          />
          {message && (
            <Text color="danger" accessibilityRole="alert">
              {message}
            </Text>
          )}
          <Button
            title={t(group ? "groups.save" : "groups.create")}
            onPress={() => void run("save", () => onSave(name.trim()))}
            busy={busy === "save"}
            disabled={busy !== null || !canSave(name, group)}
          />
          {group && (
            <Button
              variant="link"
              danger
              title={t("groups.delete", { name: group.name })}
              onPress={() => void run("delete", () => onDelete(group.id))}
              busy={busy === "delete"}
              disabled={busy !== null}
            />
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
});
