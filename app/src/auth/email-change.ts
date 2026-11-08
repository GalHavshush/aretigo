import { api } from "@/api/client";

import { profileOutcome, type ProfileOutcome } from "./profile";

/** Asks for a link to the new address. "ok" means the mail was sent; the email itself changes only when the link is opened. */
export async function requestEmailChange(newEmail: string, currentPassword: string): Promise<ProfileOutcome> {
  try {
    const { error, response } = await api.POST("/me/email", {
      body: { current_password: currentPassword, new_email: newEmail.trim() },
    });
    if (response.ok) return "ok";
    return profileOutcome(response.status, (error as { detail?: unknown } | undefined)?.detail);
  } catch {
    return "unreachable";
  }
}

/** Confirms the change with the token from the emailed link. The server ends every login of the account, this one included. */
export async function confirmEmailChange(token: string): Promise<ProfileOutcome> {
  try {
    const { error, response } = await api.POST("/me/email/confirm", { body: { token } });
    if (response.ok) return "ok";
    return profileOutcome(response.status, (error as { detail?: unknown } | undefined)?.detail);
  } catch {
    return "unreachable";
  }
}
