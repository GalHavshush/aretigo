import { useRouter } from "expo-router";
import { ActivityIndicator, ScrollView, StyleSheet, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { Button } from "@/components/button";
import { ListGroup, ListRow } from "@/components/list-group";
import { PageHeader } from "@/components/page-header";
import { Screen } from "@/components/screen";
import { Text } from "@/components/text";
import { useLanguage } from "@/i18n/use-language";
import { personRow } from "@/schedule/people";
import { usePeople } from "@/schedule/use-people";
import { space } from "@/theme/tokens";
import { useTheme } from "@/theme/use-theme";

// The studio's people with their roles, for owners and coaches. A tap opens that person's timeline.
export default function PeopleScreen() {
  const { colors } = useTheme();
  const insets = useSafeAreaInsets();
  const router = useRouter();
  const { t } = useLanguage();
  const people = usePeople();

  return (
    <Screen>
      <PageHeader title={t("people.title")} backLabel={t("people.back")} />
      {people.status === "loading" && <ActivityIndicator style={styles.center} color={colors.textMuted} />}
      {people.status === "error" && (
        <View style={styles.center}>
          <Text color="danger" accessibilityRole="alert">
            {t("people.loadError")}
          </Text>
          <Button variant="link" title={t("common.tryAgain")} onPress={people.retry} />
        </View>
      )}
      {people.status === "ready" && (
        <ScrollView contentContainerStyle={[styles.list, { paddingBottom: insets.bottom + space.xl }]}>
          <ListGroup>
            {people.people.map((m) => (
              <ListRow
                key={m.user_id}
                {...personRow(t, m)}
                onPress={
                  m.participant_id
                    ? () => router.push({ pathname: "/timeline/[id]", params: { id: m.participant_id!, name: m.name } })
                    : undefined
                }
              />
            ))}
          </ListGroup>
        </ScrollView>
      )}
    </Screen>
  );
}

const styles = StyleSheet.create({
  center: { flex: 1, alignItems: "center", justifyContent: "center", gap: space.sm },
  list: { padding: space.xl, gap: space.lg },
});
