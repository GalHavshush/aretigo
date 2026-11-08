import { StyleSheet, View } from "react-native";

import { Text } from "@/components/text";
import { useT } from "@/i18n/use-language";
import type { OwnNote } from "@/schedule/notes";
import { noteMeta } from "@/schedule/timeline";
import { formatDay, startOfDay } from "@/schedule/time";
import { radius, space } from "@/theme/tokens";
import { useTheme } from "@/theme/use-theme";

// What coaches shared with this person outside any class, read-only: when, who wrote it, the text.
export function MyNotesCard({ notes, timeZone, now }: { notes: OwnNote[]; timeZone: string; now: number }) {
  const { colors } = useTheme();
  const t = useT();
  if (notes.length === 0) return null;
  return (
    <View style={styles.card}>
      <Text variant="eyebrow">{t("myNotes.title")}</Text>
      {notes.map((n) => (
        <View key={n.id} style={[styles.note, { backgroundColor: colors.surface }]}>
          <Text variant="caption" color="textMuted">
            {`${formatDay(startOfDay(Date.parse(n.created_at), timeZone), now, timeZone, t)} · ${noteMeta(t, { author_name: n.author_name })}`}
          </Text>
          <Text content>{n.body}</Text>
        </View>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { gap: space.sm },
  note: { borderRadius: radius.lg, padding: space.lg, gap: space.xs },
});
