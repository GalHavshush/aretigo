import { useFocusEffect } from "expo-router";
import { useCallback, useRef, useState } from "react";

import { api } from "@/api/client";

import { toCounts, type Counts } from "./attendance-counts";

/**
 * The numbers of every class starting in [from, to), by class id (staff only: a member gets 403).
 * One request for the whole window; if it fails the screen keeps what it had. It loads when the
 * screen comes into view (the first time too, and on the way back from a class page where a roll
 * call may have changed) and when `refresh` is called.
 */
export function useAttendanceCounts(from: number, to: number) {
  const [counts, setCounts] = useState<Record<string, Counts>>({});
  const latest = useRef(0); // only the newest request may set the numbers

  const refresh = useCallback(async () => {
    const mine = ++latest.current;
    try {
      const { data } = await api.GET("/attendance-counts", {
        params: { query: { from: new Date(from).toISOString(), to: new Date(to).toISOString() } },
      });
      if (data && mine === latest.current) setCounts(Object.fromEntries(data.map((c) => [c.session_id, toCounts(c)])));
    } catch {
      // keep what is on screen
    }
  }, [from, to]);

  useFocusEffect(
    useCallback(() => {
      void refresh();
    }, [refresh]),
  );
  return { counts, refresh };
}
