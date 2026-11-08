import { Children, type ReactNode } from "react";
import { Pressable, StyleSheet, View } from "react-native";

import { Text } from "@/components/text";
import { radius, space } from "@/theme/tokens";
import { useTheme } from "@/theme/use-theme";
import { Chevron } from "@/components/chevron";

// A small heading and a white card of rows with hairlines between them: the Settings look.
export function ListGroup({ title, children }: { title?: string; children: ReactNode }) {
  const { colors } = useTheme();
  const rows = Children.toArray(children);
  return (
    <View style={styles.group}>
      {title && (
        <Text variant="eyebrow" color="textMuted" style={styles.title}>
          {title}
        </Text>
      )}
      <View style={[styles.card, { backgroundColor: colors.surface, borderColor: colors.border }]}>
        {rows.map((row, i) => (
          <View key={i}>
            {i > 0 && <View style={[styles.line, { backgroundColor: colors.border }]} />}
            {row}
          </View>
        ))}
      </View>
    </View>
  );
}

type RowProps = {
  label: string;
  value?: string; // the muted text before the chevron
  onPress?: () => void; // with it the row is a button with a chevron
  right?: ReactNode; // a control instead of a value: a switch, a segmented choice
  danger?: boolean;
  note?: string; // a second, smaller line under the label
  muted?: boolean; // a row that is set aside (archived)
  left?: ReactNode; // before the label: a colour dot
  plain?: boolean; // a button without a chevron: Sign out
  help?: { label: string; onPress: () => void }; // a "?" button after the label that opens an explanation
};

export function ListRow({ label, value, note, muted, onPress, right, danger, plain, left, help }: RowProps) {
  const { colors } = useTheme();
  const body = (
    <>
      {left}
      <View style={styles.label}>
        <View style={styles.labelLine}>
          <Text color={danger ? "danger" : muted ? "textMuted" : "text"} style={styles.labelText}>
            {label}
          </Text>
          {help && (
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={help.label}
              onPress={help.onPress}
              hitSlop={10}
              style={[styles.help, { borderColor: colors.textMuted }]}
            >
              <Text variant="caption" color="textMuted">
                ?
              </Text>
            </Pressable>
          )}
        </View>
        {note && (
          <Text variant="caption" color="textMuted">
            {note}
          </Text>
        )}
      </View>
      {value !== undefined && <Text color="textMuted">{value}</Text>}
      {right && <View style={styles.right}>{right}</View>}
      {onPress && !plain && right === undefined && (
        <Chevron />
      )}
    </>
  );
  return onPress ? (
    <Pressable accessibilityRole="button" accessibilityLabel={label} onPress={onPress} style={styles.row}>
      {body}
    </Pressable>
  ) : (
    <View style={styles.row} accessibilityLabel={label}>
      {body}
    </View>
  );
}

const styles = StyleSheet.create({
  group: { gap: space.sm },
  title: { paddingHorizontal: space.xs },
  card: { borderRadius: radius.lg - 4, borderWidth: 1, overflow: "hidden" },
  line: { height: 1, marginStart: space.lg },
  row: { minHeight: 52, flexDirection: "row", alignItems: "center", gap: space.md, paddingHorizontal: space.lg },
  label: { flex: 1, paddingVertical: space.sm },
  labelLine: { flexDirection: "row", alignItems: "center", gap: space.sm },
  labelText: { flexShrink: 1 },
  help: { width: 22, height: 22, borderRadius: 11, borderWidth: 1, alignItems: "center", justifyContent: "center" },
  right: { justifyContent: "center" },
});
