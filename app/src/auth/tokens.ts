import { login } from "@/storage";

const ACCESS = "studio.accessToken";
const REFRESH = "studio.refreshToken";

export type Tokens = { access: string; refresh: string };

export async function saveTokens(tokens: Tokens): Promise<void> {
  await login.set(ACCESS, tokens.access);
  await login.set(REFRESH, tokens.refresh);
}

export async function loadTokens(): Promise<Tokens | null> {
  const [access, refresh] = await Promise.all([login.get(ACCESS), login.get(REFRESH)]);
  return access && refresh ? { access, refresh } : null;
}

export async function clearTokens(): Promise<void> {
  await Promise.all([login.remove(ACCESS), login.remove(REFRESH)]);
}
