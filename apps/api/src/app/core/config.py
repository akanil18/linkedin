from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# One env file for the whole repo: infra/.env (also read by docker compose).
ENV_FILE = Path(__file__).resolve().parents[5] / "infra" / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILE, env_ignore_empty=True, extra="ignore", populate_by_name=True
    )

    app_env: Literal["dev", "test", "prod"] = "dev"
    database_url: str
    redis_url: str
    master_key: str
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_user: str = ""
    smtp_password: str = ""
    from_: str = Field("no-reply@localhost", alias="smtp_from")
    public_base_url: str = "http://localhost:3000"
    google_client_id: str | None = None
    google_client_secret: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
