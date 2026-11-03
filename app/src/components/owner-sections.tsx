import { useRouter } from "expo-router";
import { useEffect, useMemo, useRef } from "react";
import { StyleSheet, View } from "react-native";

import { useSession, type Studio } from "@/auth/session";
import { Button } from "@/components/button";
import { NextClassCard } from "@/components/home-cards";
import { HomeSection } from "@/components/home-section";
import { Pill } from "@/components/pill";
import { ReportsToWrite } from "@/components/reports-to-write";
import { Text } from "@/components/text";
import { Tile } from "@/components/tile";
import { useT } from "@/i18n/use-language";
import { attendanceByClass, attendanceGlance, coachAttendance, needsAttention, perCoach, studioToday, weekGlance } from "@/schedule/owner-home";
import { REPORTS_ON_TODAY } from "@/schedule/coach-today";
import { addDays, formatDay, formatTime, startOfDay, startOfWeek } from "@/schedule/time";
import { useAttendanceCounts } from "@/schedule/use-attendance-counts";
import { useStaff } from "@/schedule/use-staff";
import type { ScheduledSession, useSchedule } from "@/schedule/use-schedule";
import { useWeekStart } from "@/schedule/use-week-start";
import { space } from "@/theme/tokens";

type Props = { schedule: ReturnType<typeof useSchedule>; now: number; refreshTick: number };

