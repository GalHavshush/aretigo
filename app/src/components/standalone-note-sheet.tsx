import { useState } from "react";
import { KeyboardAvoidingView, Modal, Platform, Pressable, StyleSheet, Switch, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { Button } from "@/components/button";
import { Text } from "@/components/text";
import { TextField } from "@/components/text-field";
import { confirm } from "@/confirm";
import { useT } from "@/i18n/use-language";
import { canSaveNote, MAX_NOTE_LENGTH, noteMessage, type NoteOutcome, type StandaloneNote } from "@/schedule/notes";
import { radius, space } from "@/theme/tokens";
import { useTheme } from "@/theme/use-theme";

type Props = {
  name: string; // whom the note is about
  note?: StandaloneNote; // none: a new note
  readOnly: boolean; // someone else's note, which the server would refuse to change
  onSave: (body: string, shared: boolean) => Promise<NoteOutcome>;
  onDelete: () => Promise<NoteOutcome>;
  onClose: () => void;
};

// A note outside a class: new, or opened from the Notes card. Unlike the report's note sheet it saves
// straight to the server, and stays open with the reason when the server refuses. Mounted only while open.
export function StandaloneNoteSheet({ name, note, readOnly, onSave, onDelete, onClose }: Props) {
  const { colors } = useTheme();
  const insets = useSafeAreaInsets();
  const t = useT();
  const [body, setBody] = useState(note?.body ?? "");
  const [shared, setShared] = useState(note?.shared_with_member ?? false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const first = name.split(/\s+/)[0];

  async function finish(outcome: Promise<NoteOutcome>) {
    setBusy(true);
    const result = await outcome;
    setBusy(false);
    if (result === "ok") onClose();
    else setMessage(noteMessage(t, result));
  }

  async function askDelete() {
    const yes = await confirm({
      title: t("notes.deleteAsk"),
      message: t("notes.deleteBody"),
      confirm: t("notes.delete"),
      cancel: t("common.cancel"),
      danger: true,
    });
    if (yes) void finish(onDelete());
  }

  return (
    <Modal transparent animationType="slide" visible onRequestClose={onClose}>
      <Pressable accessibilityLabel={t("common.cancel")} accessibilityRole="button" onPress={onClose} style={styles.backdrop} />
      <KeyboardAvoidingView behavior={Platform.OS === "ios" ? "padding" : undefined}>
        <View style={[styles.sheet, { backgroundColor: colors.background, paddingBottom: insets.bottom + space.xl }]}>
          <Text variant="eyebrow">{t(note ? "notes.editFor" : "notes.newFor", { name })}</Text>
          <TextField
            label={t("notes.title")}
            value={body}
            onChangeText={setBody}
            multiline
            maxLength={MAX_NOTE_LENGTH}
            editable={!readOnly && !busy}
            autoFocus={!note}
            style={styles.input}
          />
          <View style={styles.shareRow}>
            <View style={styles.shareText}>
              <Text>{t("report.share", { name: first })}</Text>
              <Text variant="caption" color="textMuted">
                {shared ? t("report.sharedHint", { name: first }) : t("report.privateHint")}
              </Text>
            </View>
            <Switch
              accessibilityLabel={t("report.share", { name: first })}
              value={shared}
              onValueChange={setShared}
              disabled={readOnly || busy}
              trackColor={{ false: colors.border, true: colors.primary }}
            />
          </View>
          {message && (
            <Text color="danger" accessibilityRole="alert">
              {message}
            </Text>
          )}
          {!readOnly && (
            <Button
              title={t("report.saveNote")}
              busy={busy}
              disabled={!canSaveNote(body, shared, note)}
              onPress={() => void finish(onSave(body.trim(), shared))}
            />
          )}
          {note && !readOnly && <Button variant="link" danger title={t("notes.delete")} onPress={askDelete} disabled={busy} />}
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
  shareRow: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: space.md },
  shareText: { flex: 1 },
  input: { minHeight: 120, paddingTop: space.md, paddingBottom: space.md, textAlignVertical: "top", borderRadius: radius.md },
});
