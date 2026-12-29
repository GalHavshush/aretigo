import { useRouter } from "expo-router";
import { useState } from "react";
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { useSession } from "@/auth/session";
import { Button } from "@/components/button";
import { AddWalkInSheet } from "@/components/add-walk-in-sheet";
import { ChoiceSheet } from "@/components/choice-sheet";
import { InviteSheet } from "@/components/invite-sheet";
import { ListGroup, ListRow } from "@/components/list-group";
import { PageHeader } from "@/components/page-header";
import { PersonSheet } from "@/components/person-sheet";
import { Screen } from "@/components/screen";
import { WalkInSheet } from "@/components/walk-in-sheet";
import { Text } from "@/components/text";
import { TextField } from "@/components/text-field";
import { useLanguage } from "@/i18n/use-language";
import { personRow, SEARCH_FROM, searchPeople, visitNote, type Member } from "@/schedule/people";
import { sendInvite } from "@/schedule/use-invite";
import { useGroups } from "@/schedule/use-groups";
import { usePeople } from "@/schedule/use-people";
import { useWalkIns } from "@/schedule/use-walk-ins";
import { walkInRow, type WalkIn } from "@/schedule/walk-ins";
import { space } from "@/theme/tokens";
import { useTheme } from "@/theme/use-theme";

// The studio's people with their roles, groups and last visits, for owners and coaches, and below them the
// walk-ins (people without an account). A tap opens that person's timeline; for an owner it opens a sheet
// (change the role or remove someone; for a walk-in, fill in the email and invite them). The "+" invites by
// email (owners) or adds a walk-in (owners and coaches).
export default function PeopleScreen() {
  const { colors } = useTheme();
  const insets = useSafeAreaInsets();
  const router = useRouter();
  const { t } = useLanguage();
  const people = usePeople();
  const { studio, user } = useSession();
  const groups = useGroups();
  const walkIns = useWalkIns();
  const isOwner = studio?.role === "owner";
  const [choosing, setChoosing] = useState(false);
  const [inviting, setInviting] = useState(false);
  const [addingWalkIn, setAddingWalkIn] = useState(false);
  const [openWalkIn, setOpenWalkIn] = useState<WalkIn | null>(null);
  const [sentTo, setSentTo] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState<Member | null>(null);
  const [openedAt] = useState(Date.now); // only to tell this year from earlier ones

  const shown = people.status === "ready" ? searchPeople(people.people, query) : [];
  const shownWalkIns = searchPeople(walkIns.walkIns, query);
  const note = (p: Member | WalkIn) =>
    visitNote(t, p, groups.status === "ready" ? groups.groups : [], openedAt, studio?.timezone ?? "UTC");
  const openTimeline = (id: string, name: string) => () => router.push({ pathname: "/timeline/[id]", params: { id, name } });
  const timeline = (m: Member) => (m.participant_id ? openTimeline(m.participant_id, m.name) : undefined);

  return (
    <Screen>
      <PageHeader
        title={t("people.title")}
        backLabel={t("people.back")}
        action={
          groups.status === "ready" ? (
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={t(isOwner ? "people.add" : "people.addWalkIn")}
              onPress={() => (isOwner ? setChoosing(true) : setAddingWalkIn(true))}
              style={[styles.plus, { backgroundColor: colors.accent }]}
            >
              <Text variant="title" color="onAccent">
                +
              </Text>
            </Pressable>
          ) : undefined
        }
      />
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
          {sentTo && <Text color="textMuted" accessibilityRole="alert">{t("invite.sent", { email: sentTo })}</Text>}
          {people.people.length + walkIns.walkIns.length >= SEARCH_FROM && (
            <TextField
              label={t("people.search")}
              value={query}
              onChangeText={setQuery}
              autoCapitalize="none"
              autoCorrect={false}
              clearButtonMode="while-editing"
            />
          )}
          {shown.length === 0 && shownWalkIns.length === 0 && <Text color="textMuted">{t("people.noMatch")}</Text>}
          {shown.length > 0 && (
            <ListGroup>
              {shown.map((m) => (
                <ListRow
                  key={m.user_id}
                  {...personRow(t, m)}
                  note={note(m)}
                  onPress={isOwner ? () => setOpen(m) : timeline(m)}
                />
              ))}
            </ListGroup>
          )}
          {shownWalkIns.length > 0 && (
            <ListGroup title={t("people.walkIns")}>
              {shownWalkIns.map((w) => (
                <ListRow
                  key={w.id}
                  {...walkInRow(t, w)}
                  note={note(w)}
                  onPress={isOwner ? () => setOpenWalkIn(w) : openTimeline(w.id, w.name)}
                />
              ))}
            </ListGroup>
          )}
        </ScrollView>
      )}
      {open && (
        <PersonSheet
          member={open}
          isMe={open.user_id === user?.id}
          onRole={(role) => people.changeRole(open.user_id, role)}
          onRemove={() => people.remove(open.user_id)}
          onTimeline={() => {
            const go = timeline(open);
            setOpen(null);
            go?.();
          }}
          onClose={() => setOpen(null)}
        />
      )}
      {choosing && (
        <ChoiceSheet
          title={t("people.add")}
          options={[
            { value: "invite", label: t("people.addInvite") },
            { value: "walkIn", label: t("people.addWalkIn") },
          ]}
          onPick={(v) => (v === "invite" ? setInviting(true) : setAddingWalkIn(true))}
          onClose={() => setChoosing(false)}
        />
      )}
      {addingWalkIn && groups.status === "ready" && (
        <AddWalkInSheet groups={groups.groups} onAdd={walkIns.add} onClose={() => setAddingWalkIn(false)} />
      )}
      {openWalkIn && (
        <WalkInSheet
          walkIn={openWalkIn}
          onInvite={(email) => walkIns.invite(openWalkIn, email)}
          onSent={(email) => {
            setSentTo(email);
            setOpenWalkIn(null);
          }}
          onTimeline={() => {
            const go = openTimeline(openWalkIn.id, openWalkIn.name);
            setOpenWalkIn(null);
            go();
          }}
          onClose={() => setOpenWalkIn(null)}
        />
      )}
      {inviting && groups.status === "ready" && (
        <InviteSheet
          groups={groups.groups}
          onSend={sendInvite}
          onSent={(email) => {
            setSentTo(email);
            setInviting(false);
          }}
          onClose={() => setInviting(false)}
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
