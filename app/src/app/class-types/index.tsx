import { useRouter } from "expo-router";
import { useState } from "react";
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { Button } from "@/components/button";
import { ColourDot } from "@/components/colour-picker";
import { ListGroup, ListRow } from "@/components/list-group";
import { PageHeader } from "@/components/page-header";
import { Screen } from "@/components/screen";
import { Text } from "@/components/text";
import { useT } from "@/i18n/use-language";
import { useGroups } from "@/schedule/use-groups";
import { splitTypes, typeMessage, typeRows, type ClassType } from "@/schedule/class-types";
import { useClassTypes } from "@/schedule/use-class-types";
import { useSeries } from "@/schedule/use-series";
import { space } from "@/theme/tokens";
import { useTheme } from "@/theme/use-theme";

export default function ClassTypesScreen() {
  const { colors } = useTheme();
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const t = useT();
  const types = useClassTypes();
  const weekly = useSeries();
  const groups = useGroups();
  const [busyId, setBusyId] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  async function restore(type: ClassType) {
    setBusyId(type.id);
    setMessage(null);
    setMessage(typeMessage(t, await types.unarchive(type.id)));
    setBusyId(null);
  }

  const { active, archived } = types.status === "ready" ? splitTypes(types.types) : { active: [], archived: [] };
  // the weekly count is a nicety: without the list the rows just say how people join
  const rows = typeRows(
    t,
    active,
    weekly.status === "ready" ? weekly.series : [],
    groups.status === "ready" ? groups.groups : [],
  );
  const open = (id: string) => router.push({ pathname: "/class-types/[id]", params: { id } });

  return (
    <Screen>
      <PageHeader
        title={t("classTypes.title")}
        backLabel={t("classTypes.back")}
        action={
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={t("classTypes.new")}
            onPress={() => open("new")}
            style={[styles.plus, { backgroundColor: colors.accent }]}
          >
            <Text variant="title" color="onAccent">
              +
            </Text>
          </Pressable>
        }
      />
      {types.status === "loading" && <ActivityIndicator style={styles.center} color={colors.textMuted} />}
      {types.status === "error" && (
        <View style={styles.center}>
          <Text color="danger" accessibilityRole="alert">
            {t("classTypes.loadError")}
          </Text>
          <Button variant="link" title={t("common.tryAgain")} onPress={types.retry} />
        </View>
      )}
      {types.status === "ready" && (
        <ScrollView contentContainerStyle={[styles.list, { paddingBottom: insets.bottom + space.xl }]}>
          <Text color="textMuted">{t("classTypes.intro")}</Text>
          {message && (
            <Text color="danger" accessibilityRole="alert">
              {message}
            </Text>
          )}
          {active.length === 0 && archived.length === 0 && <Text color="textMuted">{t("classTypes.empty")}</Text>}
          {rows.length > 0 && (
            <ListGroup>
              {rows.map((r) => (
                <ListRow key={r.id} left={<ColourDot name={r.colour} />} label={r.name} note={r.note} onPress={() => open(r.id)} />
              ))}
            </ListGroup>
          )}
          {archived.length > 0 && (
            <ListGroup title={t("classTypes.archived")}>
              {archived.map((c) => (
                <ListRow
                  key={c.id}
                  label={c.name}
                  note={t("classTypes.hidden")}
                  muted
                  right={
                    <View style={styles.restore}>
                      <Button
                        variant="choice"
                        title={t("classTypes.unarchive")}
                        busy={busyId === c.id}
                        onPress={() => void restore(c)}
                      />
                    </View>
                  }
                />
              ))}
            </ListGroup>
          )}
        </ScrollView>
      )}
    </Screen>
  );
}

const styles = StyleSheet.create({
  center: { flex: 1, alignItems: "center", justifyContent: "center", gap: space.sm },
  list: { padding: space.xl, gap: space.lg },
  restore: { width: 112 },
  plus: { width: 44, height: 44, borderRadius: 22, alignItems: "center", justifyContent: "center" },
});
