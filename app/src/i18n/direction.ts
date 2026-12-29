import { reloadAppAsync } from "expo";
import { I18nManager, Platform } from "react-native";

import { preferences } from "@/storage";

const KEY = "app.direction-tried";

/** The direction the app started with. A browser keeps it on the page. */
export const isRtlNow = (): boolean =>
  Platform.OS === "web" ? document.documentElement.dir === "rtl" : I18nManager.isRTL;

/** Called once the language is known and before anything is drawn. A phone already knows its direction by then. */
export function startPage(language: string, rtl: boolean) {
  if (Platform.OS !== "web") return;
  document.documentElement.lang = language;
  document.documentElement.dir = rtl ? "rtl" : "ltr";
}

/** The `textAlign` for the side where `direction` starts: React Native swaps left and right in a right-to-left layout, a browser does not. */
export const alignTo = (direction: "ltr" | "rtl"): "left" | "right" =>
  (direction === "ltr") === (Platform.OS === "web" || !isRtlNow()) ? "left" : "right";

/**
 * React Native reads the layout direction only when the app starts. If the language needs the other
 * direction, store it and restart the app; after the restart `I18nManager.isRTL` already matches, so
 * nothing more happens. The direction we last asked for is remembered on disk: if the platform did not
 * switch (Expo Go does not), we do not restart again and again. Returns whether a restart was started.
 */
export async function matchDirection(rtl: boolean): Promise<boolean> {
  if (isRtlNow() === rtl) return false;
  if (Platform.OS === "web") {
    void reloadAppAsync(); // `startPage` sets the direction, so it always matches after this
    return true;
  }
  if ((await preferences.get(KEY)) === String(rtl)) return false;
  await preferences.set(KEY, String(rtl));
  I18nManager.allowRTL(rtl);
  I18nManager.forceRTL(rtl);
  void reloadAppAsync();
  return true;
}
