import { reloadAppAsync } from "expo";
import * as SecureStore from "expo-secure-store";
import { I18nManager } from "react-native";

const KEY = "app.direction-tried";

/**
 * React Native reads the layout direction only when the app starts. If the language needs the other
 * direction, store it and restart the app; after the restart `I18nManager.isRTL` already matches, so
 * nothing more happens. The direction we last asked for is remembered on disk: if the platform did not
 * switch (Expo Go does not), we do not restart again and again. Returns whether a restart was started.
 */
export async function matchDirection(rtl: boolean): Promise<boolean> {
  if (I18nManager.isRTL === rtl) return false;
  if ((await SecureStore.getItemAsync(KEY)) === String(rtl)) return false;
  await SecureStore.setItemAsync(KEY, String(rtl));
  I18nManager.allowRTL(rtl);
  I18nManager.forceRTL(rtl);
  void reloadAppAsync();
  return true;
}
