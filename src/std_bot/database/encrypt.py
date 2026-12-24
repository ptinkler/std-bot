"""Encrypting a database file that was written before a key was configured."""

import os
from contextlib import closing
from pathlib import Path

from sqlalchemy import NullPool, func, inspect, select, table

from std_bot.database.engine import SQLCIPHER, make_engine, raw_key

PLAIN_HEADER = b"SQLite format 3\x00"


class EncryptionError(RuntimeError):
    """The encrypted copy of a database does not match the original."""

    def __init__(self, path: Path) -> None:
        """Build the error for the database at `path`."""
        super().__init__(f"the encrypted copy of {path.name} is not complete; the original was left as it is")


def is_plain(path: Path) -> bool:
    """Return whether a file is an unencrypted SQLite database."""
    with path.open("rb") as file:
        return file.read(len(PLAIN_HEADER)) == PLAIN_HEADER


def _contents(path: Path, key: str | None) -> dict[str, int]:
    """Return the number of rows in each table, after checking the file is sound."""
    engine = make_engine(path, key, poolclass=NullPool)
    with engine.connect() as connection:
        if connection.exec_driver_sql("PRAGMA integrity_check").scalar() != "ok":
            raise EncryptionError(path)
        return {
            name: connection.scalar(select(func.count()).select_from(table(name))) or 0
            for name in inspect(connection).get_table_names()
        }


def encrypt_file(path: Path, key: str) -> None:
    """Replace a plain database with an encrypted copy, once the copy is known to be complete.

    The file keeps its date, which for a backup decides when the next one is due.
    """
    copy = path.with_suffix(".encrypting")
    copy.unlink(missing_ok=True)
    with closing(SQLCIPHER.connect(str(path))) as connection:
        connection.execute("ATTACH DATABASE ? AS encrypted KEY ?", (str(copy), raw_key(key)))
        connection.execute("SELECT sqlcipher_export('encrypted')").fetchall()
        connection.commit()
        connection.execute("DETACH DATABASE encrypted")
    if is_plain(copy) or _contents(copy, key) != _contents(path, None):
        copy.unlink()
        raise EncryptionError(path)
    before = path.stat()
    copy.chmod(before.st_mode)
    os.utime(copy, (before.st_atime, before.st_mtime))
    copy.replace(path)
