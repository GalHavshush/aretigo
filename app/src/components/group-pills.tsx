import { StyleSheet, View } from "react-native";

import { Pill } from "@/components/pill";
import { space } from "@/theme/tokens";

// The groups a class is for, one quiet pill each, wrapping onto a second line when there are many.
// No groups means Everyone, which shows nothing.
export function GroupPills({ names }: { names: string[] }) {
  if (names.length === 0) return null;
  return (
    <View style={styles.wrap}>
      {names.map((name) => (
        <Pill key={name} label={name} tone="outline" />
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { flexDirection: "row", flexWrap: "wrap", gap: space.xs },
});
