// The phone-facing side of push: permission, the token, the server calls and what is remembered.
// Everything with logic in it lives in `logic.ts` and `register.ts`; this file only plugs them into
// the real Expo modules, so it is checked on a simulator and a phone rather than in Jest.
import Constants from "expo-constants";
import * as Device from "expo-device";
import * as Notifications from "expo-notifications";
import * as SecureStore from "expo-secure-store";
import { Platform } from "react-native";

import { api } from "@/api/client";

import type { Translator } from "@/i18n/translate";

import { RSVP_BUTTONS, RSVP_CATEGORY } from "./answers";
import type { Permission } from "./logic";
import { registerPushToken, unregisterPushToken, type RegisterDeps } from "./register";

// Shown while the app is open: without a handler the phone drops a push that arrives in the foreground.
Notifications.setNotificationHandler({
  handleNotification: async () => ({
    shouldShowBanner: true,
    shouldShowList: true,
    shouldPlaySound: false,
    shouldSetBadge: false,
  }),
});

// Choices about this phone, not about the account, so sign-out leaves the answer alone; the token is
// forgotten at sign-out.
const TOKEN_KEY = "push.token";
const ANSWERED_KEY = "push.explainerAnswered";
const ENABLED_KEY = "push.enabled"; // the Settings switch; absent means on

export const loadExplainerAnswered = async (): Promise<boolean> =>
  (await SecureStore.getItemAsync(ANSWERED_KEY)) === "1";
export const saveExplainerAnswered = (): Promise<void> => SecureStore.setItemAsync(ANSWERED_KEY, "1");

// The Settings switch. On unless the person turned it off.
export const loadPushEnabled = async (): Promise<boolean> => (await SecureStore.getItemAsync(ENABLED_KEY)) !== "0";
export const savePushEnabled = (on: boolean): Promise<void> => SecureStore.setItemAsync(ENABLED_KEY, on ? "1" : "0");

export async function getPermission(): Promise<Permission> {
  const { status } = await Notifications.getPermissionsAsync();
  return status === "granted" ? "granted" : status === "denied" ? "denied" : "undetermined";
}

// Android 13 and later need a channel before the permission can be asked for.
async function ensureAndroidChannel(): Promise<void> {
  if (Platform.OS !== "android") return;
  await Notifications.setNotificationChannelAsync("default", {
    name: "Aretigo",
    importance: Notifications.AndroidImportance.DEFAULT,
  });
}

// The OS prompt. The only place the app calls it, after our own explainer.
export async function askPermission(): Promise<Permission> {
  await ensureAndroidChannel();
  const { status } = await Notifications.requestPermissionsAsync();
  return status === "granted" ? "granted" : "denied";
}

const projectId = (): string | undefined =>
  Constants.expoConfig?.extra?.eas?.projectId ?? Constants.easConfig?.projectId ?? undefined;

const realDeps = (): RegisterDeps => ({
  isDevice: Device.isDevice,
  projectId: projectId(),
  platform: Platform.OS === "ios" ? "ios" : "android",
  getToken: async (id) => (await Notifications.getExpoPushTokenAsync({ projectId: id })).data,
  put: async (token, platform) => {
    const { response } = await api.PUT("/me/push-tokens", { body: { token, platform } });
    return response.ok;
  },
  remember: (token) => SecureStore.setItemAsync(TOKEN_KEY, token),
});

export const registerThisPhone = () => registerPushToken(realDeps());

// Forget this phone's token on the server and here. Waits at most a couple of seconds, so signing
// out with a bad connection is not held up (the server also ignores a phone with no live login).
export function unregisterThisPhone(timeoutMs = 2000): Promise<void> {
  const work = unregisterPushToken({
    recall: () => SecureStore.getItemAsync(TOKEN_KEY),
    remove: async (token) => {
      await api.DELETE("/me/push-tokens", { body: { token } });
    },
    forget: () => SecureStore.deleteItemAsync(TOKEN_KEY),
  });
  return Promise.race([work, new Promise<void>((resolve) => setTimeout(resolve, timeoutMs))]);
}

// For account deletion: the server has already erased the tokens, only the memory here is left.
export const forgetThisPhone = (): Promise<void> => SecureStore.deleteItemAsync(TOKEN_KEY).catch(() => {});

// The buttons under an "Are you coming?" notification, in the app's language. Defined by the app
// because the server only names the category; set again when the language changes. A press opens the
// app (so the answer can be sent with the person's login) and `use-notification-tap.ts` sends it.
export const defineRsvpButtons = (t: Translator): Promise<unknown> =>
  Notifications.setNotificationCategoryAsync(
    RSVP_CATEGORY,
    RSVP_BUTTONS.map((b) => ({ identifier: b.id, buttonTitle: t(b.labelKey), options: { opensAppToForeground: true } })),
  );
