import { useFocusEffect } from "expo-router";
import { useCallback, useEffect, useRef, useState } from "react";

import { api } from "@/api/client";

import { groupOutcome, type Group, type GroupOutcome } from "./groups";

type State = { status: "loading" } | { status: "ready"; groups: Group[] } | { status: "error" };

async function fetchGroups(): Promise<Group[] | null> {
  try {
    const { data } = await api.GET("/groups");
    return data ?? null;
  } catch {
    return null;
  }
}

/** The studio's groups, by name, and the owner's actions on them. */
export function useGroups() {
  const [state, setState] = useState<State>({ status: "loading" });

  // quiet: keep showing the list while it reloads, and keep it if the reload fails
  const load = useCallback(async (quiet = false) => {
    if (!quiet) setState({ status: "loading" });
    const data = await fetchGroups();
    if (data) setState({ status: "ready", groups: data });
    else if (!quiet) setState({ status: "error" });
  }, []);

  // Coming back to the screen shows what is now true; the first focus is the load below.
  const opened = useRef(false);
  useFocusEffect(
    useCallback(() => {
      if (opened.current) void load(true);
    }, [load]),
  );
  useEffect(() => {
    opened.current = true;
    let current = true;
    void fetchGroups().then((data) => current && setState(data ? { status: "ready", groups: data } : { status: "error" }));
    return () => {
      current = false;
    };
  }, []);

  // The server judges (the name, the last group, who is in it); the list is refreshed from its answer.
  const act = useCallback(
    async (call: () => Promise<{ error?: unknown; response: Response }>): Promise<GroupOutcome> => {
      try {
        const { error, response } = await call();
        if (response.ok) {
          await load(true);
          return "ok";
        }
        return groupOutcome(response.status, (error as { detail?: unknown } | undefined)?.detail);
      } catch {
        return "unreachable";
      }
    },
    [load],
  );
  const path = (id: string) => ({ params: { path: { group_id: id } } });

  return {
    ...state,
    retry: () => load(),
    create: (name: string) => act(() => api.POST("/groups", { body: { name } })),
    rename: (id: string, name: string) => act(() => api.PUT("/groups/{group_id}", { ...path(id), body: { name } })),
    remove: (id: string) => act(() => api.DELETE("/groups/{group_id}", path(id))),
  };
}
