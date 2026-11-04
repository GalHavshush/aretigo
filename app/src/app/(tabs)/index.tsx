import { useRouter } from "expo-router";
import { useMemo, useState } from "react";
import { ActivityIndicator, FlatList, Pressable, RefreshControl, StyleSheet, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { Button } from "@/components/button";
import { GroupFilter } from "@/components/group-filter";
import { PageHeader } from "@/components/page-header";
import { Row } from "@/components/row";
import { Screen } from "@/components/screen";
import { TAB_BAR_SPACE } from "@/components/tab-bar";
import { TodayCard, TodayRow } from "@/components/today-card";
import { WeekStrip } from "@/components/week-strip";
import { StudioBadge } from "@/components/studio-badge";
import { Text } from "@/components/text";
import { isStaff } from "@/auth/role";
import { useSession, type Studio } from "@/auth/session";
import { useT } from "@/i18n/use-language";
import type { Translator } from "@/i18n/translate";
import { forGroup } from "@/schedule/groups";
import { useSchedule, type ScheduledSession } from "@/schedule/use-schedule";
import { addDays, dayKey, formatDay, formatTime, startOfDay, startOfWeek } from "@/schedule/time";
import { useNow } from "@/schedule/use-now";
import { useWeekStart } from "@/schedule/use-week-start";
import { dayDate, todayStates, weekDays, weekRange, weekTitle } from "@/schedule/week";
import { space } from "@/theme/tokens";
import { useTheme } from "@/theme/use-theme";

type Day = { key: string; title: string; data: ScheduledSession[] };

// Sessions are already in time order, so a day is a run of neighbours with the same local date.
function groupByDay(sessions: ScheduledSession[], timeZone: string, t: Translator): Day[] {
  const now = Date.now();
  const days: Day[] = [];
  for (const s of sessions) {
    const at = Date.parse(s.starts_at);
    const key = dayKey(at, timeZone);
    const last = days[days.length - 1];
    if (last?.key === key) last.data.push(s);
    else days.push({ key, title: formatDay(startOfDay(at, timeZone), now, timeZone, t), data: [s] });
  }
  return days;
}

// Today is always on the screen, even with no classes, so the page keeps its focus.
function withToday(days: Day[], now: number, timeZone: string, t: Translator): Day[] {
  const key = dayKey(now, timeZone);
  if (days.some((d) => d.key === key)) return days;
  const today = { key, title: formatDay(startOfDay(now, timeZone), now, timeZone, t), data: [] };
  const at = days.findIndex((d) => d.key > key);
  return at === -1 ? [...days, today] : [...days.slice(0, at), today, ...days.slice(at)];
}

export default function Schedule() {
  // The guard in the layout only shows this screen when a studio is chosen.
  const studio = useSession().studio as Studio;
  const { colors } = useTheme();
  const t = useT();
  const insets = useSafeAreaInsets();
  const router = useRouter();
  const { firstDay } = useWeekStart();
  const schedule = useSchedule(studio.timezone, firstDay);
  const now = useNow(60_000); // "done" and "next" move on by themselves
  const zone = studio.timezone;
  const todayKey = dayKey(now, zone);
  // Any instant of the shown week will do for the strip: its first day.
  const shown = addDays(startOfWeek(now, zone, firstDay), schedule.offset * 7, zone);
  const [showPast, setShowPast] = useState(false);
  // Staff can look at one group's week; a member's list is already limited by the API. With a single group
  // there is nothing to choose between.
  const [group, setGroup] = useState<string | null>(null);
  const canFilter = isStaff(studio.role) && schedule.groups.length > 1;
  const sessions = useMemo(
    () => (canFilter ? forGroup(schedule.sessions, schedule.classTypeGroupIds, group) : schedule.sessions),
    [canFilter, schedule.sessions, schedule.classTypeGroupIds, group],
  );
  // The days before today in the week we are in fold into one line above Today; other weeks show every day.
  const { days, pastCount } = useMemo(() => {
    const grouped = groupByDay(sessions, zone, t);
    if (schedule.offset !== 0) return { days: grouped, pastCount: 0 };
    const all = withToday(grouped, now, zone, t);
    const past = all.filter((d) => d.key < todayKey).length;
    return { days: showPast ? all : all.filter((d) => d.key >= todayKey), pastCount: past };
  }, [sessions, schedule.offset, zone, t, now, todayKey, showPast]);
  const strip = useMemo(() => {
    const withClasses = new Set(sessions.map((s) => dayKey(Date.parse(s.starts_at), zone)));
    return weekDays(shown, zone, t.locale, firstDay).map((d) => ({
      key: d.key,
      letter: d.letter,
      number: d.number,
      label: d.label,
      today: d.key === todayKey,
      past: d.key < todayKey,
      hasClasses: withClasses.has(d.key),
    }));
  }, [sessions, shown, zone, t.locale, todayKey, firstDay]);

  const open = (id: string) => router.push({ pathname: "/session/[id]", params: { id } });
  const nameOf = (s: ScheduledSession) => schedule.classTypeNames[s.class_type_id] ?? t("schedule.classFallback");
  const colourOf = (s: ScheduledSession) => schedule.classTypeColours[s.class_type_id] ?? "orange";
  const timeOf = (s: ScheduledSession) => formatTime(Date.parse(s.starts_at), zone, t.locale);

  function renderDay(day: Day) {
    if (day.key === todayKey) {
      const states = todayStates(day.data, now);
      return (
        <TodayCard title={day.title} date={dayDate(now, zone, t.locale)}>
          {day.data.length === 0 && (
            <Text color="textMuted" style={styles.nothing}>
              {t("schedule.nothingToday")}
            </Text>
          )}
          {day.data.map((s) => (
            <TodayRow
              key={s.id}
              time={timeOf(s)}
              title={nameOf(s)}
              colour={colourOf(s)}
              state={states.get(s.id)}
              groups={schedule.classTypeGroups[s.class_type_id]}
              cancelled={s.status === "cancelled"}
              onPress={() => open(s.id)}
            />
          ))}
        </TodayCard>
      );
    }
    return (
      <View style={day.key < todayKey && styles.past}>
        <Text variant="eyebrow" style={styles.day}>
          {day.title}
        </Text>
        <View style={styles.gap}>
          {day.data.map((s) => (
            <Row
              key={s.id}
              time={timeOf(s)}
              title={nameOf(s)}
              colour={colourOf(s)}
              groups={schedule.classTypeGroups[s.class_type_id]}
              cancelled={s.status === "cancelled"}
              onPress={() => open(s.id)}
            />
          ))}
        </View>
      </View>
    );
  }

  return (
    <Screen>
      <PageHeader
        title={t("tabs.schedule")}
        tag={<StudioBadge />}
        action={
          isStaff(studio.role) ? (
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={t("schedule.newClass")}
              onPress={() => router.push("/session/new")}
              style={[styles.add, { backgroundColor: colors.accent }]}
            >
              <Text variant="title" style={[styles.plus, { color: colors.onAccent }]}>
                +
              </Text>
            </Pressable>
          ) : undefined
        }
      />

      {schedule.status === "loading" && <ActivityIndicator style={styles.center} color={colors.textMuted} />}
      {schedule.status === "error" && (
        <View style={styles.center}>
          <Text color="danger" accessibilityRole="alert">
            {t("schedule.loadError")}
          </Text>
          <Button variant="link" title={t("common.tryAgain")} onPress={schedule.refresh} />
        </View>
      )}
      {schedule.status === "ready" && (
        <FlatList
          data={days}
          keyExtractor={(d) => d.key}
          contentContainerStyle={{
            paddingHorizontal: space.xl,
            paddingTop: space.lg,
            paddingBottom: insets.bottom + space.xl + TAB_BAR_SPACE,
          }}
          ItemSeparatorComponent={() => <View style={styles.between} />}
          refreshControl={
            <RefreshControl refreshing={schedule.busy === "refresh"} onRefresh={() => {
                  setShowPast(false);
                  schedule.refresh();
                }} />
          }
          ListHeaderComponent={
            <View style={styles.header}>
              <WeekStrip title={weekTitle(schedule.offset, t)} range={weekRange(shown, zone, t.locale, firstDay)} days={strip} />
              <View style={styles.weekButtons}>
                <Button variant="outline" title={t("schedule.previousWeek")} disabled={schedule.busy === "week"} onPress={schedule.previousWeek} />
                <Text variant="caption" color="textMuted" style={styles.hint}>
                  {schedule.offset !== 0 ? t("schedule.backToThisWeek") : ""}
                </Text>
                <Button variant="outline" title={t("schedule.followingWeek")} disabled={schedule.busy === "week"} onPress={schedule.nextWeek} />
              </View>
              {canFilter && <GroupFilter groups={schedule.groups} selected={group} onSelect={setGroup} />}
              {schedule.error && (
                <Text color="danger" accessibilityRole="alert">
                  {t("schedule.loadMoreError")}
                </Text>
              )}
              {pastCount > 0 && (
                <Button
                  variant="link"
                  title={showPast ? t("schedule.hideEarlier") : `${t.count("schedule.earlierDays", pastCount)} \u203a`}
                  onPress={() => setShowPast(!showPast)}
                />
              )}
              {days.length === 0 && (
                <Text color="textMuted" style={styles.empty}>
                  {t("schedule.nothingThisWeek")}
                </Text>
              )}
            </View>
          }
          renderItem={({ item }) => renderDay(item)}
        />
      )}
    </Screen>
  );
}

const styles = StyleSheet.create({
  add: { width: 44, height: 44, borderRadius: 22, alignItems: "center", justifyContent: "center" },
  plus: { fontSize: 28, lineHeight: 32 },
  center: { flex: 1, alignItems: "center", justifyContent: "center", gap: space.sm },
  header: { gap: space.lg, paddingBottom: space.sm },
  between: { height: space.sm },
  gap: { gap: space.sm },
  weekButtons: { flexDirection: "row", alignItems: "center", gap: space.sm },
  empty: { textAlign: "center" },
  hint: { flex: 1, textAlign: "center" },
  nothing: { paddingHorizontal: space.xs, paddingBottom: space.lg },
  past: { opacity: 0.6 },
  day: { paddingTop: space.lg, paddingBottom: space.sm },
});
