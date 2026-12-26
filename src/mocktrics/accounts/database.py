"""PostgreSQL configuration for the application database only."""

from functools import lru_cache

import psycopg
from psycopg.rows import dict_row
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="APP_",
        env_file=".env",
        extra="ignore",
        env_ignore_empty=True,
        hide_input_in_errors=True,
    )
    host: str = "127.0.0.1"
    port: int = Field(55434, ge=1, le=65535)
    password: SecretStr = Field(min_length=1)
    web_origin: str = "http://localhost:3000"
    session_hours: int = Field(8, gt=0)
    recruitment_page_size: int = Field(25, gt=0)
    login_limit: int = Field(5, gt=0)
    login_window_minutes: int = Field(15, gt=0)

    def connect(self, *, owner_password: SecretStr | None = None):
        return psycopg.connect(
            host=self.host,
            port=self.port,
            dbname="mocktrics_app",
            user="app_owner" if owner_password else "mocktrics_app",
            password=(owner_password or self.password).get_secret_value(),
            row_factory=dict_row,
            connect_timeout=5,
        )


@lru_cache
def settings() -> Settings:
    return Settings()
