"""Validated configuration (AGENTS.md section 11, ADR-0004).

Nonsecret settings come from a TOML file. Credentials come from environment variables or
mounted secret files and are never stored in the configuration file. Unknown keys are
rejected so that misspelled safety-sensitive settings cannot be silently ignored.
"""

from __future__ import annotations

import os
import tomllib
from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    ValidationError,
    field_validator,
    model_validator,
)

DEFAULT_CONFIG_PATH = Path("marketplace.toml")
CONFIG_PATH_ENV = "MARKETPLACE_CONFIG"

EnvVarName = Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9_]{0,127}$")]
StoreId = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,62}$")]


class ConfigError(Exception):
    """Configuration is missing, unreadable or invalid. Messages never contain secret values."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class TimeoutSettings(_Strict):
    connect: float = Field(default=5.0, gt=0, le=60)
    read: float = Field(default=30.0, gt=0, le=300)


class RetrySettings(_Strict):
    """Bounded retry policy for idempotent reads. Writes are never blindly retried."""

    max_attempts: int = Field(default=3, ge=1, le=10)
    backoff_base_seconds: float = Field(default=0.5, ge=0, le=30)
    backoff_max_seconds: float = Field(default=30.0, ge=0, le=600)
    max_retry_after_seconds: float = Field(default=120.0, ge=0, le=3600)


class HttpSettings(_Strict):
    timeouts: TimeoutSettings = TimeoutSettings()
    retry: RetrySettings = RetrySettings()


class CredentialSource(_Strict):
    """Where a credential is read from: a mounted file if configured, else an env variable."""

    token_env: EnvVarName
    token_file: Path | None = None


class InvenTreeSettings(_Strict):
    url: str
    token_env: EnvVarName = "MARKETPLACE_INVENTREE_TOKEN"  # noqa: S105 - env var name
    token_file: Path | None = None
    allow_insecure_http: bool = False
    ca_bundle: Path | None = None

    @field_validator("url")
    @classmethod
    def _validate_url(cls, value: str) -> str:
        parts = urlsplit(value.strip())
        if parts.scheme not in {"http", "https"} or not parts.hostname:
            raise ValueError("must be an absolute http(s) URL, e.g. https://inventree.example.com")
        if parts.username or parts.password:
            raise ValueError("must not contain credentials; use token_env or token_file")
        if parts.query or parts.fragment:
            raise ValueError("must not contain a query string or fragment")
        path = parts.path.rstrip("/")
        if path.endswith("/api"):
            raise ValueError("give the server base URL without the trailing /api path")
        return f"{parts.scheme}://{parts.netloc}{path}"

    @model_validator(mode="after")
    def _require_tls(self) -> InvenTreeSettings:
        if self.url.startswith("http://") and not self.allow_insecure_http:
            raise ValueError(
                "inventree.url uses plain http; use https, or set allow_insecure_http = true "
                "only for a trusted private network (the API token is sent in cleartext)"
            )
        return self

    @property
    def credential(self) -> CredentialSource:
        return CredentialSource(token_env=self.token_env, token_file=self.token_file)


class StoreSettings(_Strict):
    """One marketplace account. Credentials, mappings and checkpoints are scoped by `id`."""

    id: StoreId
    provider: Literal["lectronz"]
    enabled: bool = True
    token_env: EnvVarName
    token_file: Path | None = None

    @property
    def credential(self) -> CredentialSource:
        return CredentialSource(token_env=self.token_env, token_file=self.token_file)


class ExposureSettings(_Strict):
    """Stock exposure limit (ADR-0010). Above 100 deliberately over-commits physical stock."""

    max_percent: Decimal = Field(default=Decimal(100), gt=0, le=1000)


class PolicySettings(_Strict):
    """Write policy. No provider writes are implemented, so only read-only mode is accepted."""

    mode: Literal["read-only"] = "read-only"
    exposure: ExposureSettings = ExposureSettings()


class StorageSettings(_Strict):
    """Local integration state (ADR-0008). Contains no personal data (ADR-0009)."""

    path: Path = Path("marketplace.db")


class LoggingSettings(_Strict):
    level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    format: Literal["json", "text"] = "json"


class Config(_Strict):
    schema_version: Literal[1]
    inventree: InvenTreeSettings
    stores: tuple[StoreSettings, ...] = ()
    policy: PolicySettings = PolicySettings()
    storage: StorageSettings = StorageSettings()
    http: HttpSettings = HttpSettings()
    logging: LoggingSettings = LoggingSettings()

    @model_validator(mode="after")
    def _unique_scopes(self) -> Config:
        ids = [store.id for store in self.stores]
        duplicates = sorted({i for i in ids if ids.count(i) > 1})
        if duplicates:
            raise ValueError(f"duplicate store ids: {', '.join(duplicates)}")
        sources = [store.token_file or store.token_env for store in self.stores]
        if len(sources) != len(set(sources)):
            raise ValueError("each store must use its own credential (token_env/token_file)")
        return self


def resolve_config_path(cli_path: Path | None, environ: Mapping[str, str] | None = None) -> Path:
    """Precedence: --config option, then MARKETPLACE_CONFIG, then ./marketplace.toml."""
    env = os.environ if environ is None else environ
    if cli_path is not None:
        return cli_path
    if env.get(CONFIG_PATH_ENV):
        return Path(env[CONFIG_PATH_ENV])
    return DEFAULT_CONFIG_PATH


def _format_validation_error(error: ValidationError) -> str:
    # Deliberately omit the offending input values: they may contain pasted secrets.
    lines = []
    for item in error.errors():
        location = ".".join(str(part) for part in item["loc"]) or "<root>"
        lines.append(f"  {location}: {item['msg']}")
    return "invalid configuration:\n" + "\n".join(lines)


def parse_config(data: Mapping[str, object]) -> Config:
    try:
        return Config.model_validate(data)
    except ValidationError as error:
        raise ConfigError(_format_validation_error(error)) from None


def load_config(path: Path) -> Config:
    try:
        with path.open("rb") as handle:
            data = tomllib.load(handle)
    except FileNotFoundError:
        raise ConfigError(f"configuration file not found: {path}") from None
    except OSError as error:
        raise ConfigError(f"cannot read configuration file {path}: {error.strerror}") from None
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"configuration file {path} is not valid TOML: {error}") from None
    config = parse_config(data)
    if not config.storage.path.is_absolute():
        # Relative state paths are relative to the configuration file, not the working dir.
        storage = StorageSettings(path=path.resolve().parent / config.storage.path)
        config = config.model_copy(update={"storage": storage})
    return config


def resolve_secret(source: CredentialSource, environ: Mapping[str, str] | None = None) -> SecretStr:
    """Read a credential. A configured token_file takes precedence over token_env."""
    env = os.environ if environ is None else environ
    if source.token_file is not None:
        try:
            value = source.token_file.read_text(encoding="utf-8").strip()
        except OSError as error:
            raise ConfigError(
                f"cannot read secret file {source.token_file}: {error.strerror}"
            ) from None
        if not value:
            raise ConfigError(f"secret file {source.token_file} is empty")
        return SecretStr(value)
    value = env.get(source.token_env, "").strip()
    if not value:
        raise ConfigError(f"environment variable {source.token_env} is not set or empty")
    return SecretStr(value)
