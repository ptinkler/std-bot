"""Encrypting the database and its backups."""

import os
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from std_bot.backup.runner import run_backup
from std_bot.backup.settings import backup_dir
from std_bot.bot import StdBot
from std_bot.config import InvalidKeyError, database_key, database_path
from std_bot.database.encrypt import is_plain
from std_bot.database.engine import get_engine, make_file_engine
from std_bot.prepare import UnreadableDatabaseError, prepare
from std_bot.storage.polls import load_polls, save_poll
from std_bot.ui.forget import forget_member
from tests.factories import make_poll

KEY = "ab" * 32
ROOT = Path(__file__).resolve().parent.parent
MEMBER = 987654321012345678


def _config() -> Config:
    config = Config()
    config.set_main_option("script_location", str(ROOT / "migrations"))
    return config


def _set_key(monkeypatch: pytest.MonkeyPatch, key: str) -> None:
    """Configure a key as a restart with it would."""
    get_engine().dispose()
    get_engine.cache_clear()
    monkeypatch.setenv("DB_KEY", key)


@pytest.fixture
def plain_backup() -> Path:
    """Store a poll in a plain, migrated database and back it up."""
    get_engine().dispose()
    database_path().unlink()
    command.upgrade(_config(), "head")
    save_poll(1, make_poll(votes={0: {MEMBER}}))
    backup = run_backup(backup_dir(), keep=7)
    os.utime(backup, (1000, 1000))
    return backup


def test_an_existing_database_and_its_backups_are_encrypted(
    plain_backup: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nothing is lost, nothing readable is left, and doing it again changes nothing."""
    before = load_polls()
    _set_key(monkeypatch, KEY)
    for _start in range(2):
        prepare(_config())
        command.upgrade(_config(), "head")
        assert load_polls() == before

    for path in (database_path(), plain_backup):
        assert not is_plain(path)
        assert str(MEMBER).encode() not in path.read_bytes()
    assert plain_backup.stat().st_mtime == 1000
    with make_file_engine(plain_backup).connect() as connection:
        assert connection.exec_driver_sql("SELECT msg_id FROM polls").all() == [(1,)]
    assert not list(database_path().parent.rglob("*.encrypting"))


async def test_encrypted_backups_can_be_written_and_erased(
    plain_backup: Path, bot: StdBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    """New backups are encrypted with the same key, and Forget Me reaches them."""
    _set_key(monkeypatch, KEY)
    prepare(_config())
    new = run_backup(backup_dir(), keep=7)
    assert not is_plain(new)
    bot.state.polls.update(load_polls())

    assert await forget_member(bot, MEMBER) == 0

    for path in (database_path(), new, plain_backup):
        with make_file_engine(path).connect() as connection:
            assert str(MEMBER) not in str(connection.exec_driver_sql("SELECT data FROM polls").all())


@pytest.mark.usefixtures("plain_backup")
@pytest.mark.parametrize("key", ["", "cd" * 32])
def test_a_missing_or_wrong_key_stops_the_start(monkeypatch: pytest.MonkeyPatch, key: str) -> None:
    """The bot must not start over with an empty database, and the file is not touched."""
    _set_key(monkeypatch, KEY)
    prepare(_config())
    content = database_path().read_bytes()
    _set_key(monkeypatch, key)
    with pytest.raises(UnreadableDatabaseError, match="DB_KEY"):
        prepare(_config())
    assert database_path().read_bytes() == content


def test_a_damaged_backup_does_not_stop_the_start(plain_backup: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """It is left as it is, and everything else is encrypted."""
    damaged = plain_backup.with_name("polls-20260101-000000.db")
    damaged.write_bytes(plain_backup.read_bytes()[:5000])
    _set_key(monkeypatch, KEY)
    prepare(_config())
    assert is_plain(damaged)
    assert not is_plain(plain_backup)
    assert not is_plain(database_path())


def test_without_a_key_everything_stays_plain(plain_backup: Path) -> None:
    """Encryption is optional; a new install without a database is fine too."""
    prepare(_config())
    assert is_plain(database_path())
    assert is_plain(plain_backup)
    database_path().unlink()
    prepare(_config())
    assert not database_path().exists()


def test_a_database_from_before_alembic_is_stamped() -> None:
    """The first release created its table without a version."""
    path = database_path()
    get_engine().dispose()
    path.unlink()
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("CREATE TABLE polls (msg_id INTEGER PRIMARY KEY, data VARCHAR NOT NULL)")
    prepare(_config())
    command.upgrade(_config(), "head")
    assert load_polls() == {}


@pytest.mark.parametrize("key", ["secret", "ab" * 31, "zz" * 32])
def test_a_malformed_key_is_refused_without_repeating_it(monkeypatch: pytest.MonkeyPatch, key: str) -> None:
    """A passphrase would silently be a different kind of key; the message ends up in logs."""
    monkeypatch.setenv("DB_KEY", key)
    with pytest.raises(InvalidKeyError) as error:
        database_key()
    assert key not in str(error.value)
