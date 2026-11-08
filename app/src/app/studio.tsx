import { useState } from "react";
import { KeyboardAvoidingView, Platform, ScrollView, StyleSheet, Switch, View } from "react-native";

import { useSession } from "@/auth/session";
import { Button } from "@/components/button";
import { ChoiceSheet } from "@/components/choice-sheet";
import { HelpSheet } from "@/components/help-sheet";
import { ListGroup, ListRow } from "@/components/list-group";
import { PageHeader } from "@/components/page-header";
import { Screen } from "@/components/screen";
import { Text } from "@/components/text";
import { TextField } from "@/components/text-field";
import { useT } from "@/i18n/use-language";
import { canSaveStudioName, studioMessage, timezoneOptions, withBooking, type StudioChange } from "@/studio/details";
import { space } from "@/theme/tokens";
import { useTheme } from "@/theme/use-theme";

// The studio's own details, for its owner: the name, the timezone and whether the booking module is
// on. Each is saved at once; the server's refusal (booking still in use) is worded under the form.
export default function StudioDetails() {
  const t = useT();
  const { colors } = useTheme();
  const { studio, updateStudio } = useSession();
  const saved = studio?.name ?? "";
  const [name, setName] = useState(saved);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [picking, setPicking] = useState(false);
  const [help, setHelp] = useState<"timezone" | "booking" | "summaries" | null>(null);

  if (!studio) return null;

  async function save(change: StudioChange) {
    setBusy(true);
    setMessage(null);
    const outcome = await updateStudio(change);
    setBusy(false);
    if (outcome === "ok") {
      if (change.name !== undefined) setName(change.name);
    } else setMessage(studioMessage(t, outcome));
  }

  const booking = studio.modules.includes("booking");
  return (
    <Screen>
      <PageHeader title={t("studio.title")} />
      <KeyboardAvoidingView style={styles.flex} behavior={Platform.OS === "ios" ? "padding" : undefined}>
        <ScrollView contentContainerStyle={styles.body} keyboardShouldPersistTaps="handled">
          <View style={styles.form}>
            <TextField
              label={t("studio.name")}
              value={name}
              onChangeText={(v) => {
                setName(v);
                setMessage(null);
              }}
              autoCorrect={false}
              editable={!busy}
              onSubmitEditing={() => canSaveStudioName(name, saved) && void save({ name: name.trim() })}
            />
            <Button
              title={t("studio.saveName")}
              onPress={() => void save({ name: name.trim() })}
              busy={busy}
              disabled={busy || !canSaveStudioName(name, saved)}
            />
          </View>
          <ListGroup>
            <ListRow
              label={t("studio.timezone")}
              value={studio.timezone.replace(/_/g, " ")}
              onPress={() => setPicking(true)}
              help={{ label: t("help.about", { name: t("studio.timezone") }), onPress: () => setHelp("timezone") }}
            />
            <ListRow
              label={t("studio.booking")}
              help={{ label: t("help.about", { name: t("studio.booking") }), onPress: () => setHelp("booking") }}
              right={
                <Switch
                  accessibilityLabel={t("studio.booking")}
                  value={booking}
                  disabled={busy}
                  onValueChange={(on) => void save({ modules: withBooking(studio.modules, on) })}
                  trackColor={{ false: colors.border, true: colors.primary }}
                />
              }
            />
            <ListRow
              label={t("studio.summaries")}
              help={{ label: t("help.about", { name: t("studio.summaries") }), onPress: () => setHelp("summaries") }}
              right={
                <Switch
                  accessibilityLabel={t("studio.summaries")}
                  value={studio.reportSummaryVisibility === "everyone"}
                  disabled={busy}
                  onValueChange={(on) => void save({ report_summary_visibility: on ? "everyone" : "attendees" })}
                  trackColor={{ false: colors.border, true: colors.primary }}
                />
              }
            />
          </ListGroup>
          {message && (
            <Text color="danger" accessibilityRole="alert">
              {message}
            </Text>
          )}
        </ScrollView>
      </KeyboardAvoidingView>
      {help && <HelpSheet title={t(`studio.${help}`)} body={t(`studio.${help}Help`)} onClose={() => setHelp(null)} />}
      {picking && (
        <ChoiceSheet
          title={t("studio.timezone")}
          options={timezoneOptions(studio.timezone)}
          selected={studio.timezone}
          onPick={(timezone) => timezone !== studio.timezone && void save({ timezone })}
          onClose={() => setPicking(false)}
        />
      )}
    </Screen>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  body: { padding: space.xl, gap: space.xl },
  form: { gap: space.md },
});
