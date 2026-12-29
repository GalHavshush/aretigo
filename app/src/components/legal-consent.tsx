import { StyleSheet, View } from "react-native";

import { openPage, type Legal } from "@/auth/use-legal";
import { Checkbox } from "@/components/checkbox";
import { Text } from "@/components/text";
import { useT } from "@/i18n/use-language";
import { space } from "@/theme/tokens";

type Props = { legal: Legal | null; agreed: boolean; onChange: (agreed: boolean) => void; disabled?: boolean };

// The tick box a new account needs, with links to the two documents it is about.
export function LegalConsent({ legal, agreed, onChange, disabled }: Props) {
  const t = useT();
  return (
    <>
      <Checkbox checked={agreed} onChange={onChange} disabled={disabled} label={t("invitePage.agree")} />
      {legal && (
        <View style={styles.links}>
          <Text accessibilityRole="link" variant="label" color="primary" onPress={() => openPage(legal.terms_url)}>
            {t("legal.terms")}
          </Text>
          <Text accessibilityRole="link" variant="label" color="primary" onPress={() => openPage(legal.privacy_url)}>
            {t("legal.privacy")}
          </Text>
        </View>
      )}
    </>
  );
}

const styles = StyleSheet.create({
  links: { gap: space.xs, paddingStart: 26 + space.md },
});
