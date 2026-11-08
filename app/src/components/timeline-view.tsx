import { useState } from "react";
import { ActivityIndicator, FlatList, StyleSheet, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { useSession } from "@/auth/session";
import { Button } from "@/components/button";
import { ChoiceSheet } from "@/components/choice-sheet";
import { ListGroup, ListRow } from "@/components/list-group";
import { NotesCard } from "@/components/notes-card";
import { PageHeader } from "@/components/page-header";
import { Screen } from "@/components/screen";
import { Text } from "@/components/text";
import { TimelineCard } from "@/components/timeline-card";
import { useT } from "@/i18n/use-language";
import { groupMessage, groupName, type GroupOutcome } from "@/schedule/groups";
import { useGroups } from "@/schedule/use-groups";
import { useTimeline } from "@/schedule/use-timeline";
import { space } from "@/theme/tokens";
import { useTheme } from "@/theme/use-theme";

// Someone else's classes, newest first, as full cards; staff open it above the tabs (a member's own
// classes are the "My classes" tab). The id alone decides what loads.
export function TimelineView({ id, name }: { id: string; name?: string }) {
  const { studio } = useSession();
  const { colors } = useTheme();
  const insets = useSafeAreaInsets();
  const t = useT();
  const timeline = useTimeline(id);
  const groups = useGroups();
  const [picking, setPicking] = useState(false);
  const [refused, setRefused] = useState<GroupOutcome | null>(null);
  const groupList = groups.status === "ready" ? groups.groups : [];
  const current = timeline.person ? groupName(groupList, timeline.person.group_id) : null;
  const owner = studio?.role === "owner";

  async function move(groupId: string) {
    const outcome = await timeline.setGroup(groupId);
    setRefused(outcome === "ok" ? null : outcome);
  }
  // ponytail: read once when the screen opens; "upcoming" and "no record" are judged against it.
  const [now] = useState(Date.now);
  const zone = studio?.timezone ?? "UTC";

  return (
    <Screen>
      <PageHeader title={t("timeline.title")} subtitle={name} backLabel={t("timeline.back")} />
      <FlatList
        data={timeline.status === "ready" ? timeline.items : []}
        keyExtractor={(e) => e.session_id}
        contentContainerStyle={{ padding: space.xl, paddingBottom: insets.bottom + space.xl }}
        ItemSeparatorComponent={() => <View style={styles.gap} />}
        ListHeaderComponent={
          timeline.person ? (
            <View>
              {current && (
                <View style={styles.group}>
                  <ListGroup>
                    <ListRow label={t("timeline.group")} value={current} onPress={owner ? () => setPicking(true) : undefined} />
                  </ListGroup>
                  {refused && (
                    <Text color="danger" accessibilityRole="alert">
                      {groupMessage(t, refused)}
                    </Text>
                  )}
                </View>
              )}
              <NotesCard participantId={id} name={timeline.person.name} timeZone={zone} now={now} />
            </View>
          ) : undefined
        }
        renderItem={({ item }) => <TimelineCard entry={item} timeZone={zone} now={now} />}
        ListEmptyComponent={
          timeline.status === "loading" ? (
            <ActivityIndicator style={styles.empty} color={colors.textMuted} />
          ) : timeline.status === "notFound" ? (
            <Text style={styles.empty}>{t("timeline.notAvailable")}</Text>
          ) : timeline.status === "error" ? (
            <View style={styles.center}>
              <Text color="danger" accessibilityRole="alert">
                {t("timeline.loadError")}
              </Text>
              <Button variant="link" title={t("common.tryAgain")} onPress={timeline.retry} />
            </View>
          ) : (
            <Text color="textMuted" style={styles.empty}>
              {t("timeline.empty")}
            </Text>
          )
        }
        ListFooterComponent={
          timeline.status === "ready" && timeline.next ? (
            <View style={styles.footer}>
              {timeline.more === "failed" && (
                <Text color="danger" accessibilityRole="alert">
                  {t("timeline.moreError")}
                </Text>
              )}
              <Button
                variant="outline"
                title={t("schedule.showEarlier")}
                busy={timeline.more === "busy"}
                onPress={timeline.showMore}
              />
            </View>
          ) : undefined
        }
      />
      {picking && timeline.person && (
        <ChoiceSheet
          title={t("timeline.groupPick")}
          options={groupList.map((g) => ({ value: g.id, label: g.name }))}
          selected={timeline.person.group_id}
          onPick={move}
          onClose={() => setPicking(false)}
        />
      )}
    </Screen>
  );
}

const styles = StyleSheet.create({
  center: { alignItems: "center", gap: space.sm, padding: space.xl },
  gap: { height: space.md },
  group: { gap: space.sm, paddingBottom: space.lg },
  empty: { textAlign: "center", padding: space.xl },
  footer: { alignItems: "center", gap: space.sm, paddingTop: space.lg },
});
