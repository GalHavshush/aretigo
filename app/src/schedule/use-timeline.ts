import { useFocusEffect } from "expo-router";
import { useCallback, useState } from "react";

import { api } from "@/api/client";

import { groupOutcome, type GroupOutcome } from "./groups";
import { loadedEnough, mergePages, type TimelineEntry } from "./timeline";

export type Person = { id: string; name: string; group_id: string };

type State =
  | { status: "loading" }
  // next: the cursor of the following page, null on the last one; more: a "Show earlier" is running
  | { status: "ready"; items: TimelineEntry[]; next: string | null; more: "idle" | "busy" | "failed" }
  | { status: "notFound" } // no such participant for this caller: trying again will not help
  | { status: "error" }; // no answer, or a server error: trying again may help

async function fetchPage(participantId: string, cursor?: string) {
  const { data, response } = await api.GET("/participants/{participant_id}/timeline", {
    params: { path: { participant_id: participantId }, query: { limit: 50, cursor } },
  });
  const page = data ? { items: data.items as TimelineEntry[], next: data.next_cursor, person: data.person } : null;
  return { page, status: response.status };
}

/** The pages a screen opens with, as one page. If a later one fails, the whole load has failed: a
 * month with some of its classes missing would show a wrong count as if it were right. */
async function fetchFirst(participantId: string, sessionId?: string) {
  const first = await fetchPage(participantId);
  let { page } = first;
  while (page?.next && !loadedEnough(page.items, Date.now(), sessionId)) {
    const more = await fetchPage(participantId, page.next);
    if (!more.page) return more;
    page = { ...more.page, items: mergePages(page.items, more.page.items) };
  }
  return { page, status: first.status };
}

/** One person's timeline: the last month and what is ahead, then a page at a time. A screen about
 * one class passes `sessionId` to load back to it. The server decides what the caller may see. */
export function useTimeline(participantId: string, sessionId?: string) {
  const [state, setState] = useState<State>({ status: "loading" });
  const [person, setPerson] = useState<Person | null>(null); // whose timeline it is, with their group

  // Loads the first pages, and again whenever the screen is shown: the tab stays mounted while a report
  // is written elsewhere. A reload keeps what is on screen until the answer comes, and keeps it if it
  // fails; pages added with "Show earlier" are dropped, the newest ones are what counts.
  const refresh = useCallback(async () => {
    try {
      const { page, status } = await fetchFirst(participantId, sessionId);
      if (page) setPerson(page.person);
      setState((s) =>
        page
          ? { status: "ready", items: page.items, next: page.next, more: "idle" }
          : s.status === "ready"
            ? s
            : { status: status === 404 ? "notFound" : "error" },
      );
    } catch {
      setState((s) => (s.status === "ready" ? s : { status: "error" }));
    }
  }, [participantId, sessionId]);

  useFocusEffect(
    useCallback(() => {
      refresh();
    }, [refresh]),
  );

  async function showMore() {
    if (state.status !== "ready" || state.next === null || state.more === "busy") return;
    const { items, next } = state;
    setState({ status: "ready", items, next, more: "busy" });
    try {
      const { page } = await fetchPage(participantId, next);
      setState(
        page
          ? { status: "ready", items: mergePages(items, page.items), next: page.next, more: "idle" }
          : { status: "ready", items, next, more: "failed" },
      );
    } catch {
      setState({ status: "ready", items, next, more: "failed" });
    }
  }

  // Owners only (the server says 403 to anyone else). The shown group changes only when the server agrees.
  async function setGroup(groupId: string): Promise<GroupOutcome> {
    try {
      const { error, response } = await api.PUT("/participants/{participant_id}/group", {
        params: { path: { participant_id: participantId } },
        body: { group_id: groupId },
      });
      if (response.ok) {
        setPerson((p) => (p ? { ...p, group_id: groupId } : p));
        return "ok";
      }
      return groupOutcome(response.status, (error as { detail?: unknown } | undefined)?.detail);
    } catch {
      return "unreachable";
    }
  }

  const retry = () => {
    setState({ status: "loading" });
    refresh();
  };

  return { ...state, person, refresh, retry, showMore, setGroup };
}
