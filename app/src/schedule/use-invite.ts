import { api } from "@/api/client";

import { inviteBody, inviteOutcome, type InviteOutcome, type InviteRole } from "./invite";

/** Sends one invitation; the server judges it and the answer is an outcome the sheet words. */
export async function sendInvite(email: string, role: InviteRole, groupId: string): Promise<InviteOutcome> {
  try {
    const { error, response } = await api.POST("/invites", { body: inviteBody(email, role, groupId) });
    if (response.ok) return "ok";
    return inviteOutcome(response.status, (error as { detail?: unknown } | undefined)?.detail);
  } catch {
    return "unreachable";
  }
}
