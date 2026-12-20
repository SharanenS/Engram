"""Explicit application configuration; privileged validation .env is not loaded."""

import os
from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)

    environment: Literal["development", "test", "production"] = "development"
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1024, le=65535)
    supabase_url: str = ""
    supabase_publishable_key: str = ""
    web_origin: str = "http://localhost:58240"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_from: str = ""
    prevention_enabled: bool = False
    prevention_ai_enabled: bool = False
    github_enabled: bool = False
    github_app_id: int = 0
    github_client_id: str = ""
    github_client_secret: SecretStr = SecretStr("")
    github_private_key_file: str = ""
    github_webhook_secret: SecretStr = SecretStr("")
    github_ingest_key: SecretStr = SecretStr("")
    graph_read_enabled: bool = False
    graph_extraction_enabled: bool = False
    graph_projection_enabled: bool = False
    neo4j_uri: str = ""
    neo4j_username: str = ""
    neo4j_password: SecretStr = SecretStr("")
    neo4j_database: str = ""
    neo4j_transport: Literal["routed", "direct", "https"] = "routed"
    ai_enabled: bool = False
    ai_free_tier_confirmed: bool = False
    gemini_api_key: SecretStr = SecretStr("")
    worker_email: str = ""
    worker_password: SecretStr = SecretStr("")
    cors_origins: tuple[str, ...] = ("http://localhost:3000", "http://127.0.0.1:3000")

    @model_validator(mode="after")
    def projection_credentials(self) -> Self:
        if self.neo4j_transport == "https" and not self.neo4j_database:
            raise ValueError("HTTPS graph transport requires an explicit database")
        if (self.graph_projection_enabled or self.graph_read_enabled) and not (
            self.neo4j_uri and self.neo4j_username and self.neo4j_password.get_secret_value()
        ):
            raise ValueError("Configure worker-only Aura credentials before enabling projection")
        return self

    @field_validator("smtp_port")
    @classmethod
    def validate_smtp_port(cls, value: int) -> int:
        if value not in {465, 587}:
            raise ValueError("SMTP requires TLS on port 465 or STARTTLS on port 587")
        return value

    @field_validator("supabase_url")
    @classmethod
    def validate_supabase_url(cls, value: str) -> str:
        if not value:
            return value
        parsed = urlsplit(value)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or not parsed.hostname.endswith(".supabase.co")
            or parsed.path
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
            or parsed.port
        ):
            raise ValueError("Supabase URL must be the exact HTTPS project origin")
        return value

    @field_validator("supabase_publishable_key")
    @classmethod
    def reject_privileged_key(cls, value: str) -> str:
        if value and not value.startswith("sb_publishable_"):
            raise ValueError("Use a Supabase publishable key, never a secret/service-role key")
        return value

    @field_validator("web_origin")
    @classmethod
    def validate_web_origin(cls, value: str) -> str:
        cls.validate_origins((value,))
        parsed = urlsplit(value)
        if parsed.scheme != "https" and parsed.hostname not in {"localhost", "127.0.0.1"}:
            raise ValueError("Public web origin requires HTTPS")
        return value

    @model_validator(mode="after")
    def smtp_configuration(self) -> Self:
        configured = (
            self.smtp_host,
            self.smtp_username,
            self.smtp_password.get_secret_value(),
            self.smtp_from,
        )
        if any(configured) and not all(configured):
            raise ValueError("SMTP configuration must be complete before email sending is enabled")
        if any("\r" in value or "\n" in value for value in configured):
            raise ValueError("Invalid SMTP configuration")
        if self.smtp_from and ("@" not in self.smtp_from or " " in self.smtp_from):
            raise ValueError("SMTP sender must be an email address")
        return self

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
        for field in (
            "environment",
            "host",
            "port",
            "supabase_url",
            "supabase_publishable_key",
            "web_origin",
            "smtp_host",
            "smtp_port",
            "smtp_username",
            "smtp_password",
            "smtp_from",
            "prevention_enabled",
            "prevention_ai_enabled",
            "github_enabled",
            "github_app_id",
            "github_client_id",
            "github_client_secret",
            "github_private_key_file",
            "github_webhook_secret",
            "github_ingest_key",
            "graph_read_enabled",
            "graph_extraction_enabled",
            "graph_projection_enabled",
            "neo4j_uri",
            "neo4j_username",
            "neo4j_password",
            "neo4j_database",
            "neo4j_transport",
            "ai_enabled",
            "ai_free_tier_confirmed",
            "gemini_api_key",
            "worker_email",
            "worker_password",
        ):
            value = os.environ.get("ENGRAM_" + field.upper())
            if value is not None:
                values[field] = value
        origins = os.environ.get("ENGRAM_CORS_ORIGINS")
        if origins is not None:
            values["cors_origins"] = tuple(x.strip() for x in origins.split(",") if x.strip())
        return cls.model_validate(values)
