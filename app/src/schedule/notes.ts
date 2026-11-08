// The rules of the notes a coach writes about a person outside any class, kept apart from the
// screen so they can be tested. Every function that words something takes the translator `t` first.
import type { components } from "@/api/schema";
import type { Translator } from "@/i18n/translate";

export type StandaloneNote = components["schemas"]["StaffNote"];
export const MAX_NOTE_LENGTH = 5000; // the server's limit, the same as a note in a report

/** What `GET /participants/{id}/notes` returns, without the notes written inside a class report
 *  (those belong to the report; the server refuses to change them here). Newest first, as sent. */
export const standaloneNotes = (notes: StandaloneNote[]): StandaloneNote[] => notes.filter((n) => n.session_id === null);

/** Whether this person may edit or delete the note: a coach only their own, an owner any. The server
 *  decides in the end (`403 not_your_note`); this only hides buttons that would be refused. */
export const canChange = (role: string | undefined, note: StandaloneNote, myId: string | undefined): boolean =>
  role === "owner" || (role === "coach" && myId !== undefined && note.author_id === myId);

/** Whether the form can be sent: some text, and for an existing note something different from what it has. */
export function canSaveNote(body: string, shared: boolean, existing?: Pick<StandaloneNote, "body" | "shared_with_member">): boolean {
  const text = body.trim();
  if (text === "") return false;
  return !existing || text !== existing.body || shared !== existing.shared_with_member;
}

/** Who wrote it, as the card says: "You" for your own note, otherwise the name the server sent. */
export const authorLabel = (t: Translator, note: StandaloneNote, myId: string | undefined): string =>
  myId !== undefined && note.author_id === myId ? t("notes.you") : note.author_name;

export type NoteOutcome = "ok" | "notYours" | "gone" | "unreachable" | "error";

export function noteOutcome(status: number): NoteOutcome {
  if (status === 403) return "notYours"; // `not_your_note` (a member never gets this far: the screen is staff only)
  if (status === 404) return "gone"; // the note or the person is no longer there
  return "error";
}

/** The message under the form after a try; null when it worked. */
export function noteMessage(t: Translator, outcome: NoteOutcome): string | null {
  switch (outcome) {
    case "ok":
      return null;
    case "notYours":
      return t("notes.notYours");
    case "gone":
      return t("notes.gone");
    case "unreachable":
      return t("notes.unreachable");
    case "error":
      return t("notes.error");
  }
}

/** A note as the person it is about reads it. The server leaves the flag out for a member; on a staff
 *  member's own tab it is there and decides. */
export type OwnNote = Pick<StandaloneNote, "id" | "body" | "author_name" | "created_at"> & { session_id: string | null; shared_with_member?: boolean };

/** The notes to show a person about themselves outside a class: not those inside a class report (the
 *  class shows those), and never one marked private. Newest first, as sent. */
export const ownNotes = (notes: OwnNote[]): OwnNote[] => notes.filter((n) => n.session_id === null && n.shared_with_member !== false);