// The owner's layer of Home: the whole studio today, what needs attention, the week in numbers, the
// coaches and the reports to write. All of it comes from the week's sessions; nothing new from the API.
export function OwnerSections({ schedule, now, refreshTick }: Props) {
  const studio = useSession().studio as Studio;
  const t = useT();
  const router = useRouter();
  const zone = studio.timezone;
  const { firstDay } = useWeekStart();
  const staff = useStaff(true);
  const { sessions } = schedule;
  const weekStart = startOfWeek(now, zone, firstDay);
  const { counts: plans, refresh } = useAttendanceCounts(weekStart, addDays(weekStart, 7, zone));
  const first = useRef(true);
  useEffect(() => {
    if (first.current) first.current = false;
    else refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [refreshTick]);

  const today = useMemo(() => studioToday(sessions, now, zone), [sessions, now, zone]);
  const attention = useMemo(() => needsAttention(sessions, plans, now), [sessions, plans, now]);
  const week = useMemo(() => weekGlance(sessions, plans, weekStart, zone), [sessions, plans, weekStart, zone]);
  const coaches = useMemo(() => perCoach(sessions, plans), [sessions, plans]);
  const attended = useMemo(() => attendanceGlance(sessions, plans, now), [sessions, plans, now]);
  const byClass = useMemo(() => attendanceByClass(sessions, plans, now), [sessions, plans, now]);
  const byCoach = useMemo(() => coachAttendance(sessions, plans, now), [sessions, plans, now]);

  const open = (id: string) => router.push({ pathname: "/session/[id]", params: { id } });
  const nameOf = (s: ScheduledSession) => schedule.classTypeNames[s.class_type_id] ?? t("schedule.classFallback");
  const timeOf = (s: ScheduledSession) => formatTime(Date.parse(s.starts_at), zone, t.locale);
  const coachName = (id: string) => staff.find((p) => p.id === id)?.name ?? "";
  const goingLine = (s: ScheduledSession) => {
    const going = plans[s.id]?.going ?? 0;
    return s.capacity === null ? t("coach.goingOnly", { going }) : t("coach.goingOf", { going, capacity: s.capacity });
  };
  const weekday = (dayStart: number) =>
    new Intl.DateTimeFormat(t.locale, { timeZone: zone, weekday: "short" }).format(new Date(dayStart));

  if (schedule.status !== "ready") return null;
  return (
    <>
      <HomeSection title={t("owner.today")}>
        {today.length === 0 && <Text color="textMuted">{t("owner.nothingToday")}</Text>}
        {today.map((s) => (
          <NextClassCard
            key={s.id}
            time={timeOf(s)}
            title={nameOf(s)}
            day={[coachName(s.coach_id), goingLine(s)].filter(Boolean).join(" · ")}
            label={t("coach.rowLabel", { title: nameOf(s), time: timeOf(s) })}
            onPress={() => open(s.id)}
          />
        ))}
      </HomeSection>

      <HomeSection title={t("owner.attention")}>
        {attention.length === 0 && <Text color="textMuted">{t("owner.allFine")}</Text>}
        {attention.map(({ session: s, kind }) => (
          <NextClassCard
            key={s.id}
            time={timeOf(s)}
            title={nameOf(s)}
            day={`${formatDay(startOfDay(Date.parse(s.starts_at), zone), now, zone, t)} · ${goingLine(s)}`}
            tag={kind === "full" ? t("owner.full") : t("owner.few")}
            label={t("coach.rowLabel", { title: nameOf(s), time: timeOf(s) })}
            onPress={() => open(s.id)}
          />
        ))}
      </HomeSection>

      <HomeSection title={t("owner.week")}>
        <View style={styles.row}>
          <Tile figure label={t("owner.classes")} value={String(week.classes)} />
          <Tile figure label={t("owner.going")} value={String(week.seatsTaken)} />
          <Tile figure label={t("owner.cancelled")} value={String(week.cancelled)} />
        </View>
        <View style={[styles.row, styles.days]}>
          {week.days.map((d) => (
            <View key={d.dayStart} style={styles.day} accessible accessibilityLabel={`${weekday(d.dayStart)}: ${d.classes}`}>
              <Text variant="figure">{d.classes}</Text>
              <Text variant="label" color="textMuted">
                {weekday(d.dayStart)}
              </Text>
            </View>
          ))}
        </View>
      </HomeSection>

      <HomeSection
        title={t("owner.attendance")}
        aside={attended.rate === null ? undefined : <Text variant="label">{t("owner.rate", { rate: attended.rate })}</Text>}
      >
        <View style={styles.row}>
          <Tile figure label={t("coach.came")} value={String(attended.came)} />
          <Tile figure label={t("coach.didntShow")} value={String(attended.didntShow)} />
          <Tile figure label={t("coach.notMarked")} value={String(attended.notMarked)} />
        </View>
        {byClass.length === 0 && <Text color="textMuted">{t("owner.noneMarked")}</Text>}
        {byClass.map((r) => (
          <NextClassCard
            key={r.session.id}
            time={timeOf(r.session)}
            title={nameOf(r.session)}
            day={`${formatDay(startOfDay(Date.parse(r.session.starts_at), zone), now, zone, t)} · ${t("owner.classAttendance", { came: r.came, didntShow: r.didntShow, notMarked: r.notMarked })}`}
            tag={r.rate === null ? undefined : `${r.rate}%`}
            label={t("coach.rowLabel", { title: nameOf(r.session), time: timeOf(r.session) })}
            onPress={() => open(r.session.id)}
          />
        ))}
      </HomeSection>

      <HomeSection title={t("owner.coaches")}>
        {coaches.length === 0 && <Text color="textMuted">{t("owner.noCoaches")}</Text>}
        {coaches.map((c) => (
          <Tile key={c.coachId} label={coachName(c.coachId) || t("owner.coachFallback")} value={[
              t.count("owner.classCount", c.classes),
              t("coach.goingOnly", { going: c.going }),
              byCoach.get(c.coachId)?.rate != null && t("owner.coachAttendance", { rate: byCoach.get(c.coachId)!.rate!, didntShow: byCoach.get(c.coachId)!.didntShow }),
            ]
              .filter(Boolean)
              .join(" · ")}
          />
        ))}
      </HomeSection>

      <HomeSection
        title={t("reports.title")}
        aside={<Button variant="link" title={t("reports.all")} onPress={() => router.navigate("/reports")} />}
      >
        <ReportsToWrite limit={REPORTS_ON_TODAY} />
      </HomeSection>
    </>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: "row", gap: space.sm },
  days: { marginTop: space.md },
  day: { flex: 1, alignItems: "center" },
});
