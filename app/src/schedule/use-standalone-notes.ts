import { useCallback, useState } from "react";
import { useFocusEffect } from "expo-router";

import { api } from "@/api/client";

import { noteOutcome, standaloneNotes, type NoteOutcome, type StandaloneNote } from "./notes";

type State = { status: "loading" } | { status: "ready"; notes: StandaloneNote[] } | { status: "error" };

/** The notes written about a person outside any class (staff only: the server says 403 to a member).
 *  A write waits for the server's answer and the list changes only when it agrees. */
export function useStandaloneNotes(participantId: string) {
  const [state, setState] = useState<State>({ status: "loading" });
  const path = { participant_id: participantId };

  const refresh = useCallback(async () => {
    try {
      const { data } = await api.GET("/participants/{participant_id}/notes", { params: { path: { participant_id: participantId } } });
      // The member's shape has no author or flag; this hook is only mounted for staff, who get StaffNote.
      setState((s) => (data ? { status: "ready", notes: standaloneNotes(data as StandaloneNote[]) } : s.status === "ready" ? s : { status: "error" }));
    } catch {
      setState((s) => (s.status === "ready" ? s : { status: "error" }));
    }
  }, [participantId]);

  useFocusEffect(
    useCallback(() => {
      refresh();
    }, [refresh]),
  );

  async function add(body: string, shared: boolean): Promise<NoteOutcome> {
    try {
      const { data, response } = await api.POST("/participants/{participant_id}/notes", { params: { path }, body: { body, shared_with_member: shared } });
      if (response.ok && data) {
        setState((s) => (s.status === "ready" ? { status: "ready", notes: [data, ...s.notes] } : s)); // newest first
        return "ok";
      }
      if (response.status === 404) refresh();
      return noteOutcome(response.status);
    } catch {
      return "unreachable";
    }
  }

  async function change(noteId: string, body: string, shared: boolean): Promise<NoteOutcome> {
    try {
      const { data, response } = await api.PATCH("/participants/{participant_id}/notes/{note_id}", {
        params: { path: { ...path, note_id: noteId } },
        body: { body, shared_with_member: shared },
      });
      if (response.ok && data) {
        setState((s) => (s.status === "ready" ? { status: "ready", notes: s.notes.map((n) => (n.id === noteId ? data : n)) } : s));
        return "ok";
      }
      if (response.status === 404) refresh();
      return noteOutcome(response.status);
    } catch {
      return "unreachable";
    }
  }

  async function remove(noteId: string): Promise<NoteOutcome> {
    try {
      const { response } = await api.DELETE("/participants/{participant_id}/notes/{note_id}", { params: { path: { ...path, note_id: noteId } } });
      if (response.ok) {
        setState((s) => (s.status === "ready" ? { status: "ready", notes: s.notes.filter((n) => n.id !== noteId) } : s));
        return "ok";
      }
      if (response.status === 404) refresh();
      return noteOutcome(response.status);
    } catch {
      return "unreachable";
    }
  }

  return { ...state, add, change, remove, retry: () => { setState({ status: "loading" }); refresh(); } };
}
