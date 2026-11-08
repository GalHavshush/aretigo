import { Modal, Pressable, ScrollView, StyleSheet, useWindowDimensions } from "react-native";

import { Button } from "@/components/button";
import { Sheet } from "@/components/screen";
import { Text } from "@/components/text";
import { useT } from "@/i18n/use-language";

type Props<T extends string> = {
  title: string;
  options: { value: T; label: string }[];
  selected?: T; // none: a plain menu of actions
  onPick: (value: T) => void;
  onClose: () => void;
};

// A few choices in a sheet from the bottom (it scrolls when there are many): tap one and it closes. Mounted only while open.
export function ChoiceSheet<T extends string>({ title, options, selected, onPick, onClose }: Props<T>) {
  const t = useT();
  const { height } = useWindowDimensions();
  return (
    <Modal transparent animationType="slide" visible onRequestClose={onClose}>
      <Pressable accessibilityLabel={t("common.cancel")} accessibilityRole="button" onPress={onClose} style={styles.backdrop} />
      <Sheet>
        <Text variant="title">{title}</Text>
        <ScrollView style={{ maxHeight: height * 0.55 }} contentContainerStyle={styles.options}>
          {options.map((o) => (
            <Button
              key={o.value}
              variant="choice"
              title={o.label}
              selected={o.value === selected}
              onPress={() => {
                onPick(o.value);
                onClose();
              }}
            />
          ))}
        </ScrollView>
      </Sheet>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: "rgba(0,0,0,0.45)" },
  options: { gap: 8, marginTop: 12 },
});
