import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { Platform } from "react-native";

import { api, setAccessToken, setSessionExpiredListener, setTenantId } from "@/api/client";
import type { components } from "@/api/schema";

import { deleteOutcome, type DeleteOutcome } from "./delete-account";
import { demoLogin } from "./demo";
import { leaveOutcome, type LeaveOutcome } from "./leave-studio";
import { profileOutcome, type ProfileOutcome } from "./profile";
import { studioOutcome, type StudioChange, type StudioOutcome } from "@/studio/details";
import { clearTenantId, loadTenantId, saveTenantId } from "./tenant-id";
import { useLanguage } from "@/i18n/use-language";
import { forgetThisPhone, unregisterThisPhone } from "@/push/device";
import { clearTokens, loadTokens, saveTokens } from "./tokens";

type Me = components["schemas"]["MeResponse"];

export type Status = "loading" | "signedOut" | "signedIn";
// What a sign-in attempt can end in; the login screen turns each into a message.
export type SignInResult = "ok" | "invalid" | "unreachable" | "error";

// The studio the user is working in: who they are there, and what it has switched on.
export type Studio = {
  id: string;
  name: string;
  role: string;
  timezone: string;
  modules: string[];
  // who reads a class report's summary besides staff: members who attended it, or every member
  reportSummaryVisibility: "attendees" | "everyone";
  // who they are in this studio (what their timeline hangs on); null if the API names none
  participantId: string | null;
};
// What choosing a studio can end in; the picker turns a failure into a message.
export type SelectResult = "ok" | "unreachable" | "error";

type Session = {
  status: Status;
  user: Me | null;
  studio: Studio | null;
  selectStudio: (id: string) => Promise<SelectResult>;
  // Goes back to the studio chooser, still a member of the studio (not the same as `leaveForGood`).
  leaveStudio: () => Promise<void>;
  // Leaves the current studio for good (the account stays); on success the app is out of it.
  leaveForGood: () => Promise<LeaveOutcome>;
  signIn: (email: string, password: string) => Promise<SignInResult>;
  // Starts the session from tokens the API already handed out (accepting an invitation returns them).
  signInWithTokens: (access: string, refresh: string) => Promise<SignInResult>;
  signOut: () => Promise<void>;
  // Changes the name of the account; the screens that show it update at once.
  changeName: (name: string) => Promise<ProfileOutcome>;
  // Changes the password, confirmed with the current one. The server ends every other login and
  // hands this device a fresh pair of tokens, which are kept so the person stays signed in here.
  changePassword: (current: string, next: string) => Promise<ProfileOutcome>;
  // Owner only: saves the studio's name, timezone or modules; the screens that show them update at once.
  updateStudio: (change: StudioChange) => Promise<StudioOutcome>;
  // Deletes the account for good, confirmed with the password; on success the app is signed out.
  deleteAccount: (password: string) => Promise<DeleteOutcome>;
};

const SessionContext = createContext<Session | null>(null);

// "unauthorized": the server did not accept the token. "failed": no answer, or an error that is
// not about the token, so the stored session may still be good.
async function fetchMe(): Promise<Me | "unauthorized" | "failed"> {
  try {
    const { data, response } = await api.GET("/me");
    if (data) return data;
    return response.status === 401 ? "unauthorized" : "failed";
  } catch {
    return "failed";
  }
}

