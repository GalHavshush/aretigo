import { useState } from "react";
import { Pressable, StyleSheet, View } from "react-native";

import { Button } from "@/components/button";
import { DatePicker } from "@/components/date-picker";
import { Text } from "@/components/text";
import { useT } from "@/i18n/use-language";
import { dateLabel } from "@/schedule/series";
import { space } from "@/theme/tokens";

type Props = {
  until: string | null; // the last date, "2026-12-22", or null for no end
  firstDate: string; // the picker starts there and offers nothing earlier
  onChange: (until: string | null) => void;
  disabled?: boolean;
};

// "Until: No end date" of a new weekly class: tap to pick the last date, or clear it again.
export function UntilRow({ until, firstDate, onChange, disabled }: Props) {
  const t = useT();
  const [open, setOpen] = useState(false);
  return (
    <View style={styles.group}>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={t("newSeries.until")}
        disabled={disabled}
        onPress={() => setOpen((o) => !o)}
        style={styles.row}
      >
        <Text>{t("newSeries.until")}</Text>
        <Text color="textMuted">{until ? dateLabel(until, t.locale) : t("newSeries.noEnd")}</Text>
      </Pressable>
      {open && (
        <DatePicker value={until} min={firstDate} onChange={onChange} onClose={() => setOpen(false)} />
      )}
      {until && (
        <Button
          variant="link"
          title={t("newSeries.clearEnd")}
          onPress={() => {
            setOpen(false);
            onChange(null);
          }}
          disabled={disabled}
        />
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  group: { gap: space.sm },
  row: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: space.md },
});
