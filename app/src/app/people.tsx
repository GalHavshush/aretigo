import { useRouter } from "expo-router";
import { useState } from "react";
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { useSession } from "@/auth/session";
import { Button } from "@/components/button";
import { InviteSheet } from "@/components/invite-sheet";
import { ListGroup, ListRow } from "@/components/list-group";
import { PageHeader } from "@/components/page-header";
import { PersonSheet } from "@/components/person-sheet";
import { Screen } from "@/components/screen";
import { Text } from "@/components/text";
import { TextField } from "@/components/text-field";
import { useLanguage } from "@/i18n/use-language";
import { personRow, SEARCH_FROM, searchPeople, type Member } from "@/schedule/people";
import { sendInvite } from "@/schedule/use-invite";
import { useGroups } from "@/schedule/use-groups";
import { usePeople } from "@/schedule/use-people";
import { space } from "@/theme/tokens";
import { useTheme } from "@/theme/use-theme";

// The studio's people with their roles, for owners and coaches. A tap opens that person's timeline; for an
// owner it opens a sheet to change the role or remove the person.
export default function PeopleScreen() {
  const { colors } = useTheme();
  const insets = useSafeAreaInsets();
  const router = useRouter();
  const { t } = useLanguage();
  const people = usePeople();
  const { studio, user } = useSession();
  const groups = useGroups();
  const isOwner = studio?.role === "owner";
  const [inviting, setInviting] = useState(false);
  const [sentTo, setSentTo] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState<Member | null>(null);

  const shown = people.status === "ready" ? searchPeople(people.people, query) : [];
  const timeline = (m: Member) =>
    m.participant_id ? () => router.push({ pathname: "/timeline/[id]", params: { id: m.participant_id!, name: m.name } }) : undefined;

  return (
    <Screen>
      <PageHeader
        title={t("people.title")}
        backLabel={t("people.back")}
        action={
          isOwner && groups.status === "ready" ? (
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={t("people.invite")}
              onPress={() => setInviting(true)}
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
          {people.people.length >= SEARCH_FROM && (
            <TextField
              label={t("people.search")}
              value={query}
              onChangeText={setQuery}
              autoCapitalize="none"
              autoCorrect={false}
              clearButtonMode="while-editing"
            />
          )}
          {shown.length === 0 && <Text color="textMuted">{t("people.noMatch")}</Text>}
          <ListGroup>
            {shown.map((m) => (
              <ListRow
                key={m.user_id}
                {...personRow(t, m)}
                onPress={isOwner ? () => setOpen(m) : timeline(m)}
              />
            ))}
          </ListGroup>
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
