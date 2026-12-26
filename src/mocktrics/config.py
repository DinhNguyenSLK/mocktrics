"""Load settings explicitly at application boundaries."""

from pathlib import Path

from pydantic import AnyHttpUrl, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Runtime(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
        env_ignore_empty=True,
        allow_inf_nan=False,
    )
    mocktrics_runtime_dir: Path = Path(".runtime")
    app_grading_concurrency: int = Field(2, gt=0)


class ModelSettings(Runtime):
    openai_base_url: AnyHttpUrl
    openai_api_key: SecretStr = Field(min_length=1)
    flight_model: str = Field(min_length=1)
    model_timeout_seconds: float = Field(45, gt=0)
    model_input_cost_per_million_usd: float | None = Field(None, ge=0)
    model_output_cost_per_million_usd: float | None = Field(None, ge=0)

    @field_validator("openai_base_url")
    @classmethod
    def check_endpoint(cls, url: AnyHttpUrl) -> AnyHttpUrl:
        if url.username or url.password or url.query or url.fragment:
            raise ValueError("Use a base URL without credentials, query or fragment")
        if url.scheme != "https" and url.host not in {
            "localhost",
            "127.0.0.1",
            "[::1]",
        }:
            raise ValueError("HTTP is limited to local routers")
        return url

    def cost_usd(self, prompt: int, completion: int) -> float | None:
        input_price = self.model_input_cost_per_million_usd
        output_price = self.model_output_cost_per_million_usd
        if input_price is None or output_price is None:
            return None
        return (input_price * prompt + output_price * completion) / 1_000_000