// Asks the API for the studio's details with the studio set as current, so the header is sent.
async function fetchStudio(me: Me, id: string): Promise<Studio | SelectResult> {
  const membership = me.memberships.find((m) => m.tenant.id === id);
  if (!membership) return "error";
  setTenantId(id);
  try {
    const { data } = await api.GET("/tenant");
    if (data) {
      return {
        id,
        name: data.name,
        role: membership.role,
        timezone: data.timezone,
        modules: data.modules,
        reportSummaryVisibility: data.report_summary_visibility,
        participantId: membership.participant_id,
      };
    }
  } catch {
    setTenantId(null);
    return "unreachable";
  }
  setTenantId(null);
  return "error";
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<Status>("loading");
  const [user, setUser] = useState<Me | null>(null);
  const [studio, setStudio] = useState<Studio | null>(null);
  const { language, loaded: languageLoaded } = useLanguage();

  // Right after we know who the user is: a single membership is chosen for them, otherwise the
  // studio used last time is picked again if they still belong to it. Failing that, the picker.
  const enterStudioAutomatically = useCallback(async (me: Me) => {
    let id = me.memberships.length === 1 ? me.memberships[0].tenant.id : null;
    if (!id) {
      const saved = await loadTenantId().catch(() => null);
      if (saved && me.memberships.some((m) => m.tenant.id === saved)) id = saved;
    }
    if (!id) return;
    const result = await fetchStudio(me, id);
    if (typeof result !== "string") setStudio(result);
  }, []);

  // A refresh the server refuses (the login was revoked, or the refresh token expired) ends the
  // session wherever it happens: back to the login screen.
  useEffect(() => {
    setSessionExpiredListener(() => {
      setUser(null);
      setStudio(null);
      setTenantId(null);
      setStatus("signedOut");
    });
    return () => setSessionExpiredListener(null);
  }, []);

  // Restore the session at app start: stored token, then ask the API who it belongs to.
  // A demo button of the website comes first: it replaces whoever was signed in, so switching roles is one click.
  useEffect(() => {
    let cancelled = false;
    (async () => {
      let me: Me | null = null;
      try {
        const demo = Platform.OS === "web" ? demoLogin(window.location.search) : null;
        if (demo) {
          await Promise.all([clearTokens(), clearTenantId()]);
          const { data } = await api.POST("/auth/login", { body: demo });
          if (data) await saveTokens({ access: data.access_token, refresh: data.refresh_token });
        }
        const tokens = await loadTokens();
        if (tokens) {
          setAccessToken(tokens.access);
          const result = await fetchMe();
          if (typeof result !== "string") me = result;
          // Only a rejected token ends the stored session. If the API simply cannot be reached
          // the tokens stay, so the next start can restore it.
          else if (result === "unauthorized") await clearTokens();
        }
      } catch {
        // secure storage unreadable: start signed out
      }
      if (cancelled) return;
      if (!me) setAccessToken(null);
      else await enterStudioAutomatically(me);
      if (cancelled) return;
      setUser(me);
      setStatus(me ? "signedIn" : "signedOut");
    })();
    return () => {
      cancelled = true;
    };
  }, [enterStudioAutomatically]);

  // The account's language (what emails and pushes are written in) follows the app's. Comparing the
  // two, rather than calling from the language setting, also covers a login and the restart that a
  // change of direction needs. A failure is silent: the next start compares again.
  const outdated = status === "signedIn" && languageLoaded && user !== null && user.locale !== language;
  useEffect(() => {
    if (!outdated) return;
    api
      .PATCH("/me", { body: { locale: language } })
      .then(({ data }) => {
        if (data) setUser((u) => (u?.id === data.id ? { ...u, locale: data.locale } : u));
      })
      .catch(() => {});
  }, [outdated, language]);

  const signInWithTokens = useCallback(async (access: string, refresh: string): Promise<SignInResult> => {
    try {
      await saveTokens({ access, refresh });
      setAccessToken(access);
      const me = await fetchMe();
      if (typeof me === "string") {
        setAccessToken(null);
        await clearTokens();
        return me === "failed" ? "unreachable" : "error";
      }
      await enterStudioAutomatically(me);
      setUser(me);
      setStatus("signedIn");
      return "ok";
    } catch {
      return "unreachable"; // fetch throws when there is no answer at all
    }
  }, [enterStudioAutomatically]);

  const signIn = useCallback(async (email: string, password: string): Promise<SignInResult> => {
    try {
      const { data, response } = await api.POST("/auth/login", { body: { email, password } });
      if (!data) return response.status === 401 || response.status === 422 ? "invalid" : "error";
      return await signInWithTokens(data.access_token, data.refresh_token);
    } catch {
      return "unreachable";
    }
  }, [signInWithTokens]);

  const selectStudio = useCallback(
    async (id: string): Promise<SelectResult> => {
      if (!user) return "error";
      const result = await fetchStudio(user, id);
      if (typeof result === "string") return result;
      await saveTenantId(id).catch(() => {}); // only a convenience: failing to remember is fine
      setStudio(result);
      return "ok";
    },
    [user],
  );

  const leaveStudio = useCallback(async () => {
    setTenantId(null);
    setStudio(null);
    await clearTenantId().catch(() => {});
  }, []);

  const signOut = useCallback(async () => {
    const tokens = await loadTokens().catch(() => null);
    // Still signed in here, so the server accepts the call: stop pushes to this phone. It waits a
    // couple of seconds at most, so signing out with no network is not held up.
    await unregisterThisPhone();
    // Sign out locally first: it must work with no network, and the screen should not wait.
    setAccessToken(null);
    setTenantId(null);
    await Promise.all([clearTokens().catch(() => {}), clearTenantId().catch(() => {})]);
    setUser(null);
    setStudio(null);
    setStatus("signedOut");
    if (tokens) {
      // Best effort: tell the server to end this login (revokes its refresh tokens).
      await api
        .POST("/auth/logout", { body: { refresh_token: tokens.refresh } })
        .catch(() => {});
    }
  }, []);

  const leaveForGood = useCallback(async (): Promise<LeaveOutcome> => {
    if (!user || !studio) return "error";
    try {
      const { error, response } = await api.DELETE("/members/me");
      if (!response.ok) {
        return leaveOutcome(response.status, (error as { detail?: unknown } | undefined)?.detail);
      }
    } catch {
      return "unreachable"; // fetch throws when there is no answer at all
    }
    // No other studio left: nothing to choose, so the way out is the sign-in screen.
    const memberships = user.memberships.filter((m) => m.tenant.id !== studio.id);
    if (memberships.length === 0) {
      await signOut();
      return "ok";
    }
    setUser({ ...user, memberships });
    await leaveStudio();
    return "ok";
  }, [user, studio, leaveStudio, signOut]);

  const changeName = useCallback(async (name: string): Promise<ProfileOutcome> => {
    try {
      const { data, error, response } = await api.PATCH("/me", { body: { name } });
      if (!response.ok || !data) return profileOutcome(response.status, (error as { detail?: unknown } | undefined)?.detail);
      setUser(data);
      return "ok";
    } catch {
      return "unreachable"; // fetch throws when there is no answer at all
    }
  }, []);

  const updateStudio = useCallback(async (change: StudioChange): Promise<StudioOutcome> => {
    try {
      const { data, error, response } = await api.PATCH("/tenant", { body: change });
      if (!response.ok || !data) return studioOutcome(response.status, (error as { detail?: unknown } | undefined)?.detail);
      setStudio((s) =>
        s
          ? { ...s, name: data.name, timezone: data.timezone, modules: data.modules, reportSummaryVisibility: data.report_summary_visibility }
          : s,
      );
      return "ok";
    } catch {
      return "unreachable";
    }
  }, []);

  const changePassword = useCallback(async (current: string, next: string): Promise<ProfileOutcome> => {
    try {
      const { data, error, response } = await api.PUT("/me/password", {
        body: { current_password: current, new_password: next },
      });
      if (!response.ok || !data) return profileOutcome(response.status, (error as { detail?: unknown } | undefined)?.detail);
      await saveTokens({ access: data.access_token, refresh: data.refresh_token });
      setAccessToken(data.access_token);
      return "ok";
    } catch {
      return "unreachable";
    }
  }, []);

  const deleteAccount = useCallback(async (password: string): Promise<DeleteOutcome> => {
    try {
      const { error, response } = await api.DELETE("/me", { body: { password } });
      if (!response.ok) {
        return deleteOutcome(response.status, (error as { detail?: unknown } | undefined)?.detail);
      }
    } catch {
      return "unreachable"; // fetch throws when there is no answer at all
    }
    // The server has erased the account and revoked every login of it, so there is nothing to
    // tell it again: only this device is left to clear, as in sign-out.
    await forgetThisPhone();
    setAccessToken(null);
    setTenantId(null);
    await Promise.all([clearTokens().catch(() => {}), clearTenantId().catch(() => {})]);
    setUser(null);
    setStudio(null);
    setStatus("signedOut");
    return "ok";
  }, []);

  const value = useMemo(
    () => ({ status, user, studio, selectStudio, leaveStudio, leaveForGood, signIn, signInWithTokens, signOut, changeName, changePassword, updateStudio, deleteAccount }),
    [status, user, studio, selectStudio, leaveStudio, leaveForGood, signIn, signInWithTokens, signOut, changeName, changePassword, updateStudio, deleteAccount],
  );
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): Session {
  const session = useContext(SessionContext);
  if (!session) throw new Error("useSession must be used inside <SessionProvider>");
  return session;
}
