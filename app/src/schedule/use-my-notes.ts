import { useCallback, useState } from "react";
import { useFocusEffect } from "expo-router";

import { api } from "@/api/client";

import { ownNotes, type OwnNote } from "./notes";

/** The notes shared with this person outside any class, read-only. A failed load shows nothing
 *  rather than an error: the classes below are the screen's job. */
export function useMyNotes(participantId: string): OwnNote[] {
  const [notes, setNotes] = useState<OwnNote[]>([]);

  useFocusEffect(
    useCallback(() => {
      api
        .GET("/participants/{participant_id}/notes", { params: { path: { participant_id: participantId } } })
        .then(({ data }) => data && setNotes(ownNotes(data as OwnNote[])))
        .catch(() => {});
    }, [participantId]),
  );
  return notes;
}
