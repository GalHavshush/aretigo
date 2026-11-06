import { useCallback, useEffect, useState } from "react";

import { api } from "@/api/client";

import type { Member } from "./people";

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

  useEffect(() => {
    let current = true;
    void fetchPeople().then((data) => current && setState(data ? { status: "ready", people: data } : { status: "error" }));
    return () => {
      current = false;
    };
  }, []);

  return { ...state, retry: load };
}
