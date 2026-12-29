import { Platform, View, type ViewProps } from "react-native";

/**
 * A View laid out in one direction whatever the language: left to right for a time or a drawn icon.
 * A phone takes the direction as a style, a browser as the element's `dir`.
 */
export function Directed({ direction = "ltr", style, ...rest }: ViewProps & { direction?: "ltr" | "rtl" }) {
  if (Platform.OS === "web") return <View {...rest} {...{ dir: direction }} style={style} />;
  return <View {...rest} style={[style, { direction }]} />;
}
