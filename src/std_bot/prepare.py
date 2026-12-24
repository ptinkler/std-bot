"""Getting the database ready before the migrations and the bot start. Run as `python -m std_bot.prepare`."""

import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect
from sqlalchemy.exc import DatabaseError, SQLAlchemyError

from std_bot.backup.files import list_backups
from std_bot.backup.settings import backup_dir
from std_bot.config import database_key, database_path
from std_bot.database.encrypt import encrypt_file, is_plain
from std_bot.database.engine import SQLCIPHER, make_file_engine

log = logging.getLogger(__name__)

FIRST_REVISION = "7c2503d73cf3"
VERSION_TABLE = "alembic_version"


class UnreadableDatabaseError(RuntimeError):
    """The database cannot be opened with the configured key."""

    def __init__(self, path: Path) -> None:
        """Build the error for the database at `path`."""
        super().__init__(f"cannot read {path}: DB_KEY is missing or is not the key it was encrypted with")


def encrypt_existing(path: Path, key: str) -> None:
    """Encrypt the database and its backups if they are not yet; a damaged backup is reported and left alone."""
    if is_plain(path):
        encrypt_file(path, key)
        log.info("database encrypted")
    for backup in list_backups(backup_dir()):
        if not is_plain(backup):
            continue
        try:
            encrypt_file(backup, key)
            log.info("backup encrypted: %s", backup.name)
        except (SQLCIPHER.Error, SQLAlchemyError, OSError, RuntimeError):
            log.exception("could not encrypt backup %s, delete it by hand", backup.name)


def _has_version(path: Path) -> bool:
    try:
        return inspect(make_file_engine(path)).has_table(VERSION_TABLE)
    except DatabaseError as error:
        raise UnreadableDatabaseError(path) from error


def prepare(config: Config) -> None:
    """Encrypt what is still plain, check the key, and mark a database from before Alembic as such."""
    path = database_path()
    key = database_key()
    if key is None:
        log.warning("DB_KEY is not set: the database and its backups are not encrypted")
    if not path.exists():
        return
    if key is not None:
        encrypt_existing(path, key)
    if not _has_version(path):
        log.info("legacy database: stamping %s before the upgrade", FIRST_REVISION)
        command.stamp(config, FIRST_REVISION)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    prepare(Config("alembic.ini"))
