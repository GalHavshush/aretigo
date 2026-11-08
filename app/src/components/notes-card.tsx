import { useState } from "react";
import { ActivityIndicator, Pressable, StyleSheet, View } from "react-native";

import { Button } from "@/components/button";
import { StandaloneNoteSheet } from "@/components/standalone-note-sheet";
import { Text } from "@/components/text";
import { useSession } from "@/auth/session";
import { useT } from "@/i18n/use-language";
import { authorLabel, canChange, type StandaloneNote } from "@/schedule/notes";
import { useStandaloneNotes } from "@/schedule/use-standalone-notes";
import { formatDay, startOfDay } from "@/schedule/time";
import { radius, space } from "@/theme/tokens";
import { useTheme } from "@/theme/use-theme";

// What staff wrote about this person outside any class, above their classes on the timeline: the
// notes, newest first, and a button to add one. A tap opens a note to edit, share or delete.
export function NotesCard({ participantId, name, timeZone, now }: { participantId: string; name: string; timeZone: string; now: number }) {
  const { colors } = useTheme();
  const { user, studio } = useSession();
  const t = useT();
  const notes = useStandaloneNotes(participantId);
  // undefined: closed; null: a new note; otherwise the note being opened
  const [open, setOpen] = useState<StandaloneNote | null | undefined>(undefined);

  const when = (n: StandaloneNote) => formatDay(startOfDay(Date.parse(n.created_at), timeZone), now, timeZone, t);
  const status = (n: StandaloneNote) => t(n.shared_with_member ? "notes.shared" : "notes.private");

  return (
    <View style={styles.card}>
      <Text variant="eyebrow">{t("notes.title")}</Text>
      {notes.status === "loading" && <ActivityIndicator color={colors.textMuted} />}
      {notes.status === "error" && (
        <View style={styles.center}>
          <Text color="danger" accessibilityRole="alert">
            {t("notes.loadError")}
          </Text>
          <Button variant="link" title={t("common.tryAgain")} onPress={notes.retry} />
        </View>
      )}
      {notes.status === "ready" && notes.notes.length === 0 && <Text color="textMuted">{t("notes.empty")}</Text>}
      {notes.status === "ready" &&
        notes.notes.map((n) => (
          <Pressable
            key={n.id}
            accessibilityRole="button"
            accessibilityLabel={t("notes.open", { when: when(n), status: status(n), author: authorLabel(t, n, user?.id) })}
            onPress={() => setOpen(n)}
            style={[styles.note, { backgroundColor: colors.surface }]}
          >
            <Text variant="caption" color="textMuted">
              {`${when(n)} · ${status(n)} · ${authorLabel(t, n, user?.id)}`}
            </Text>
            <Text numberOfLines={4}>{n.body}</Text>
          </Pressable>
        ))}
      {notes.status === "ready" && <Button variant="outline" wide title={t("notes.add")} onPress={() => setOpen(null)} />}
      {open !== undefined && (
        <StandaloneNoteSheet
          name={name}
          note={open ?? undefined}
          readOnly={open !== null && !canChange(studio?.role, open, user?.id)}
          onSave={(body, shared) => (open ? notes.change(open.id, body, shared) : notes.add(body, shared))}
          onDelete={() => (open ? notes.remove(open.id) : Promise.resolve("ok"))}
          onClose={() => setOpen(undefined)}
        />
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { gap: space.sm, paddingBottom: space.lg },
  center: { alignItems: "center", gap: space.sm },
  note: { borderRadius: radius.lg, padding: space.lg, gap: space.xs },
});
