// Where a tapped notification leads, decided from the `data` the API put on it (api/app/push.py).
// Free of native modules so it can be tested without a phone.

export type TapRoute = { pathname: "/session/[id]" | "/session/report/[id]"; params: { id: string } } | { pathname: "/" };

const CLASS_TYPES = new Set(["waitlist_promoted", "class_cancelled", "class_moved", "class_reminder"]);

// One class opens its page, several open the schedule (the tab at "/"), a report reminder opens the
// report form. Anything we do not know (an older or newer API, a malformed payload) is null: the app
// just opens as usual.
export function routeForPush(data: unknown): TapRoute | null {
  if (typeof data !== "object" || data === null) return null;
  const { type, session_id, session_ids } = data as Record<string, unknown>;
  if (type === "report_due") {
    return typeof session_id === "string" ? { pathname: "/session/report/[id]", params: { id: session_id } } : null;
  }
  if (typeof type !== "string" || !CLASS_TYPES.has(type)) return null;
  if (typeof session_id === "string") return { pathname: "/session/[id]", params: { id: session_id } };
  if (Array.isArray(session_ids) && session_ids.length > 0) return { pathname: "/" };
  return null;
}
