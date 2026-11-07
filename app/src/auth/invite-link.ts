import { api } from "@/api/client";
import type { components } from "@/api/schema";

import { acceptOutcome, type AcceptFailure } from "./invite-accept";

export type InvitePreview = components["schemas"]["PreviewOut"];
export type PreviewResult = { kind: "ok"; preview: InvitePreview } | { kind: "dead" } | { kind: "unreachable" } | { kind: "error" };
export type AcceptResult = { ok: true; access: string; refresh: string } | { ok: false; outcome: AcceptFailure };

/** What the link is for (studio, role, email, whether it has an account); nothing is changed. */
export async function previewInvite(token: string): Promise<PreviewResult> {
  try {
    const { data, error, response } = await api.POST("/invites/preview", { body: { token } });
    if (data) return { kind: "ok", preview: data };
    const detail = (error as { detail?: unknown } | undefined)?.detail;
    return response.status === 404 && detail === "invite_not_found" ? { kind: "dead" } : { kind: "error" };
  } catch {
    return { kind: "unreachable" };
  }
}

/** Uses the link up: joins the studio, records the legal version agreed to, and returns login tokens. `name` is only for a new account. */
export async function acceptInvite(token: string, password: string, legalVersion: string, name?: string): Promise<AcceptResult> {
  try {
    const { data, error, response } = await api.POST("/invites/accept", {
      body: { token, password, legal_version: legalVersion, name: name?.trim() || null },
    });
    if (data) return { ok: true, access: data.access_token, refresh: data.refresh_token };
    return { ok: false, outcome: acceptOutcome(response.status, (error as { detail?: unknown } | undefined)?.detail) };
  } catch {
    return { ok: false, outcome: "unreachable" };
  }
}
