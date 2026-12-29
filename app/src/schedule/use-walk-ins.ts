import { useFocusEffect } from "expo-router";
import { useCallback, useEffect, useRef, useState } from "react";

import { api } from "@/api/client";

import { walkInOutcome, type WalkIn, type WalkInOutcome } from "./walk-ins";

async function fetchWalkIns(): Promise<WalkIn[] | null> {
  try {
    const { data } = await api.GET("/participants/walk-ins");
    return data ?? null;
  } catch {
    return null;
  }
}

/**
 * The studio's walk-ins (coaches and owners may ask; only owners are sent emails). Quiet when it
 * fails: the people with accounts are the screen's job, so the walk-ins group is just absent.
 */
export function useWalkIns() {
  const [walkIns, setWalkIns] = useState<WalkIn[]>([]);

  const reload = useCallback(async () => {
    const data = await fetchWalkIns();
    if (data) setWalkIns(data);
  }, []);

  // Coming back to the screen (from a timeline, where the group can change) shows what is now true; the first focus is the load below.
  const opened = useRef(false);
  useFocusEffect(
    useCallback(() => {
      if (opened.current) void reload();
    }, [reload]),
  );
  useEffect(() => {
    opened.current = true;
    let current = true;
    void fetchWalkIns().then((data) => current && data && setWalkIns(data));
    return () => {
      current = false;
    };
  }, []);

  // The server judges; the list is reloaded from its answer, also when the person is already gone.
  const act = useCallback(
    async (call: () => Promise<{ error?: unknown; response: Response }>): Promise<WalkInOutcome> => {
      try {
        const { error, response } = await call();
        const outcome = response.ok ? "ok" : walkInOutcome(response.status, (error as { detail?: unknown } | undefined)?.detail);
        if (outcome === "ok" || outcome === "gone") await reload();
        return outcome;
      } catch {
        return "unreachable";
      }
    },
    [reload],
  );

  return {
    walkIns,
    add: (name: string, groupId: string, email: string) =>
      act(() => api.POST("/participants", { body: { name: name.trim(), group_id: groupId, email: email.trim() || null } })),
    /** Saves the address when it changed, then sends the invitation to it (the owner's one tap). */
    invite: async (walkIn: WalkIn, email: string): Promise<WalkInOutcome> => {
      const address = email.trim();
      if (address !== walkIn.email) {
        const saved = await act(() =>
          api.PUT("/participants/{participant_id}/email", { params: { path: { participant_id: walkIn.id } }, body: { email: address } }),
        );
        if (saved !== "ok") return saved;
      }
      return act(() => api.POST("/invites", { body: { participant_id: walkIn.id } }));
    },
  };
}
