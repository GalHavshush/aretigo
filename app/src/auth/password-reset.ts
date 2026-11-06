import { api } from "@/api/client";

import { resetOutcome, type ResetOutcome } from "./password";

/**
 * Asks for a reset link. The server answers 202 whether or not the address has an account, so a
 * `true` only means "the request reached it": the screen must not say more than that.
 */
export async function requestReset(email: string): Promise<boolean> {
  try {
    const { response } = await api.POST("/auth/password-reset/request", { body: { email: email.trim() } });
    return response.ok;
  } catch {
    return false;
  }
}

/** Sets the new password with the token from the emailed link. It never signs anyone in. */
export async function confirmReset(token: string, password: string): Promise<ResetOutcome> {
  try {
    const { error, response } = await api.POST("/auth/password-reset/confirm", { body: { token, password } });
    if (response.ok) return "ok";
    return resetOutcome(response.status, (error as { detail?: unknown } | undefined)?.detail);
  } catch {
    return "unreachable";
  }
}
