import { Modal, Pressable, StyleSheet } from "react-native";

import { Button } from "@/components/button";
import { Sheet } from "@/components/screen";
import { Text } from "@/components/text";
import { useT } from "@/i18n/use-language";

type Props = { onAccept: () => void; onDecline: () => void };

// Our own few words before the phone's permission prompt (which iOS shows only once): what the
// notifications are for. "Turn on" opens the phone's prompt; "Not now" is remembered and not asked again.
export function PushExplainerSheet({ onAccept, onDecline }: Props) {
  const t = useT();
  return (
    <Modal transparent animationType="slide" visible onRequestClose={onDecline}>
      <Pressable accessibilityLabel={t("push.notNow")} accessibilityRole="button" onPress={onDecline} style={styles.backdrop} />
      <Sheet>
        <Text variant="title">{t("push.title")}</Text>
        <Text color="textMuted">{t("push.body")}</Text>
        <Button title={t("push.turnOn")} onPress={onAccept} />
        <Button variant="link" title={t("push.notNow")} onPress={onDecline} />
      </Sheet>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: "rgba(0,0,0,0.45)" },
});
