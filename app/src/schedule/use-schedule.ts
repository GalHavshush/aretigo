import { useFocusEffect } from "expo-router";
import { useCallback, useEffect, useRef, useState } from "react";

import { api } from "@/api/client";
import type { components } from "@/api/schema";

import { groupLabels, type Group } from "./groups";

import { addDays, startOfWeek, type FirstDay } from "./time";

export type ScheduledSession = components["schemas"]["SessionListItem"];

const WEEK_DAYS = 7;

type State = {
  status: "loading" | "ready" | "error";
  sessions: ScheduledSession[]; // the shown week, earliest first
  classTypeNames: Record<string, string>;
  classTypeColours: Record<string, string>;
  classTypeGroups: Record<string, string[]>; // the names of the groups each class type is for; none = Everyone
  classTypeGroupIds: Record<string, string[]>; // the same as ids, for the staff filter
  groups: Group[]; // the studio's groups, for the staff filter
  offset: number; // the shown week, in weeks from the one we are in: -1 last week, 0 this week, 1 next week
  busy: "refresh" | "week" | null;
  error: boolean; // the last load failed (the screen keeps whatever it already has)
};

function empty(): State {
  return { status: "loading", sessions: [], classTypeNames: {}, classTypeColours: {}, classTypeGroups: {}, classTypeGroupIds: {}, groups: [], offset: 0, busy: null, error: false };
}

/** The studio's week `offset` weeks from the one we are in, as the instants [from, to). */
function weekWindow(offset: number, timezone: string, firstDay: FirstDay): [number, number] {
  const from = addDays(startOfWeek(Date.now(), timezone, firstDay), offset * WEEK_DAYS, timezone);
  return [from, addDays(from, WEEK_DAYS, timezone)];
}

async function fetchSessions(from: number, to: number): Promise<ScheduledSession[] | null> {
  try {
    const { data } = await api.GET("/sessions", {
      params: { query: { from: new Date(from).toISOString(), to: new Date(to).toISOString() } },
    });
    return data ?? null;
  } catch {
    return null;
  }
}

// Archived class types too: an old session may belong to one that has since been archived.
async function fetchClassTypes(): Promise<{
  names: Record<string, string>;
  colours: Record<string, string>;
  groups: Record<string, string[]>;
  groupIds: Record<string, string[]>;
  groupList: Group[];
} | null> {
  try {
    // The group names are a nicety: if they do not load, the rows just show no tags.
    const [types, groups] = await Promise.all([
      api.GET("/class-types", { params: { query: { include_archived: true } } }),
      api.GET("/groups").catch(() => ({ data: undefined })),
    ]);
    const data = types.data;
    return data
      ? {
          names: Object.fromEntries(data.map((c) => [c.id, c.name])),
          colours: Object.fromEntries(data.map((c) => [c.id, c.colour])),
          groups: Object.fromEntries(data.map((c) => [c.id, groupLabels(groups.data ?? [], c.group_ids)])),
          groupIds: Object.fromEntries(data.map((c) => [c.id, c.group_ids])),
          groupList: groups.data ?? [],
        }
      : null;
  } catch {
    return null;
  }
}

/**
 * The studio's sessions for one week at a time (seven days from `firstDay`, studio timezone): the week we are
 * in until `goToWeek` moves it. `refresh` goes back to this week, and runs again by itself when the first day
 * of the week changes.
 */
export function useSchedule(timezone: string, firstDay: FirstDay) {
  const [state, setState] = useState<State>(empty);
  const latest = useRef(state);
  useEffect(() => {
    latest.current = state;
  });
  const busy = useRef(false); // taps while a load is running are ignored

  const refresh = useCallback(async () => {
    if (busy.current) return;
    busy.current = true;
    const first = latest.current.status === "loading";
    if (!first) setState((s) => ({ ...s, busy: "refresh" }));
    const [from, to] = weekWindow(0, timezone, firstDay);
    const [sessions, types] = await Promise.all([fetchSessions(from, to), fetchClassTypes()]);
    busy.current = false;
    setState((s) =>
      sessions && types
        ? {
            status: "ready",
            sessions,
            classTypeNames: types.names,
            classTypeColours: types.colours,
            classTypeGroups: types.groups,
            classTypeGroupIds: types.groupIds,
            groups: types.groupList,
            offset: 0,
            busy: null,
            error: false,
          }
        : { ...s, status: s.status === "loading" ? "error" : s.status, busy: null, error: true },
    );
  }, [timezone, firstDay]);

  // The screen keeps the week it shows until the new one has arrived, so the strip and the list never disagree.
  const goToWeek = useCallback(
    async (change: -1 | 1) => {
      if (busy.current) return;
      busy.current = true;
      setState((s) => ({ ...s, busy: "week" }));
      const offset = latest.current.offset + change;
      const [from, to] = weekWindow(offset, timezone, firstDay);
      const sessions = await fetchSessions(from, to);
      busy.current = false;
      setState((s) => (sessions ? { ...s, sessions, offset, busy: null, error: false } : { ...s, busy: null, error: true }));
    },
    [timezone, firstDay],
  );

  useEffect(() => {
    refresh();
  }, [refresh]);

  // Coming back to the schedule (from creating a class, say) loads the shown week again, quietly: what is
  // on screen stays if the load fails.
  const reload = useCallback(async () => {
    if (busy.current || latest.current.status !== "ready") return;
    const [from, to] = weekWindow(latest.current.offset, timezone, firstDay);
    const [sessions, types] = await Promise.all([fetchSessions(from, to), fetchClassTypes()]);
    if (sessions && types)
      setState((s) => ({
        ...s,
        sessions,
        classTypeNames: types.names,
        classTypeColours: types.colours,
        classTypeGroups: types.groups,
        classTypeGroupIds: types.groupIds,
        groups: types.groupList,
      }));
  }, [timezone, firstDay]);
  useFocusEffect(
    useCallback(() => {
      reload();
    }, [reload]),
  );

  return {
    ...state,
    refresh,
    previousWeek: () => goToWeek(-1),
    nextWeek: () => goToWeek(1),
  };
}
