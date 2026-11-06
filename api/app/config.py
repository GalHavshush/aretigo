from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    # Signs access tokens (HS256). Anyone holding it can mint tokens, so it never lives in git.
    jwt_secret: str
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


@lru_cache
def get_settings() -> Settings:
    return Settings()
