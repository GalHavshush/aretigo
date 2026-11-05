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


@lru_cache
def get_settings() -> Settings:
    return Settings()
