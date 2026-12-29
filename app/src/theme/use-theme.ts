import { useColorScheme } from "react-native";

import { colors, type Scheme } from "./tokens";
import { usePreference } from "./use-preference";

// The person's choice in Settings, or else the device's light/dark setting.
export function useTheme() {
  const { preference } = usePreference();
  const device = useColorScheme();
  const scheme: Scheme = (preference === "system" ? device : preference) === "dark" ? "dark" : "light";
  return { scheme, colors: colors[scheme] };
}
