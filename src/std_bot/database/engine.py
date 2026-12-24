"""The SQLAlchemy engine and sessions.

SQLCipher, an SQLite that can encrypt its files, opens every database. Without a key it reads and writes plain SQLite.
"""

from functools import cache
from importlib import import_module
from pathlib import Path
from typing import Protocol

from sqlalchemy import Engine, NullPool, Pool, create_engine, event
from sqlalchemy.orm import Session

from std_bot.config import database_key, database_path

# Loaded by name because the package has no type information.
SQLCIPHER = import_module("sqlcipher3.dbapi2")


class _Connection(Protocol):
    """The part of a database connection used here."""

    def execute(self, sql: str, /) -> object:
        """Run one statement."""
        ...


def raw_key(key: str) -> str:
    """Return a hexadecimal key the way SQLCipher expects a key it should use as it is."""
    return f"x'{key}'"


def make_engine(path: Path, key: str | None, *, poolclass: type[Pool] | None = None) -> Engine:
    """Return an engine for a database file, encrypted if there is a key."""
    engine = create_engine(
        f"sqlite:///{path}", module=SQLCIPHER, connect_args={"check_same_thread": False}, poolclass=poolclass
    )
    if key is not None:

        def unlock(connection: _Connection, _record: object) -> None:
            connection.execute(f'PRAGMA key = "{raw_key(key)}"')

        event.listen(engine, "connect", unlock)
    return engine


def make_file_engine(path: Path) -> Engine:
    """Return an engine that keeps no connection open, for a file that is only visited, such as a backup."""
    return make_engine(path, database_key(), poolclass=NullPool)


@cache
def get_engine() -> Engine:
    """Return the engine for the configured database, created on first use."""
    return make_engine(database_path(), database_key())


def open_session() -> Session:
    """Open a session on the shared engine; use it as a context manager."""
    return Session(get_engine())
