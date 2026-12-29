import { Platform, Text as RNText, type TextProps } from "react-native";

import { alignTo, isRtlNow } from "@/i18n/direction";
import { textDirection } from "@/i18n/translate";
import { useT } from "@/i18n/use-language";
import { familyFor, fontLanguage, letterSpacingFor, lineHeightFor } from "@/theme/fonts";
import { type ColorName, type TypeName, type } from "@/theme/tokens";
import { useTheme } from "@/theme/use-theme";

// `content` is for text a person wrote (a class description, a note): it reads and lines up by its own first letter,
// so English in a Hebrew app sits on the left, not the right. Labels and names follow the app, not this.
type Props = TextProps & { variant?: TypeName; color?: ColorName; content?: boolean };

export function Text({ variant = "body", color = "text", content = false, style, ...rest }: Props) {
  const { colors } = useTheme();
  const { language } = useT();
  const look = type[variant];
  // the two variants that are only digits keep the condensed face in Hebrew
  const text = typeof rest.children === "string" ? rest.children : null;
  const face = fontLanguage(language, text); // English text keeps the English font in the Hebrew app
  const family = familyFor(look.fontFamily, face, variant === "time" || variant === "figure");
  const lineHeight = lineHeightFor(look.fontSize, look.lineHeight, face);
  const own = content && text !== null ? textDirection(text) : null;
  // A browser lines every text up by its own first letter unless told otherwise; a phone follows the app.
  const side = own ?? (Platform.OS === "web" ? (isRtlNow() ? "rtl" : "ltr") : null);
  return <RNText {...rest} style={[look, { color: colors[color], fontFamily: family, lineHeight, letterSpacing: letterSpacingFor(look.letterSpacing, face), writingDirection: own ?? "auto", ...(side && { textAlign: alignTo(side) }) }, style]} />;
}
