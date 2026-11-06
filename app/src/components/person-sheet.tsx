import { useState } from "react";
import { KeyboardAvoidingView, Modal, Platform, Pressable, StyleSheet, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { roleLabel } from "@/auth/role";
import { Button } from "@/components/button";
import { ChoiceChip } from "@/components/choice-chip";
import { Text } from "@/components/text";
import { useT } from "@/i18n/use-language";
import { INVITE_ROLES } from "@/schedule/invite";
import type { Member } from "@/schedule/people";
import { personMessage, type PersonOutcome } from "@/schedule/person";
import { radius, space } from "@/theme/tokens";
import { useTheme } from "@/theme/use-theme";

type Props = {
  member: Member;
  isMe: boolean;
  onRole: (role: Member["role"]) => Promise<PersonOutcome>;
  onRemove: () => Promise<PersonOutcome>;
  onTimeline: () => void;
  onClose: () => void;
};

// What removing does: three things are lost (a cross), one is kept (a tick).
const POINTS = [
  { key: "person.removePoint1", lost: true },
  { key: "person.removePoint2", lost: true },
  { key: "person.removePoint3", lost: true },
  { key: "person.removePoint4", lost: false },
] as const;

// An owner's sheet for one person: change the role, open the timeline, or remove them (after a
// confirmation that says what goes). The server judges every try; a refusal is shown here and the
// sheet stays open. Mounted only while open, so every opening starts clean.
export function PersonSheet({ member, isMe, onRole, onRemove, onTimeline, onClose }: Props) {
  const { colors } = useTheme();
  const insets = useSafeAreaInsets();
  const t = useT();
  const [role, setRole] = useState(member.role);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  // A removal has no undo: while it runs the sheet cannot be dismissed.
  const close = () => {
    if (!busy) onClose();
  };

  async function run(call: () => Promise<PersonOutcome>, onOk: () => void) {
    setBusy(true);
    setMessage(null);
    const outcome = await call();
    setBusy(false);
    if (outcome === "ok") onOk();
    else {
      setMessage(personMessage(t, outcome));
      if (outcome === "gone") setConfirming(false);
    }
  }

  const pickRole = (next: Member["role"]) =>
    next === role || busy ? undefined : void run(() => onRole(next), () => setRole(next));

  return (
    <Modal transparent animationType="slide" visible onRequestClose={close}>
      <Pressable accessibilityLabel={t("common.cancel")} accessibilityRole="button" onPress={close} style={styles.backdrop} />
      <KeyboardAvoidingView behavior={Platform.OS === "ios" ? "padding" : undefined}>
        <View style={[styles.sheet, { backgroundColor: colors.background, paddingBottom: insets.bottom + space.xl }]}>
          <Text variant="title">{member.name}</Text>
          {member.email && (
            <Text variant="caption" color="textMuted">
              {member.email}
            </Text>
          )}
          {confirming ? (
            <>
              <Text variant="label">{t("person.removeTitle", { name: member.name })}</Text>
              {POINTS.map((p) => (
                <View key={p.key} style={styles.point}>
                  <Text color={p.lost ? "danger" : "textMuted"}>{p.lost ? "✕" : "✓"}</Text>
                  <Text style={styles.pointText}>{t(p.key)}</Text>
                </View>
              ))}
              {message && (
                <Text color="danger" accessibilityRole="alert">
                  {message}
                </Text>
              )}
              <Button
                title={t("person.removeConfirm")}
                danger
                onPress={() => void run(onRemove, onClose)}
                busy={busy}
                disabled={busy}
              />
              <Button variant="link" title={t("common.cancel")} onPress={() => setConfirming(false)} disabled={busy} />
            </>
          ) : (
            <>
              <Text variant="label">{t("invite.role")}</Text>
              <View style={styles.chips}>
                {INVITE_ROLES.map((r) => (
                  <ChoiceChip key={r} label={roleLabel(t, r)} selected={role === r} onPress={() => pickRole(r)} />
                ))}
              </View>
              <Text variant="caption" color="textMuted">
                {t(isMe ? "person.roleHintMe" : "person.roleHint")}
              </Text>
              {message && (
                <Text color="danger" accessibilityRole="alert">
                  {message}
                </Text>
              )}
              {member.participant_id && <Button variant="outline" title={t("person.timeline")} onPress={onTimeline} disabled={busy} />}
              {!isMe && (
                <Button
                  variant="link"
                  danger
                  title={t("person.remove", { name: member.name })}
                  onPress={() => {
                    setMessage(null);
                    setConfirming(true);
                  }}
                  disabled={busy}
                />
              )}
            </>
          )}
        </View>
      </KeyboardAvoidingView>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: "rgba(0,0,0,0.45)" },
  sheet: {
    borderTopLeftRadius: radius.xl,
    borderTopRightRadius: radius.xl,
    paddingHorizontal: space.xl,
    paddingTop: space.xl,
    gap: space.md,
  },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: space.sm },
  point: { flexDirection: "row", gap: space.sm },
  pointText: { flex: 1 },
});
