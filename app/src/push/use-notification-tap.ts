import * as Notifications from "expo-notifications";
import { useRouter } from "expo-router";
import { useEffect, useRef } from "react";

import { api } from "@/api/client";
import { useSession } from "@/auth/session";

import { answerForButton } from "./answers";
import { routeForPush } from "./route";

// Opens the screen a tapped notification is about. `useLastNotificationResponse` covers every case
// with one value: a tap while the app is open, one from the background, and the tap that started the
// app from closed. A button on the notification (70e) sends that answer first. The tap waits until the person is signed in and inside a studio (the class screens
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
    const data = response.notification.request.content.data;
    const route = routeForPush(data);
    const open = () => route && router.push(route);
    // A button: send the answer, then open the class either way, so a failed answer (no signal, a
    // cancelled class) is seen on the class page and can be given there.
    const choice = answerForButton(response.actionIdentifier);
    const sessionId = (data as { session_id?: unknown } | null)?.session_id;
    if (choice && typeof sessionId === "string") {
      api
        .PUT("/sessions/{session_id}/rsvp", { params: { path: { session_id: sessionId } }, body: { status: choice } })
        .catch(() => {})
        .finally(open);
    } else open();
  }, [ready, response, router]);
}
