import { useRouter } from "expo-router";
import { useState } from "react";
import { ScrollView, StyleSheet, Switch, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { roleLabel } from "@/auth/role";
import { useSession } from "@/auth/session";
import { openPage, useLegal } from "@/auth/use-legal";
import { ChoiceSheet } from "@/components/choice-sheet";
import { DeleteAccountSheet } from "@/components/delete-account-sheet";
import { leaveMessage } from "@/auth/leave-studio";
import { ListGroup, ListRow } from "@/components/list-group";
import { Logo } from "@/components/logo";
import { PageHeader } from "@/components/page-header";
import { Screen } from "@/components/screen";
import { Segmented } from "@/components/segmented";
import { StudioMark } from "@/components/studio-badge";
import { TAB_BAR_SPACE } from "@/components/tab-bar";
import { Text } from "@/components/text";
import { confirm } from "@/confirm";
import { isRtlNow } from "@/i18n/direction";
import { needsRestart } from "@/i18n/language";
import { LANGUAGES, type Language } from "@/i18n/translate";
import { useLanguage } from "@/i18n/use-language";
import { usePushSwitch } from "@/push/use-push-switch";
import { useGroups } from "@/schedule/use-groups";
import { useSeries } from "@/schedule/use-series";
import { useWeekStart } from "@/schedule/use-week-start";
import { studioCounts } from "@/settings/rows";
import { PREFERENCES } from "@/theme/preference";
import { radius, space } from "@/theme/tokens";
import { usePreference } from "@/theme/use-preference";
import { useTheme } from "@/theme/use-theme";

// Everything about the account and the phone: who and where you are, the studio's lists for an
// owner, how the app looks, the language, and the way out.
export default function Settings() {
  const router = useRouter();
  const { user, studio, leaveStudio, leaveForGood, signOut, deleteAccount } = useSession();
  const { legal } = useLegal();
  const insets = useSafeAreaInsets();
  const { preference, setPreference } = usePreference();
  const { t, language, setLanguage } = useLanguage();
  const { colors } = useTheme();
  const { mondayStart, setMondayStart } = useWeekStart();
  const push = usePushSwitch();
  const [deleting, setDeleting] = useState(false);
  const [picking, setPicking] = useState(false);

  // A language with the other reading direction needs the app to restart (the layout direction is only read at
  // start), so ask first; the choice is saved and the restart happens when the person agrees.
  async function pickLanguage(value: Language) {
    if (!needsRestart(value, isRtlNow())) return setLanguage(value);
    const yes = await confirm({
      title: t("language.restartTitle"),
      message: t("language.restartBody"),
      confirm: t("language.restartConfirm"),
      cancel: t("common.cancel"),
    });
    if (yes) setLanguage(value);
  }
  // Asks first, saying what is kept and what is erased; a refusal is explained in a message of its own.
  async function confirmLeave() {
    const yes = await confirm({
      title: t("leave.title", { studio: studio?.name ?? "" }),
      message: t("leave.body"),
      confirm: t("leave.confirm"),
      cancel: t("common.cancel"),
      danger: true,
    });
    if (!yes) return;
    const message = leaveMessage(t, await leaveForGood());
    if (message) await confirm({ title: t("leave.failed"), message, confirm: t("common.ok") });
  }
  // only offered to people who belong to more than one studio
  const canSwitch = (user?.memberships.length ?? 0) > 1;

  return (
    <Screen>
      <PageHeader title={t("settings.title")} />

      <ScrollView
        contentContainerStyle={[styles.content, { paddingBottom: insets.bottom + space.xl + TAB_BAR_SPACE }]}
        showsVerticalScrollIndicator={false}
      >
        {studio && (
          <View style={[styles.card, { backgroundColor: colors.surface, borderColor: colors.border }]}>
            <StudioMark name={studio.name} size={44} />
            <View style={styles.who}>
              <Text>{user?.name}</Text>
              <Text variant="caption" color="textMuted">
                {t.join([studio.name, roleLabel(t, studio.role)])}
              </Text>
            </View>
            {canSwitch && (
              <Text accessibilityRole="button" variant="label" color="primary" onPress={leaveStudio}>
                {t("settings.switch")}
              </Text>
            )}
          </View>
        )}

        {studio?.role === "owner" && <StudioRows />}
        {studio?.role === "coach" && (
          <ListGroup title={t("settings.studio")}>
            <PeopleRow />
          </ListGroup>
        )}

        <ListGroup title={t("settings.preferences")}>
          <ListRow
            label={t("account.appearance")}
            right={
              <View style={styles.segmented}>
                <Segmented
                  options={PREFERENCES.map((p) => ({ value: p.value, label: t(p.label) }))}
                  value={preference}
                  onChange={setPreference}
                />
              </View>
            }
          />
          <ListRow
            label={t("account.language")}
            value={LANGUAGES.find((l) => l.value === language)?.name}
            onPress={() => setPicking(true)}
          />
          {push.loaded && (
            <ListRow
              label={t("push.settings")}
              note={push.denied ? t("push.deniedNote") : undefined}
              right={
                <Switch
                  accessibilityLabel={t("push.settings")}
                  value={push.on}
                  onValueChange={(v) => void push.toggle(v)}
                  trackColor={{ false: colors.border, true: colors.primary }}
                />
              }
            />
          )}
          <ListRow
            label={t("settings.mondayStart")}
            right={
              <Switch
                accessibilityLabel={t("settings.mondayStart")}
                value={mondayStart}
                onValueChange={setMondayStart}
                trackColor={{ false: colors.border, true: colors.primary }}
              />
            }
          />
        </ListGroup>

        {legal && (
          <ListGroup title={t("legal.title")}>
            <ListRow label={t("legal.terms")} onPress={() => openPage(legal.terms_url)} />
            <ListRow label={t("legal.privacy")} onPress={() => openPage(legal.privacy_url)} />
          </ListGroup>
        )}

        <ListGroup title={t("settings.account")}>
          <ListRow label={t("profile.title")} onPress={() => router.push("/profile")} />
          {studio && <ListRow label={t("leave.link")} danger plain onPress={() => void confirmLeave()} />}
          <ListRow label={t("account.signOut")} plain onPress={signOut} />
          <ListRow label={t("delete.link")} danger plain onPress={() => setDeleting(true)} />
        </ListGroup>

        <View style={styles.powered}>
          <Logo size={24} />
          <Text variant="caption" color="textMuted">
            {t("settings.poweredBy")}
          </Text>
        </View>
        <Text variant="caption" color="textMuted" style={styles.slogan}>
          {t("brand.slogan")}
        </Text>
      </ScrollView>

      {picking && (
        <ChoiceSheet
          title={t("account.language")}
          options={LANGUAGES.map((l) => ({ value: l.value as string, label: l.name }))}
          selected={language}
          onPick={(value) => void pickLanguage(value as Language)}
          onClose={() => setPicking(false)}
        />
      )}
      {deleting && <DeleteAccountSheet onDelete={deleteAccount} onClose={() => setDeleting(false)} />}
    </Screen>
  );
}

// The owner's two lists, with how many each holds. Its own component, so the lists load only for owners.
function PeopleRow() {
  const router = useRouter();
  const { t } = useLanguage();
  return <ListRow label={t("settings.people")} onPress={() => router.push("/people")} />;
}

function StudioRows() {
  const router = useRouter();
  const { studio } = useSession();
  const { t } = useLanguage();
  const list = useSeries();
  const counts = list.status === "ready" ? studioCounts(list.types, list.series) : null;
  const groups = useGroups();
  return (
    <ListGroup title={t("settings.studio")}>
      <ListRow label={t("settings.studioDetails")} value={studio?.name} onPress={() => router.push("/studio")} />
      <PeopleRow />
      <ListRow
        label={t("settings.classTypes")}
        value={counts ? String(counts.types) : ""}
        onPress={() => router.push("/class-types")}
      />
      <ListRow
        label={t("settings.groups")}
        value={groups.status === "ready" ? String(groups.groups.length) : ""}
        onPress={() => router.push("/groups")}
      />
      <ListRow
        label={t("settings.weeklyClasses")}
        value={counts ? String(counts.weekly) : ""}
        onPress={() => router.push("/series")}
      />
    </ListGroup>
  );
}

const styles = StyleSheet.create({
  content: { padding: space.xl, gap: space.lg },
  card: {
    flexDirection: "row",
    alignItems: "center",
    gap: space.md,
    padding: space.lg,
    borderRadius: radius.lg - 4,
    borderWidth: 1,
  },
  who: { flex: 1 },
  segmented: { minWidth: 190 }, // grows when a language needs more room (Hebrew "אוטומטי" wrapped at a fixed 190)
  // the brand line looks the same in every language: logo first on the left, whatever the reading direction
  powered: { direction: "ltr", flexDirection: "row", alignItems: "center", justifyContent: "center", gap: space.sm, marginTop: space.lg },
  slogan: { textAlign: "center" },
});
