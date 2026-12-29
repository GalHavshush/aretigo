import { Switch as RNSwitch, type SwitchProps } from "react-native";

import { useTheme } from "@/theme/use-theme";

const KNOB = "#FAFAFA";
// Only a browser knows this prop: the knob of a switch that is on, which `thumbColor` does not reach there.
const web = { activeThumbColor: KNOB };

/** The switch in the app's colours. Left alone, Android and the browser paint the knob green when it is on. */
export function Switch(props: SwitchProps) {
  const { colors } = useTheme();
  return <RNSwitch trackColor={{ false: colors.border, true: colors.primary }} thumbColor={KNOB} {...web} {...props} />;
}
