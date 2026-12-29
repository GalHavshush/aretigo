import { Alert } from "react-native";

export type Ask = {
  title: string;
  message: string;
  confirm: string; // what the button that says yes does: "Cancel class"
  cancel?: string; // none: a message with one button
  danger?: boolean; // something that cannot be undone
};

/** Asks before something important and gives the answer. In a browser `confirm.web.ts` takes this file's place. */
export const confirm = ({ title, message, confirm, cancel, danger }: Ask): Promise<boolean> =>
  new Promise((resolve) =>
    Alert.alert(title, message, [
      ...(cancel ? [{ text: cancel, style: "cancel" as const, onPress: () => resolve(false) }] : []),
      { text: confirm, style: danger ? "destructive" : "default", onPress: () => resolve(true) },
    ]),
  );
