import { useState, type ReactNode } from "react";
import { Pressable, StyleSheet, View } from "react-native";

import { Text } from "@/components/text";
import { space } from "@/theme/tokens";

type Props = {
  title: string;
  aside?: ReactNode; // a link at the end of the title row ("All"); pressing it does not collapse
  children: ReactNode;
};

// One block of a Home: a title row that opens and closes it. Open when the screen appears; what the
// person closed is forgotten with the screen, so every launch shows everything.
export function HomeSection({ title, aside, children }: Props) {
  const [open, setOpen] = useState(true);
  const toggle = () => setOpen((o) => !o);
  return (
    <View style={styles.section}>
      <View style={styles.head}>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={title}
          accessibilityState={{ expanded: open }}
          onPress={toggle}
          style={styles.title}
        >
          <Text variant="eyebrow" color="textMuted">
            {title}
          </Text>
        </Pressable>
        {aside}
        <Pressable accessibilityRole="button" accessibilityLabel={title} accessibilityState={{ expanded: open }} onPress={toggle} style={styles.chevron}>
          <Text variant="title" color="textMuted" style={{ transform: [{ rotate: open ? "90deg" : "0deg" }] }}>
            ›
          </Text>
        </Pressable>
      </View>
      {open && children}
    </View>
  );
}

const styles = StyleSheet.create({
  section: { gap: space.sm },
  head: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", minHeight: 44 },
  title: { flex: 1, minHeight: 44, justifyContent: "center" },
  chevron: { width: 44, minHeight: 44, alignItems: "center", justifyContent: "center" },
});
