import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

# Repository configs (registry seed, amendment links). The packaged app bundles them in M8.
CONFIG_DIR = Path(__file__).resolve().parents[4] / "configs"

DATA_DIR_ENV = "TXDS_DATA_DIR"
API_TOKEN_ENV = "TXDS_API_TOKEN"
MIN_TOKEN_LENGTH = 32


class ConfigurationError(Exception):
    pass


@dataclass(frozen=True)
class Settings:
    """Runtime paths. The data directory is always given explicitly: never a default inside the repository (docs/03)."""

    data_dir: Path

    @property
    def database_path(self) -> Path:
        return self.data_dir / "database" / "tx_datasets.db"

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def exports_dir(self) -> Path:
        return self.data_dir / "exports"

    @property
    def runner_lock_path(self) -> Path:
        return self.data_dir / "runner.lock"


def load_settings(env: Mapping[str, str] = os.environ) -> Settings:
    value = env.get(DATA_DIR_ENV, "").strip()
    if not value:
        raise ConfigurationError(f"{DATA_DIR_ENV} must be set to the absolute data directory")
    data_dir = Path(value)
    if not data_dir.is_absolute():
        raise ConfigurationError(f"{DATA_DIR_ENV} must be an absolute path, got {value!r}")
    return Settings(data_dir=data_dir)


def load_api_token(env: Mapping[str, str] = os.environ) -> str:
    """Per-launch bearer token from the desktop launcher (docs/11). Required for the API; never logged or stored."""
    token = env.get(API_TOKEN_ENV, "")
    if len(token) < MIN_TOKEN_LENGTH:
        raise ConfigurationError(f"{API_TOKEN_ENV} must be set to a random token of at least {MIN_TOKEN_LENGTH} characters")
    return token
