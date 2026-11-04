import { ScrollView, StyleSheet } from "react-native";

import { ChoiceChip } from "@/components/choice-chip";
import { useT } from "@/i18n/use-language";
import type { Group } from "@/schedule/groups";
import { space } from "@/theme/tokens";

// A row of chips for staff: All, then one per group. Tapping the chosen group again goes back to All.
export function GroupFilter({
  groups,
  selected,
  onSelect,
}: {
  groups: Group[];
  selected: string | null;
  onSelect: (id: string | null) => void;
}) {
  const t = useT();
  return (
    <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.row}>
      <ChoiceChip label={t("schedule.allGroups")} selected={selected === null} onPress={() => onSelect(null)} />
      {groups.map((g) => (
        <ChoiceChip key={g.id} label={g.name} selected={selected === g.id} onPress={() => onSelect(selected === g.id ? null : g.id)} />
      ))}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: "row", gap: space.sm },
});
