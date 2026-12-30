from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    # Signs access tokens (HS256). Anyone holding it can mint tokens, so it never lives in git.
    jwt_secret: str
    # What the timer sends in `X-Cron-Secret` to call `POST /cron/tick` (step 67). Anyone holding it can
    # trigger the scheduled work, so it never lives in git.
    cron_secret: str
    # Expo's push service (step 68b). The URL is a setting so a test or a local check can point it at a
    # fake; the access token is only needed if the Expo project turned on "enhanced security".
    expo_push_url: str = "https://exp.host/--/api/v2/push/send"
    expo_access_token: str | None = None
    # Login rate limit (step 80a): this many failed logins for one email from one IP within the window
    # lock that pair out until the oldest failures age out of the window.
    login_max_failures: int = 10
    login_lockout_minutes: int = 15
    # Behind a proxy or tunnel the API sees the proxy's address. Name the header that carries the real
    # one (for example `CF-Connecting-IP` behind a Cloudflare Tunnel); leave unset when nothing sits in front.
    client_ip_header: str | None = None
    # Outgoing mail. The defaults are the local Mailpit from `docker compose up -d`, so dev and CI
    # need nothing; production sets them to its provider.
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    # Setting a user turns on encryption (STARTTLS, usually port 587) and the login. Empty means neither.
    smtp_user: str = ""
    smtp_password: str = ""
    email_from: str = "Aretigo <no-reply@aretigo.local>"
    # Where the link in an invite email opens: the app's own address (a deep link) by default.
    # The token is added as `?token=...`; point this at a web page instead if one is ever needed.
    invite_link_base: str = "aretigo://invite"
    # Same idea for the password-reset email; the token is added as `?token=...`.
    reset_link_base: str = "aretigo://reset-password"
    # And for the mail that confirms a new email address (step 58b).
    email_change_link_base: str = "aretigo://confirm-email"
    # The legal documents people agree to when they join (step 55): the pages live online, one source of
    # truth (`legal/` in the website's repo), and the app only links to them. Change the text there, then
    # change `legal_version` here: older sign-ups keep the version they agreed to, new ones must agree
    # to the current one.
    legal_version: str = "2026-12-demo"
    terms_url: str = "https://www.aretigo.com/legal/#terms"
    privacy_url: str = "https://www.aretigo.com/legal/#privacy"
    # The logins of the public demo, as a JSON list of emails. Everyone shares them, so nothing that would
    # lock the next visitor out is allowed on them (`refuse_if_demo` in deps.py). Empty outside the demo.
    demo_accounts: list[str] = []


@lru_cache
def get_settings() -> Settings:
    return Settings()
