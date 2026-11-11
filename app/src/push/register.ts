// Telling the server about this phone's push token, and forgetting it again. The pieces that need
// the phone or the network come in as `deps`, so the logic can be tested without either.

export type RegisterDeps = {
  // False on a simulator: it has no push token.
  isDevice: boolean;
  // Expo's id for this app (from `eas init`); without it Expo cannot issue a token.
  projectId: string | undefined;
  platform: "ios" | "android";
  getToken: (projectId: string) => Promise<string>;
  // PUT /me/push-tokens; resolves true when the server accepted it.
  put: (token: string, platform: "ios" | "android") => Promise<boolean>;
  // Remembered so sign-out can tell the server which token to forget.
  remember: (token: string) => Promise<void>;
};

// "skipped": nothing to do on this phone (a simulator, or no project id yet). "failed": it should
// have worked and did not; the next launch tries again, and nothing in the app depends on it.
export type RegisterResult = "registered" | "skipped" | "failed";

export async function registerPushToken(deps: RegisterDeps): Promise<RegisterResult> {
  if (!deps.isDevice || !deps.projectId) return "skipped";
  try {
    const token = await deps.getToken(deps.projectId);
    if (!(await deps.put(token, deps.platform))) return "failed";
    await deps.remember(token);
    return "registered";
  } catch {
    return "failed"; // no network, or Expo refused to issue a token (no push rights for this build)
  }
}

export type UnregisterDeps = {
  recall: () => Promise<string | null>;
  // DELETE /me/push-tokens
  remove: (token: string) => Promise<void>;
  forget: () => Promise<void>;
};

// Best effort: if the server cannot be reached, the 68b rule covers it (a phone whose login is gone
// gets no push), so this never throws and always forgets the token here.
export async function unregisterPushToken(deps: UnregisterDeps): Promise<void> {
  try {
    const token = await deps.recall();
    if (token) await deps.remove(token);
  } catch {
    // ignored on purpose, see above
  } finally {
    await deps.forget().catch(() => {});
  }
}
