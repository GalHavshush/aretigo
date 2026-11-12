import { useCallback, useEffect, useState } from "react";

import { useSession } from "@/auth/session";
import { useLanguage } from "@/i18n/use-language";
import { PushExplainerSheet } from "@/components/push-explainer-sheet";

import {
  askPermission,
  defineRsvpButtons,
  getPermission,
  loadExplainerAnswered,
  loadPushEnabled,
  registerThisPhone,
  saveExplainerAnswered,
} from "./device";
import { nextPushAction } from "./logic";
import { useNotificationTap } from "./use-notification-tap";

// Mounted once, at the root. Once the person is signed in and inside a studio (so the sheet does not
// sit over the studio chooser): register the phone if notifications are already allowed, or explain
// and ask if they have not been asked yet. Failing to register never shows or blocks anything.
export function PushPrompt() {
  const { status, studio } = useSession();
  const inStudio = status === "signedIn" && studio !== null;
  const [explaining, setExplaining] = useState(false);
  useNotificationTap();

  const { t, loaded } = useLanguage();
  useEffect(() => {
    if (loaded) defineRsvpButtons(t).catch(() => {});
  }, [t, loaded]);

  useEffect(() => {
    if (!inStudio) {
      setExplaining(false);
      return;
    }
    let cancelled = false;
    (async () => {
      const action = nextPushAction({
        permission: await getPermission(),
        explainerAnswered: await loadExplainerAnswered(),
        enabled: await loadPushEnabled(),
      });
      if (cancelled) return;
      if (action === "register") void registerThisPhone();
      else if (action === "explain") setExplaining(true);
    })().catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [inStudio]);

  const accept = useCallback(async () => {
    setExplaining(false);
    await saveExplainerAnswered().catch(() => {});
    if ((await askPermission().catch(() => "denied")) === "granted") void registerThisPhone();
  }, []);

  const decline = useCallback(() => {
    setExplaining(false);
    void saveExplainerAnswered().catch(() => {});
  }, []);

  return explaining ? <PushExplainerSheet onAccept={accept} onDecline={decline} /> : null;
}
