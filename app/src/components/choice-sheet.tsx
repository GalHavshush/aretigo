import { Modal, Pressable, StyleSheet, View } from "react-native";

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

// A few choices in a sheet from the bottom: tap one and it closes. Mounted only while open.
export function ChoiceSheet<T extends string>({ title, options, selected, onPick, onClose }: Props<T>) {
  const t = useT();
  return (
    <Modal transparent animationType="slide" visible onRequestClose={onClose}>
      <Pressable accessibilityLabel={t("common.cancel")} accessibilityRole="button" onPress={onClose} style={styles.backdrop} />
      <Sheet>
        <Text variant="title">{title}</Text>
        <View style={styles.options}>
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
        </View>
      </Sheet>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: "rgba(0,0,0,0.45)" },
  options: { gap: 8, marginTop: 12 },
});
