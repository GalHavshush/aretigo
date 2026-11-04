import { Text as RNText, type TextProps } from "react-native";

import { useT } from "@/i18n/use-language";
import { familyFor, lineHeightFor } from "@/theme/fonts";
import { type ColorName, type TypeName, type } from "@/theme/tokens";
import { useTheme } from "@/theme/use-theme";

type Props = TextProps & { variant?: TypeName; color?: ColorName };

export function Text({ variant = "body", color = "text", style, ...rest }: Props) {
  const { colors } = useTheme();
  const { language } = useT();
  const look = type[variant];
  // the two variants that are only digits keep the condensed face in Hebrew
  const family = familyFor(look.fontFamily, language, variant === "time" || variant === "figure");
  const lineHeight = lineHeightFor(look.fontSize, look.lineHeight, language);
  return <RNText {...rest} style={[look, { color: colors[color], fontFamily: family, lineHeight, writingDirection: "auto" }, style]} />;
}
