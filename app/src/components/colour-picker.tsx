import { Pressable, StyleSheet, View } from "react-native";

import { useT } from "@/i18n/use-language";
import { COLOURS, classColours, radius, space, type ClassColour } from "@/theme/tokens";
import { useTheme } from "@/theme/use-theme";

// Written out so the i18n usage test can see each key is used.
const LABEL = {
  orange: "colour.orange",
  peach: "colour.peach",
  blue: "colour.blue",
  green: "colour.green",
  purple: "colour.purple",
  grey: "colour.grey",
} as const;

// A class type's colour as a small round dot (list rows).
export function ColourDot({ name }: { name: string }) {
  const { scheme } = useTheme();
  const fill = classColours[scheme][name as ClassColour] ?? classColours[scheme].orange;
  return <View style={[styles.dot, { backgroundColor: fill }]} />;
}

// The palette as a row of squares; the chosen one has a ring.
export function ColourPicker({ value, onChange }: { value: ClassColour; onChange: (c: ClassColour) => void }) {
  const { scheme, colors } = useTheme();
  const t = useT();
  return (
    <View style={styles.row}>
      {COLOURS.map((name) => (
        <Pressable
          key={name}
          accessibilityRole="button"
          accessibilityLabel={t(LABEL[name])}
          accessibilityState={{ selected: value === name }}
          onPress={() => onChange(name)}
          style={[
            styles.swatch,
            { backgroundColor: classColours[scheme][name] },
            value === name && { borderWidth: 3, borderColor: colors.text },
          ]}
        />
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  dot: { width: 14, height: 14, borderRadius: 7 },
  row: { flexDirection: "row", flexWrap: "wrap", gap: space.md },
  swatch: { width: 44, height: 44, borderRadius: radius.md },
});
