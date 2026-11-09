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
    # Outgoing mail. The defaults are the local Mailpit from `docker compose up -d`, so dev and CI
    # need nothing; production sets all three to its provider.
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    email_from: str = "Aretigo <no-reply@aretigo.local>"
    # Where the link in an invite email opens: the app's own address (a deep link) by default.
    # The token is added as `?token=...`; point this at a web page instead if one is ever needed.
    invite_link_base: str = "aretigo://invite"
    # Same idea for the password-reset email; the token is added as `?token=...`.
    reset_link_base: str = "aretigo://reset-password"
    # And for the mail that confirms a new email address (step 58b).
    email_change_link_base: str = "aretigo://confirm-email"
    # The legal documents people agree to when they join (step 55): the pages live online, one source of
    # truth, and the app only links to them. Change the text there, then change `legal_version` here:
    # older sign-ups keep the version they agreed to, new ones must agree to the current one.
    legal_version: str = "2026-11-draft"
    terms_url: str = "https://example.com/terms"
    privacy_url: str = "https://example.com/privacy"


@lru_cache
def get_settings() -> Settings:
    return Settings()
