import { useRouter } from "expo-router";
import { useEffect, useMemo, useRef } from "react";
import { StyleSheet, View } from "react-native";

import { useSession, type Studio } from "@/auth/session";
import { Button } from "@/components/button";
import { CoachNoteCard, NextClassCard } from "@/components/home-cards";
import { HomeSection } from "@/components/home-section";
import { NeedsAnswerCard } from "@/components/needs-answer-card";
import { Text } from "@/components/text";
import { useT } from "@/i18n/use-language";
import { latestCoachNote, nextClasses } from "@/schedule/home";
import { needsAnswer } from "@/schedule/needs-answer";
import { formatDay, formatTime, startOfDay } from "@/schedule/time";
import { useTimeline } from "@/schedule/use-timeline";
import type { ScheduledSession, useSchedule } from "@/schedule/use-schedule";
import { space } from "@/theme/tokens";

type Props = {
  schedule: ReturnType<typeof useSchedule>;
  now: number;
  refreshTick: number; // goes up when the page is pulled down, so the notes load again too
  showNothing: boolean; // say so when there is nothing at all (the member's Home; not under a coach's)
};

// The sections about the person's own classes as a participant: what needs their answer, what is
// coming, and the latest word from a coach. The member's whole Home, and the lower layer of a coach's.
export function MemberSections({ schedule, now, refreshTick, showNothing }: Props) {
  const studio = useSession().studio as Studio;
  const t = useT();
  const router = useRouter();
  const zone = studio.timezone;
  const timeline = useTimeline(studio.participantId as string);

  const first = useRef(true);
  useEffect(() => {
    if (first.current) first.current = false;
    else timeline.refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [refreshTick]);

  const answer = useMemo(() => needsAnswer(schedule.sessions, now), [schedule.sessions, now]);
  const next = useMemo(() => nextClasses(schedule.sessions, now), [schedule.sessions, now]);
  const coachNote = useMemo(
    () => (timeline.status === "ready" ? latestCoachNote(timeline.items, now) : null),
    [timeline, now],
  );

  const open = (id: string) => router.push({ pathname: "/session/[id]", params: { id } });
  const nameOf = (s: ScheduledSession) => schedule.classTypeNames[s.class_type_id] ?? t("schedule.classFallback");
  const dayOf = (at: number) => formatDay(startOfDay(at, zone), now, zone, t);
  const tagOf = (rsvp: string | null) => (rsvp === "waitlist" ? t("home.waiting") : t(rsvp === "maybe" ? "rsvp.maybe" : "rsvp.going"));
  const nothing = schedule.status === "ready" && answer.shown.length === 0 && next.length === 0 && !coachNote;

  return (
    <View style={styles.sections}>
      {answer.shown.length > 0 && (
        <HomeSection title={t("schedule.needsAnswer")}>
          <NeedsAnswerCard sessions={answer.shown} more={answer.more} nameOf={nameOf} timeZone={zone} now={now} onOpen={open} />
        </HomeSection>
      )}
      {next.length > 0 && (
        <HomeSection title={t("home.nextClasses")}>
          {next.map((s) => {
            const at = Date.parse(s.starts_at);
            return (
              <NextClassCard
                key={s.id}
                time={formatTime(at, zone, t.locale)}
                title={nameOf(s)}
                day={dayOf(at)}
                tag={tagOf(s.my_rsvp)}
                label={t("schedule.needsAnswerLabel", { title: nameOf(s) })}
                onPress={() => open(s.id)}
              />
            );
          })}
        </HomeSection>
      )}
      {coachNote && (
        <HomeSection title={t("home.fromCoaches")} aside={<Button variant="link" title={t("home.all")} onPress={() => router.navigate("/timeline")} />}>
          <CoachNoteCard
            when={t.join([coachNote.entry.class_type_name, dayOf(Date.parse(coachNote.entry.starts_at))])}
            tag={t("home.noteTag")}
            body={coachNote.note.body}
            label={coachNote.entry.class_type_name}
            onPress={() => router.push({ pathname: "/session/summary/[id]", params: { id: coachNote.entry.session_id } })}
          />
        </HomeSection>
      )}
      {showNothing && nothing && <Text color="textMuted">{t("home.nothing")}</Text>}
    </View>
  );
}

const styles = StyleSheet.create({
  sections: { gap: space.md },
});
