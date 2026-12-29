import { useT } from "@/i18n/use-language";
import { fontFamily, radius, space } from "@/theme/tokens";
import { useTheme } from "@/theme/use-theme";

import type { DatePickerProps } from "./date-picker";

// The browser's own date field. It keeps its text to itself (`defaultValue`), because a date typed
// digit by digit passes through dates that are not valid yet, and those are not passed on. For the
// same reason it stays open: a valid date may still be half typed.
export function DatePicker({ value, min, onChange }: DatePickerProps) {
  const t = useT();
  const { colors } = useTheme();
  return (
    <input
      type="date"
      aria-label={t("newSeries.until")}
      defaultValue={value ?? ""}
      min={min}
      onChange={({ target }) => target.validity.valid && onChange(target.value || null)}
      style={{
        boxSizing: "border-box",
        width: "100%",
        minHeight: 52,
        padding: `0 ${space.lg}px`,
        border: `1px solid ${colors.border}`,
        borderRadius: radius.md,
        backgroundColor: colors.surface,
        color: colors.text,
        fontFamily: fontFamily.regular,
        fontSize: 16,
      }}
    />
  );
}
