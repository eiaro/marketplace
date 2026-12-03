from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pytest

from marketplace.config.settings import (
    ConfigError,
    CredentialSource,
    load_config,
    parse_config,
    resolve_config_path,
    resolve_secret,
)
from tests.conftest import REPO_ROOT

BASE: dict[str, Any] = {
    "schema_version": 1,
    "inventree": {"url": "https://inventree.example.com/"},
    "stores": [{"id": "lectronz-main", "provider": "lectronz", "token_env": "LZ_TOKEN"}],
}


def with_changes(**changes: Any) -> dict[str, Any]:
    data = copy.deepcopy(BASE)
    data.update(changes)
    return data


def test_example_configuration_is_valid() -> None:
    config = load_config(REPO_ROOT / "config.example.toml")
    assert config.policy.mode == "read-only"
    assert config.stores[0].provider == "lectronz"


def test_defaults_are_read_only_and_normalise_url() -> None:
    config = parse_config(BASE)
    assert config.policy.mode == "read-only"
    assert config.inventree.url == "https://inventree.example.com"
    assert config.inventree.token_env == "MARKETPLACE_INVENTREE_TOKEN"


@pytest.mark.parametrize(
    "data",
    [
        with_changes(unexpected=True),
        with_changes(policy={"mode": "read-write"}),
        with_changes(policy={"provider_writes": True}),
        with_changes(schema_version=2),
        with_changes(inventree={"url": "https://x.example", "verify_tls": False}),
    ],
    ids=["unknown-top-level", "write-mode", "unknown-policy-key", "schema-version", "verify-off"],
)
def test_rejects_unknown_and_unsafe_settings(data: dict[str, Any]) -> None:
    with pytest.raises(ConfigError):
        parse_config(data)


@pytest.mark.parametrize(
    "url",
    [
        "ftp://inventree.example.com",
        "inventree.example.com",
        "https://user:pass@inventree.example.com",
        "https://inventree.example.com/?token=abc",
        "https://inventree.example.com/api/",
    ],
)
def test_rejects_invalid_inventree_urls(url: str) -> None:
    with pytest.raises(ConfigError):
        parse_config(with_changes(inventree={"url": url}))


def test_plain_http_requires_explicit_opt_in() -> None:
    with pytest.raises(ConfigError, match="plain http"):
        parse_config(with_changes(inventree={"url": "http://inventree:8000"}))
    config = parse_config(
        with_changes(inventree={"url": "http://inventree:8000", "allow_insecure_http": True})
    )
    assert config.inventree.url == "http://inventree:8000"


def test_rejects_duplicate_store_ids_and_shared_credentials() -> None:
    store = {"id": "a", "provider": "lectronz", "token_env": "T1"}
    with pytest.raises(ConfigError, match="duplicate store ids"):
        parse_config(with_changes(stores=[store, {**store, "token_env": "T2"}]))
    with pytest.raises(ConfigError, match="own credential"):
        parse_config(with_changes(stores=[store, {**store, "id": "b"}]))


def test_rejects_unknown_provider() -> None:
    with pytest.raises(ConfigError):
        parse_config(with_changes(stores=[{"id": "s", "provider": "tindie", "token_env": "T"}]))


def test_validation_error_does_not_echo_values() -> None:
    secret = "s3cr3t-token-value-0123456789"
    with pytest.raises(ConfigError) as info:
        parse_config(with_changes(inventree={"url": "https://x.example", "token": secret}))
    assert secret not in str(info.value)
    assert "inventree.token" in str(info.value)


def test_missing_and_malformed_files(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="not found"):
        load_config(tmp_path / "missing.toml")
    bad = tmp_path / "bad.toml"
    bad.write_text("schema_version = [", encoding="utf-8")
    with pytest.raises(ConfigError, match="not valid TOML"):
        load_config(bad)


def test_config_path_precedence() -> None:
    assert resolve_config_path(Path("cli.toml"), {"MARKETPLACE_CONFIG": "env.toml"}) == Path(
        "cli.toml"
    )
    assert resolve_config_path(None, {"MARKETPLACE_CONFIG": "env.toml"}) == Path("env.toml")
    assert resolve_config_path(None, {}) == Path("marketplace.toml")


def test_resolve_secret_from_env_and_file(tmp_path: Path) -> None:
    source = CredentialSource(token_env="MY_TOKEN")
    assert resolve_secret(source, {"MY_TOKEN": " abc \n"}).get_secret_value() == "abc"
    with pytest.raises(ConfigError, match="MY_TOKEN is not set"):
        resolve_secret(source, {})

    secret_file = tmp_path / "token"
    secret_file.write_text("from-file\n", encoding="utf-8")
    file_source = CredentialSource(token_env="MY_TOKEN", token_file=secret_file)
    # A configured file takes precedence over the environment variable.
    assert resolve_secret(file_source, {"MY_TOKEN": "env"}).get_secret_value() == "from-file"

    secret_file.write_text("  \n", encoding="utf-8")
    with pytest.raises(ConfigError, match="empty"):
        resolve_secret(file_source, {})
    with pytest.raises(ConfigError, match="cannot read"):
        resolve_secret(CredentialSource(token_env="X", token_file=tmp_path / "nope"), {})


def test_secret_repr_is_masked() -> None:
    secret = resolve_secret(CredentialSource(token_env="T"), {"T": "verysecret"})
    assert "verysecret" not in repr(secret)
    assert "verysecret" not in str(secret)
