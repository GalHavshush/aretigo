import { useFocusEffect } from "expo-router";
import { useCallback, useEffect, useRef, useState } from "react";

import { api } from "@/api/client";

import type { Member } from "./people";
import { personOutcome, type PersonOutcome } from "./person";

type State = { status: "loading" } | { status: "ready"; people: Member[] } | { status: "error" };

async function fetchPeople(): Promise<Member[] | null> {
  try {
    const { data } = await api.GET("/members");
    return data ?? null;
  } catch {
    return null;
  }
}

/** The studio's members, as the server lists them (owners and coaches may ask). */
export function usePeople() {
  const [state, setState] = useState<State>({ status: "loading" });

  const load = useCallback(async () => {
    setState({ status: "loading" });
    const data = await fetchPeople();
    setState(data ? { status: "ready", people: data } : { status: "error" });
  }, []);

  // Quiet: the list stays while it reloads, and also when the reload fails.
  const reload = useCallback(async () => {
    const data = await fetchPeople();
    if (data) setState({ status: "ready", people: data });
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
    void fetchPeople().then((data) => current && setState(data ? { status: "ready", people: data } : { status: "error" }));
    return () => {
      current = false;
    };
  }, []);

  // The server judges (the only owner, a coach with classes); the list is reloaded from its answer, also
  // when the person is already gone, so the screen shows what is now true.
  const act = useCallback(
    async (call: () => Promise<{ error?: unknown; response: Response }>): Promise<PersonOutcome> => {
      try {
        const { error, response } = await call();
        const outcome = response.ok ? "ok" : personOutcome(response.status, (error as { detail?: unknown } | undefined)?.detail);
        if (outcome === "ok" || outcome === "gone") await reload();
        return outcome;
      } catch {
        return "unreachable";
      }
    },
    [reload],
  );
  const path = (id: string) => ({ params: { path: { user_id: id } } });

  return {
    ...state,
    retry: load,
    changeRole: (id: string, role: Member["role"]) =>
      act(() => api.PUT("/members/{user_id}/role", { ...path(id), body: { role: role as "owner" | "coach" | "member" } })),
    remove: (id: string) => act(() => api.DELETE("/members/{user_id}", path(id))),
  };
}
