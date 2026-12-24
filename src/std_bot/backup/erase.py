"""Applying an erasure to the backups, so that restoring one does not bring the data back."""

import logging
import os
from collections.abc import Callable
from pathlib import Path

from sqlalchemy import Engine, NullPool, create_engine
from sqlalchemy.exc import SQLAlchemyError

from std_bot.backup.files import list_backups

log = logging.getLogger(__name__)


def erase_from_backups(directory: Path, erase: Callable[[Engine], None]) -> int:
    """Run `erase` on every backup, keeping each file's date because that decides when the next one is due.

    Returns:
        How many backups could not be changed.
    """
    failed = 0
    for path in list_backups(directory):
        engine = create_engine(f"sqlite:///{path}", poolclass=NullPool)
        try:
            times = path.stat()
            erase(engine)
            os.utime(path, (times.st_atime, times.st_mtime))
        except (SQLAlchemyError, OSError, ValueError):
            log.exception("could not erase data from backup %s", path.name)
            failed += 1
    return failed
