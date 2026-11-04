import { I18nManager, StyleSheet, View } from "react-native";

import { type ColorName } from "@/theme/tokens";
import { useTheme } from "@/theme/use-theme";

export type ChevronDirection = "forward" | "back" | "down";

/**
 * The rotation of a square with only its top and right borders: at 45 degrees its corner points right.
 * "forward" is the way reading goes: right in left-to-right, left in right-to-left; "back" is the opposite.
 * It is drawn, not a ‹ › character, so it does not depend on whether a font mirrors those characters.
 */
export const chevronAngle = (direction: ChevronDirection, rtl: boolean): number => {
  if (direction === "down") return 135;
  return (direction === "forward") !== rtl ? 45 : 225;
};

export function Chevron({ direction = "forward", color = "textMuted", size = 9 }: { direction?: ChevronDirection; color?: ColorName; size?: number }) {
  const { colors } = useTheme();
  const angle = chevronAngle(direction, I18nManager.isRTL);
  return (
    <View
      accessibilityElementsHidden
      importantForAccessibility="no-hide-descendants"
      style={[styles.corner, { width: size, height: size, borderColor: colors[color], transform: [{ rotate: `${angle}deg` }] }]}
    />
  );
}

const styles = StyleSheet.create({
  corner: { borderTopWidth: 2, borderRightWidth: 2, borderRadius: 1 },
});
