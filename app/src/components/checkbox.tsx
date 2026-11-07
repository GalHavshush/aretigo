import { Pressable, StyleSheet, View } from "react-native";

import { Text } from "@/components/text";
import { radius, space } from "@/theme/tokens";
import { useTheme } from "@/theme/use-theme";

type Props = { checked: boolean; onChange: (checked: boolean) => void; disabled?: boolean; label: string };

// A tick box with its label; the whole row is the button.
export function Checkbox({ checked, onChange, disabled, label }: Props) {
  const { colors } = useTheme();
  return (
    <Pressable
      accessibilityRole="checkbox"
      accessibilityState={{ checked, disabled }}
      accessibilityLabel={label}
      disabled={disabled}
      onPress={() => onChange(!checked)}
      style={styles.row}
    >
      <View
        style={[
          styles.box,
          { borderColor: checked ? colors.primary : colors.border, backgroundColor: checked ? colors.primary : colors.surface },
        ]}
      >
        {checked && <Text style={styles.tick}>{"\u2713"}</Text>}
      </View>
      <Text style={styles.label}>{label}</Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: "row", alignItems: "flex-start", gap: space.md },
  box: { width: 26, height: 26, borderRadius: radius.sm, borderWidth: 2, alignItems: "center", justifyContent: "center" },
  tick: { color: "#fff", lineHeight: 20 },
  label: { flex: 1 },
});
