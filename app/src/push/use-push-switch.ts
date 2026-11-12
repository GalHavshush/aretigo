import { useCallback, useEffect, useState } from "react";
import { AppState, Linking } from "react-native";

import {
  askPermission,
  getPermission,
  loadPushEnabled,
  registerThisPhone,
  saveExplainerAnswered,
  savePushEnabled,
  unregisterThisPhone,
} from "./device";
import type { Permission } from "./logic";
import { stepForToggle, switchIsOn } from "./switch";

// What the Settings row needs: the switch, whether the phone refused, and what turning it does.
// The OS permission is read again whenever the app comes back to the front, because the person may
// have changed it in the phone's Settings; if it is now allowed and chosen, the phone registers.
export function usePushSwitch() {
  const [state, setState] = useState<{ enabled: boolean; permission: Permission } | null>(null);

  const refresh = useCallback(async (registerIfReady: boolean) => {
    const next = { enabled: await loadPushEnabled(), permission: await getPermission() };
    setState(next);
    if (registerIfReady && switchIsOn(next)) void registerThisPhone();
  }, []);

  useEffect(() => {
    refresh(false).catch(() => {});
    const sub = AppState.addEventListener("change", (s) => {
      if (s === "active") refresh(true).catch(() => {});
    });
    return () => sub.remove();
  }, [refresh]);

  const toggle = useCallback(
    async (turningOn: boolean) => {
      if (!state) return;
      const step = stepForToggle({ turningOn, permission: state.permission });
      if (step === "settings") {
        await Linking.openSettings();
        return;
      }
      await savePushEnabled(turningOn);
      if (step === "unregister") await unregisterThisPhone();
      else if (step === "register") void registerThisPhone();
      else {
        await saveExplainerAnswered().catch(() => {}); // the OS prompt is the answer: do not explain again
        if ((await askPermission().catch(() => "denied")) === "granted") void registerThisPhone();
      }
      await refresh(false);
    },
    [state, refresh],
  );

  return {
    loaded: state !== null,
    on: state ? switchIsOn(state) : false,
    denied: state?.permission === "denied",
    toggle,
  };
}
