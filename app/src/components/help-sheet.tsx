import { Modal, Pressable, ScrollView, StyleSheet, useWindowDimensions } from "react-native";

import { Button } from "@/components/button";
import { Sheet } from "@/components/screen";
import { Text } from "@/components/text";
import { useT } from "@/i18n/use-language";

type Props = { title: string; body: string; onClose: () => void };

// A short explanation in a sheet from the bottom, opened by a row's "?" button. Mounted only while
// open. Tapping outside the sheet or "Got it" closes it.
export function HelpSheet({ title, body, onClose }: Props) {
  const t = useT();
  const { height } = useWindowDimensions();
  return (
    <Modal transparent animationType="slide" visible onRequestClose={onClose}>
      <Pressable accessibilityLabel={t("common.cancel")} accessibilityRole="button" onPress={onClose} style={styles.backdrop} />
      <Sheet>
        <Text variant="title">{title}</Text>
        <ScrollView style={{ maxHeight: height * 0.5 }}>
          <Text color="textMuted">{body}</Text>
        </ScrollView>
        <Button title={t("help.close")} onPress={onClose} />
      </Sheet>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: "rgba(0,0,0,0.45)" },
});
