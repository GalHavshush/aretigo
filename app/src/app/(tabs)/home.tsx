import { useState } from "react";
import { ActivityIndicator, RefreshControl, ScrollView, StyleSheet, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { useSession, type Studio } from "@/auth/session";
import { Button } from "@/components/button";
import { CoachToday } from "@/components/coach-today";
import { HomeHeader } from "@/components/home-header";
import { MemberSections } from "@/components/member-sections";
import { Screen } from "@/components/screen";
import { TAB_BAR_SPACE } from "@/components/tab-bar";
import { Text } from "@/components/text";
import { useT } from "@/i18n/use-language";
import { useNow } from "@/schedule/use-now";
import { useSchedule } from "@/schedule/use-schedule";
import { useWeekStart } from "@/schedule/use-week-start";
import { space } from "@/theme/tokens";
import { useTheme } from "@/theme/use-theme";

// The member's first page: what needs an answer, what is coming and the latest word from a coach.
function MemberHome() {
  const studio = useSession().studio as Studio;
  const { colors } = useTheme();
  const t = useT();
  const insets = useSafeAreaInsets();
  const { firstDay } = useWeekStart();
  const schedule = useSchedule(studio.timezone, firstDay);
  const now = useNow(60_000);
  const [refreshTick, setRefreshTick] = useState(0);

  return (
    <Screen>
      <HomeHeader />
      <ScrollView
        contentContainerStyle={[styles.body, { paddingBottom: insets.bottom + space.xl + TAB_BAR_SPACE }]}
        refreshControl={
          <RefreshControl
            refreshing={schedule.busy === "refresh"}
            onRefresh={() => {
              schedule.refresh();
              setRefreshTick((n) => n + 1);
            }}
          />
        }
      >
        {schedule.status === "loading" && <ActivityIndicator color={colors.textMuted} />}
        {schedule.status === "error" && (
          <View style={styles.center}>
            <Text color="danger" accessibilityRole="alert">
              {t("schedule.loadError")}
            </Text>
            <Button variant="link" title={t("common.tryAgain")} onPress={schedule.refresh} />
          </View>
        )}
        <MemberSections schedule={schedule} now={now} refreshTick={refreshTick} showNothing />
      </ScrollView>
    </Screen>
  );
}

const styles = StyleSheet.create({
  body: { padding: space.xl, paddingTop: space.md, gap: space.xl },
  center: { alignItems: "center", gap: space.sm },
});

// Home is set by the role: a member's answers and notes, a coach's day.
export default function Home() {
  const { studio } = useSession();
  return studio?.role === "member" ? <MemberHome /> : <CoachToday />;
}
