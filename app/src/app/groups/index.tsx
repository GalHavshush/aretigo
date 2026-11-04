import { useState } from "react";
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { Button } from "@/components/button";
import { GroupSheet } from "@/components/group-sheet";
import { ListGroup, ListRow } from "@/components/list-group";
import { PageHeader } from "@/components/page-header";
import { Screen } from "@/components/screen";
import { Text } from "@/components/text";
import { useT } from "@/i18n/use-language";
import type { Group } from "@/schedule/groups";
import { useGroups } from "@/schedule/use-groups";
import { space } from "@/theme/tokens";
import { useTheme } from "@/theme/use-theme";

// The owner's list of the studio's groups (Kids, Teens, Adults...). A tap opens a group to rename
// or delete it; the + adds one.
export default function GroupsScreen() {
  const { colors } = useTheme();
  const insets = useSafeAreaInsets();
  const t = useT();
  const groups = useGroups();
  const [open, setOpen] = useState<Group | "new" | null>(null);

  return (
    <Screen>
      <PageHeader
        title={t("groups.title")}
        backLabel={t("groups.back")}
        action={
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={t("groups.new")}
            onPress={() => setOpen("new")}
            style={[styles.plus, { backgroundColor: colors.accent }]}
          >
            <Text variant="title" color="onAccent">
              +
            </Text>
          </Pressable>
        }
      />
      {groups.status === "loading" && <ActivityIndicator style={styles.center} color={colors.textMuted} />}
      {groups.status === "error" && (
        <View style={styles.center}>
          <Text color="danger" accessibilityRole="alert">
            {t("groups.loadError")}
          </Text>
          <Button variant="link" title={t("common.tryAgain")} onPress={groups.retry} />
        </View>
      )}
      {groups.status === "ready" && (
        <ScrollView contentContainerStyle={[styles.list, { paddingBottom: insets.bottom + space.xl }]}>
          <Text color="textMuted">{t("groups.intro")}</Text>
          <ListGroup>
            {groups.groups.map((g) => (
              <ListRow key={g.id} label={g.name} onPress={() => setOpen(g)} />
            ))}
          </ListGroup>
        </ScrollView>
      )}
      {open && (
        <GroupSheet
          group={open === "new" ? undefined : open}
          onSave={(name) => (open === "new" ? groups.create(name) : groups.rename(open.id, name))}
          onDelete={groups.remove}
          onClose={() => setOpen(null)}
        />
      )}
    </Screen>
  );
}

const styles = StyleSheet.create({
  center: { flex: 1, alignItems: "center", justifyContent: "center", gap: space.sm },
  list: { padding: space.xl, gap: space.lg },
  plus: { width: 44, height: 44, borderRadius: 22, alignItems: "center", justifyContent: "center" },
});
