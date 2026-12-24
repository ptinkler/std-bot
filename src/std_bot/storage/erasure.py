"""Erasing members and servers from a database: the live one or a backup of it.

A backup may be older than the current schema, so only the tables and columns it has are touched.
"""

import json
from collections.abc import Generator
from contextlib import contextmanager

from sqlalchemy import Connection, Engine, delete, inspect, select, update

from std_bot.database.tables import Base, MemberPreferenceRow, PollRow, RecurringPollRow
from std_bot.domain.poll import NOBODY, PollData
from std_bot.storage.polls import decode_poll, encode_poll


@contextmanager
def _erasing(engine: Engine) -> Generator[Connection]:
    """Open a transaction that overwrites deleted content instead of leaving it in the file's free space."""
    with engine.begin() as connection:
        connection.exec_driver_sql("PRAGMA secure_delete = ON")
        yield connection


def _columns(connection: Connection, table: type[Base]) -> set[str]:
    """Return the columns a table has in this database; empty if the table does not exist."""
    inspector = inspect(connection)
    if not inspector.has_table(table.__tablename__):
        return set()
    return {column["name"] for column in inspector.get_columns(table.__tablename__)}


def _polls(connection: Connection, guild_id: int | None) -> list[tuple[int, PollData]]:
    """Return the stored polls by message id, of one server or of all."""
    if not _columns(connection, PollRow):
        return []
    rows = connection.execute(select(PollRow.msg_id, PollRow.data)).all()
    polls = [(msg_id, decode_poll(data)) for msg_id, data in rows]
    return [(msg_id, poll) for msg_id, poll in polls if guild_id in {None, poll.guild_id}]


def _erase_from_recurring(connection: Connection, user_id: int, guild_id: int | None) -> None:
    table = RecurringPollRow
    columns = _columns(connection, table)
    if not columns:
        return
    here = [table.guild_id == guild_id] if guild_id is not None else []
    connection.execute(update(table).where(table.creator_id == user_id, *here).values(creator_id=NOBODY))
    if table.expected_respondents.key not in columns:
        return
    for config_id, stored in connection.execute(select(table.id, table.expected_respondents).where(*here)).all():
        expected: list[int] = json.loads(stored) if stored else []
        if user_id in expected:
            others = json.dumps([other for other in expected if other != user_id])
            connection.execute(update(table).where(table.id == config_id).values(expected_respondents=others))


def erase_member_settings(engine: Engine, user_id: int) -> None:
    """Remove a member's saved timezone and start time."""
    with _erasing(engine) as connection:
        if _columns(connection, MemberPreferenceRow):
            connection.execute(delete(MemberPreferenceRow).where(MemberPreferenceRow.user_id == user_id))


def erase_member(engine: Engine, user_id: int, guild_id: int | None = None) -> None:
    """Remove a member's answers, places on expected lists and authorship, in one server.

    Without a server, removes them everywhere, together with the member's settings.
    """
    with _erasing(engine) as connection:
        for msg_id, poll in _polls(connection, guild_id):
            if poll.forget(user_id):
                connection.execute(update(PollRow).where(PollRow.msg_id == msg_id).values(data=encode_poll(poll)))
        _erase_from_recurring(connection, user_id, guild_id)
    if guild_id is None:
        erase_member_settings(engine, user_id)


def erase_guild(engine: Engine, guild_id: int) -> None:
    """Remove every poll and recurring poll of a server."""
    with _erasing(engine) as connection:
        for msg_id, _poll in _polls(connection, guild_id):
            connection.execute(delete(PollRow).where(PollRow.msg_id == msg_id))
        if _columns(connection, RecurringPollRow):
            connection.execute(delete(RecurringPollRow).where(RecurringPollRow.guild_id == guild_id))
