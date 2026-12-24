"""Settings read from the environment."""

import os
import re
from pathlib import Path

DEFAULT_DB_PATH = "/data/polls.db"

PRIVACY_POLICY_URL = "https://github.com/ptinkler/std-bot/blob/main/PRIVACY.md"


_KEY = re.compile(r"[0-9a-fA-F]{64}")


class InvalidKeyError(RuntimeError):
    """DB_KEY is set but cannot be a key."""

    def __init__(self) -> None:
        """Build the error with its fixed message, which must not contain the key."""
        super().__init__("DB_KEY must be 64 hexadecimal characters; make one with: openssl rand -hex 32")


class MissingTokenError(RuntimeError):
    """DISCORD_TOKEN is not set."""

    def __init__(self) -> None:
        """Build the error with its fixed message."""
        super().__init__("DISCORD_TOKEN environment variable not found")


def discord_token() -> str:
    """Return the bot token, or raise if it is not configured."""
    token = os.getenv("DISCORD_TOKEN")
    if token is None:
        raise MissingTokenError
    return token


def database_path() -> Path:
    """Return where the SQLite database lives."""
    return Path(os.getenv("DB_PATH", DEFAULT_DB_PATH))


def database_key() -> str | None:
    """Return the key the database and its backups are encrypted with, or None if they are not."""
    key = os.getenv("DB_KEY", "").strip()
    if key and not _KEY.fullmatch(key):
        raise InvalidKeyError
    return key or None
