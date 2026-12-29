import { BarlowCondensed_600SemiBold, BarlowCondensed_700Bold } from "@expo-google-fonts/barlow-condensed";
import {
  Figtree_400Regular,
  Figtree_600SemiBold,
  Figtree_700Bold,
  Figtree_800ExtraBold,
  useFonts,
} from "@expo-google-fonts/figtree";
import { Heebo_400Regular, Heebo_600SemiBold, Heebo_700Bold, Heebo_800ExtraBold } from "@expo-google-fonts/heebo";
import { Stack, useGlobalSearchParams, usePathname, useRouter } from "expo-router";
import * as SplashScreen from "expo-splash-screen";
import { useEffect } from "react";

import { isStaff } from "@/auth/role";
import { CHOOSER, needsChooser } from "@/auth/entry";
import { SessionProvider, useSession } from "@/auth/session";
import { CrashScreen } from "@/components/crash-screen";
import { PushPrompt } from "@/push/push-prompt";
import { LanguageProvider, useLanguage } from "@/i18n/use-language";
import { WeekStartProvider, useWeekStart } from "@/schedule/use-week-start";
import { PreferenceProvider, usePreference } from "@/theme/use-preference";
import { useTheme } from "@/theme/use-theme";

// Keep the native splash screen up until we know whether a stored session exists, the font is
// ready and the saved appearance, language and week start have been read (so the first frame is already right).
SplashScreen.preventAutoHideAsync();

function Navigator() {
  const { status, studio } = useSession();
  const { loaded: preferenceLoaded } = usePreference();
  const { loaded: languageLoaded } = useLanguage();
  const { loaded: weekStartLoaded } = useWeekStart();
  const { colors } = useTheme();
  // `error` is true if a font could not load: show the app in the system font rather than never.
  const [fontsLoaded, fontError] = useFonts({
    Figtree_400Regular,
    Figtree_600SemiBold,
    Figtree_700Bold,
    Figtree_800ExtraBold,
    BarlowCondensed_600SemiBold,
    BarlowCondensed_700Bold,
    Heebo_400Regular,
    Heebo_600SemiBold,
    Heebo_700Bold,
    Heebo_800ExtraBold,
  });
  const ready =
    status !== "loading" && preferenceLoaded && languageLoaded && weekStartLoaded && (fontsLoaded || fontError !== null);

  useEffect(() => {
    if (ready) SplashScreen.hide();
  }, [ready]);

  // No studio chosen (after signing in with several, or "Switch"): the schedule screens are gone and the router
  // would land on whatever is left, so send the person to the chooser.
  const router = useRouter();
  const pathname = usePathname();
  const { token } = useGlobalSearchParams<{ token?: string }>();
  const stray = ready && needsChooser(status === "signedIn", studio !== null, pathname, !!token);
  useEffect(() => {
    if (stray) router.replace(CHOOSER);
  }, [stray, router]);

  if (!ready) return null;

  const inStudio = status === "signedIn" && studio !== null;

  // A screen whose guard is false does not exist: signing in or out switches the set of screens
  // and the router moves to the one that is left. Every screen draws its own header.
  // The role guards are for an address typed in a browser. The API checks the role of every request itself.
  return (
    <Stack
      screenOptions={{ headerShown: false, contentStyle: { backgroundColor: colors.background } }}
    >
      <Stack.Protected guard={inStudio}>
        <Stack.Screen name="(tabs)" />
        <Stack.Screen name="session/[id]" />
        <Stack.Screen name="session/summary/[id]" />
        <Stack.Screen name="profile" />
      </Stack.Protected>
      <Stack.Protected guard={inStudio && isStaff(studio.role)}>
        <Stack.Screen name="session/new" />
        <Stack.Screen name="session/edit/[id]" />
        <Stack.Screen name="session/report/[id]" />
        <Stack.Screen name="timeline/[id]" />
        <Stack.Screen name="people" />
      </Stack.Protected>
      <Stack.Protected guard={inStudio && studio.role === "owner"}>
        <Stack.Screen name="class-types/index" />
        <Stack.Screen name="class-types/[id]" />
        <Stack.Screen name="groups/index" />
        <Stack.Screen name="series/index" />
        <Stack.Screen name="series/[id]" />
        <Stack.Screen name="series/edit/[id]" />
        <Stack.Screen name="studio" />
      </Stack.Protected>
      <Stack.Protected guard={status === "signedIn" && studio === null}>
        <Stack.Screen name="select-studio" />
      </Stack.Protected>
      <Stack.Protected guard={status === "signedOut"}>
        <Stack.Screen name="login" />
        <Stack.Screen name="forgot-password" />
        <Stack.Screen name="create-studio" />
      </Stack.Protected>
      {/* The links in a reset or an invitation email open here whether the person is signed in or not. */}
      <Stack.Screen name="reset-password" />
      <Stack.Screen name="confirm-email" />
      <Stack.Screen name="invite" />
    </Stack>
  );
}

// The router shows this in place of the whole app when drawing any screen fails.
export { CrashScreen as ErrorBoundary };

export default function RootLayout() {
  return (
    <PreferenceProvider>
      <LanguageProvider>
        <WeekStartProvider>
          <SessionProvider>
            <Navigator />
            <PushPrompt />
          </SessionProvider>
        </WeekStartProvider>
      </LanguageProvider>
    </PreferenceProvider>
  );
}
