// The shared logins of the hosted demo. They are public (the website shows them) and the API protects them (`DEMO_ACCOUNTS`).
const PASSWORD = "showcase-pass";
const EMAILS: Record<string, string> = {
  "en-owner": "larkspur-owner",
  "en-coach": "priya@larkspur.example",
  "en-member": "maya.marsh@example.com",
  "he-owner": "galim-owner",
  "he-coach": "michal@galim.example.org",
  "he-member": "hila.cohen@example.org",
};

/**
 * The login the website's buttons ask for with `?lang=en&demo=coach`, or null.
 * The address names only the role, so a link cannot sign anyone in to an account that is not on this list.
 */
export function demoLogin(search: string): { email: string; password: string } | null {
  const params = new URLSearchParams(search);
  const email = EMAILS[`${params.get("lang")}-${params.get("demo")}`];
  return email ? { email, password: PASSWORD } : null;
}
