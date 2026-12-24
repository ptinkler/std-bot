"""Erasing a member from a database: the live one or a backup of it.

A backup may be older than the current schema, so only the tables and columns it has are touched.
"""

import json

from sqlalchemy import Connection, Engine, delete, inspect, select, update

from std_bot.database.tables import MemberPreferenceRow, PollRow, RecurringPollRow
from std_bot.domain.poll import NOBODY
from std_bot.storage.polls import decode_poll, encode_poll


def _erase_from_polls(connection: Connection, user_id: int) -> None:
    for msg_id, data in connection.execute(select(PollRow.msg_id, PollRow.data)).all():
        poll = decode_poll(data)
        if poll.forget(user_id):
            connection.execute(update(PollRow).where(PollRow.msg_id == msg_id).values(data=encode_poll(poll)))


def _erase_from_recurring(connection: Connection, user_id: int, columns: set[str]) -> None:
    table = RecurringPollRow
    connection.execute(update(table).where(table.creator_id == user_id).values(creator_id=NOBODY))
    if table.expected_respondents.key not in columns:
        return
    for config_id, stored in connection.execute(select(table.id, table.expected_respondents)).all():
        expected: list[int] = json.loads(stored) if stored else []
        if user_id in expected:
            others = json.dumps([other for other in expected if other != user_id])
            connection.execute(update(table).where(table.id == config_id).values(expected_respondents=others))


def erase_member(engine: Engine, user_id: int) -> None:
    """Remove every trace of a member: settings, answers, places on expected lists and polls they created."""
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    recurring = RecurringPollRow.__tablename__
    columns = {column["name"] for column in inspector.get_columns(recurring)} if recurring in tables else set[str]()
    with engine.begin() as connection:
        # Overwrite deleted content instead of leaving it in the file's free space.
        connection.exec_driver_sql("PRAGMA secure_delete = ON")
        if MemberPreferenceRow.__tablename__ in tables:
            connection.execute(delete(MemberPreferenceRow).where(MemberPreferenceRow.user_id == user_id))
        if PollRow.__tablename__ in tables:
            _erase_from_polls(connection, user_id)
        if columns:
            _erase_from_recurring(connection, user_id, columns)
