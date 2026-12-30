// The display rules of a person's timeline, kept apart from the screen so they can be tested.
// Every function that words something takes the translator `t` first.
import type { Translator } from "@/i18n/translate";

// One note as the timeline shows it. A member's notes have no `shared_with_member`: the server
// leaves the flag out for them, and the app shows what is there.
export type TimelineNote = {
  id: string;
  body: string;
  created_at: string;
  author_name: string;
  shared_with_member?: boolean;
};

export type TimelineEntry = {
  session_id: string;
  starts_at: string;
  class_type_name: string;
  status: string;
  booking: string | null;
  attended: boolean | null;
  summary: string | null;
  notes: TimelineNote[];
};

export type EntryStatus = "cancelled" | "attended" | "missed" | "upcoming" | "noRecord";

/**
 * What happened to this person in this class. A cancelled class is cancelled whatever else is
 * recorded; otherwise the recorded fact decides; with nothing recorded it is still ahead
 * (upcoming) or over with nobody having said (no record).
 */
export function entryStatus(entry: Pick<TimelineEntry, "status" | "attended" | "starts_at">, now: number): EntryStatus {
  if (entry.status === "cancelled") return "cancelled";
  if (entry.attended === true) return "attended";
  if (entry.attended === false) return "missed";
  return Date.parse(entry.starts_at) > now ? "upcoming" : "noRecord";
}

export function statusLabel(t: Translator, status: EntryStatus): string {
  switch (status) {
    case "cancelled":
      return t("common.cancelled");
    case "attended":
      return t("timeline.attended");
    case "missed":
      return t("timeline.missed");
    case "upcoming":
      return t("timeline.upcoming");
    case "noRecord":
      return t("timeline.noRecord");
  }
}

/** The pages loaded so far followed by a new one; a class already shown is not shown twice. */
export function mergePages(shown: TimelineEntry[], next: TimelineEntry[]): TimelineEntry[] {
  const seen = new Set(shown.map((e) => e.session_id));
  return [...shown, ...next.filter((e) => !seen.has(e.session_id))];
}

const RECENT = 32 * 24 * 60 * 60_000; // any calendar month, and the extra hour when clocks go back

/**
 * Whether the pages loaded so far are enough to open a screen with. Classes still ahead come first,
 * so one page may hold no past class at all: enough means back past the last month, or, for a
 * screen about one class, that class.
 */
export function loadedEnough(items: TimelineEntry[], now: number, sessionId?: string): boolean {
  if (sessionId) return items.some((e) => e.session_id === sessionId);
  const oldest = items[items.length - 1];
  return oldest !== undefined && Date.parse(oldest.starts_at) < now - RECENT;
}

/** The small line under a note: who wrote it, and for staff whether the member can read it. A
 * member's notes carry no flag, so theirs says only "From <name>". */
export function noteMeta(t: Translator, note: Pick<TimelineNote, "author_name" | "shared_with_member">): string {
  if (note.shared_with_member === undefined) return t("timeline.noteBy", { name: note.author_name });
  return t("timeline.noteMeta", {
    name: note.author_name,
    kind: t(note.shared_with_member ? "timeline.shared" : "timeline.staffOnly"),
  });
}

/** The notes a member may read: a member's own notes carry no flag (the server already left the
 * private ones out); on a staff member's own timeline the flag decides. */
export const sharedNotes = (entry: Pick<TimelineEntry, "notes">): TimelineNote[] =>
  entry.notes.filter((n) => n.shared_with_member !== false);
