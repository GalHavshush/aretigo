import * as Notifications from "expo-notifications";
import { useRouter } from "expo-router";
import { useEffect, useRef } from "react";

import { useSession } from "@/auth/session";

import { routeForPush } from "./route";

// Opens the screen a tapped notification is about. `useLastNotificationResponse` covers every case
// with one value: a tap while the app is open, one from the background, and the tap that started the
// app from closed. The tap waits until the person is signed in and inside a studio (the class screens
// do not exist before that), and a handled tap is remembered so it is not replayed.
export function useNotificationTap() {
  const { status, studio } = useSession();
  const ready = status === "signedIn" && studio !== null;
  const router = useRouter();
  const response = Notifications.useLastNotificationResponse();
  const handled = useRef<string | null>(null);

  useEffect(() => {
    if (!ready || !response) return;
    const id = response.notification.request.identifier;
    if (handled.current === id) return;
    handled.current = id;
    if (response.actionIdentifier !== Notifications.DEFAULT_ACTION_IDENTIFIER) return; // a button, not a tap (70e)
    const route = routeForPush(response.notification.request.content.data);
    if (route) router.push(route);
  }, [ready, response, router]);
}
