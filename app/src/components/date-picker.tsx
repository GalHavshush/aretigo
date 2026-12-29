import DateTimePicker from "@react-native-community/datetimepicker";

import { dateFromIso, isoFromDate } from "@/schedule/new-session";

export type DatePickerProps = {
  value: string | null; // "2026-12-22", or null for none yet
  min: string; // where the calendar starts; nothing earlier can be picked
  onChange: (date: string | null) => void;
  onClose: () => void; // an answer was given, or the phone's own dialog was dismissed
};

// The phone's calendar. In a browser `date-picker.web.tsx` takes this file's place.
export function DatePicker({ value, min, onChange, onClose }: DatePickerProps) {
  return (
    <DateTimePicker
      value={dateFromIso(value ?? min)}
      minimumDate={dateFromIso(min)}
      mode="date"
      display="inline"
      onChange={(_, date) => {
        onClose(); // Android's dialog closes itself; on iOS one tap on a day is the answer
        if (date) onChange(isoFromDate(date));
      }}
    />
  );
}
