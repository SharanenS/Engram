"""Explicit application configuration; privileged validation .env is not loaded."""

import os
from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    environment: Literal["development", "test", "production"] = "development"
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1024, le=65535)
    cors_origins: tuple[str, ...] = ("http://localhost:3000", "http://127.0.0.1:3000")

    @field_validator("cors_origins")
    @classmethod
    def validate_origins(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        for value in values:
            parsed = urlsplit(value)
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.hostname
                or parsed.username
                or parsed.password
                or parsed.query
                or parsed.fragment
                or parsed.path
                or "*" in value
            ):
                raise ValueError("CORS origins must be exact HTTP(S) origins")
        return values

    @model_validator(mode="after")
    def production_origins(self) -> Self:
        if self.environment == "production" and any(
            not origin.startswith("https://") for origin in self.cors_origins
        ):
            raise ValueError("Production CORS origins require HTTPS")
        return self

    @classmethod
    def from_environment(cls) -> Self:
        values: dict[str, object] = {}
        for field in ("environment", "host", "port"):
            value = os.environ.get("ENGRAM_" + field.upper())
            if value is not None:
                values[field] = value
        origins = os.environ.get("ENGRAM_CORS_ORIGINS")
        if origins is not None:
            values["cors_origins"] = tuple(x.strip() for x in origins.split(",") if x.strip())
        return cls.model_validate(values)
