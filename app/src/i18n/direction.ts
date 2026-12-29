import { reloadAppAsync } from "expo";
import { I18nManager } from "react-native";

import { preferences } from "@/storage";

const KEY = "app.direction-tried";

/** The direction the app started with. In a browser `isRTL` is not there, which is left to right. */
export const isRtlNow = (): boolean => I18nManager.isRTL ?? false;

/**
 * React Native reads the layout direction only when the app starts. If the language needs the other
 * direction, store it and restart the app; after the restart `I18nManager.isRTL` already matches, so
 * nothing more happens. The direction we last asked for is remembered on disk: if the platform did not
 * switch (Expo Go does not), we do not restart again and again. Returns whether a restart was started.
 */
export async function matchDirection(rtl: boolean): Promise<boolean> {
  if (isRtlNow() === rtl) return false;
  if ((await preferences.get(KEY)) === String(rtl)) return false;
  await preferences.set(KEY, String(rtl));
  I18nManager.allowRTL(rtl);
  I18nManager.forceRTL(rtl);
  void reloadAppAsync();
  return true;
}
