import { login } from "@/storage";

// The studio chosen last time, so a restart does not ask again. Not a secret, but it is
// part of the login: cleared with the tokens at sign-out.
const KEY = "studio.tenantId";

export const saveTenantId = (id: string): Promise<void> => login.set(KEY, id);
export const loadTenantId = (): Promise<string | null> => login.get(KEY);
export const clearTenantId = (): Promise<void> => login.remove(KEY);
