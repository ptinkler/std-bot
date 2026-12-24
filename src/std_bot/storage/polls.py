"""Persistence of open polls."""

import json
from typing import TypedDict

from std_bot.database.engine import open_session
from std_bot.database.tables import PollRow
from std_bot.domain.poll import PollData, Reminder
from std_bot.domain.start_time import StartTime


class ReminderRecord(TypedDict):
    """A reminder as stored inside its poll."""

    msg_id: int
    resets_at: int
    user_ids: list[int]


class _PollCore(TypedDict):
    """The keys every stored poll has."""

    event_name: str
    description: str
    creator_id: int
    guild_id: int
    channel_id: int
    dates: list[int]
    votes: dict[str, list[int]]


class PollRecord(_PollCore):
    """A poll as written to the `polls.data` column."""

    cannot_attend: list[int]
    allow_cannot_attend: bool
    expected_respondent_ids: list[int]
    mention_role_id: int | None
    recurring_id: int | None
    usual_start_time: str | None
    usual_start_zone: str | None
    closed: bool
    scheduled: dict[str, int]
    answered_msg_id: int | None
    answered_by: int | None
    reminder: ReminderRecord | None
    set_aside: dict[str, list[int]]


class StoredPoll(_PollCore, total=False):
    """A poll as read back: rows written by older versions lack the newer keys."""

    cannot_attend: list[int]
    allow_cannot_attend: bool
    expected_respondent_ids: list[int]
    mention_role_id: int | None
    recurring_id: int | None
    usual_start_time: str | None
    usual_start_zone: str | None
    closed: bool
    scheduled: dict[str, int]
    answered_msg_id: int | None
    answered_by: int | None
    reminder: ReminderRecord | None
    set_aside: dict[str, list[int]]


def _encode_reminder(reminder: Reminder | None) -> ReminderRecord | None:
    if reminder is None:
        return None
    return ReminderRecord(msg_id=reminder.msg_id, resets_at=reminder.resets_at, user_ids=reminder.user_ids)


def encode_poll(poll: PollData) -> str:
    """Return a poll as the JSON stored in the `polls.data` column."""
    record = PollRecord(
        event_name=poll.event_name,
        description=poll.description,
        creator_id=poll.creator_id,
        guild_id=poll.guild_id,
        channel_id=poll.channel_id,
        dates=poll.dates,
        votes={str(index): sorted(voters) for index, voters in poll.votes.items()},
        cannot_attend=sorted(poll.cannot_attend),
        allow_cannot_attend=poll.allow_cannot_attend,
        expected_respondent_ids=poll.expected_respondent_ids,
        mention_role_id=poll.mention_role_id,
        recurring_id=poll.recurring_id,
        usual_start_time=poll.usual_start.text if poll.usual_start else None,
        usual_start_zone=poll.usual_start.zone if poll.usual_start else None,
        closed=poll.closed,
        scheduled={str(index): event_ts for index, event_ts in poll.scheduled.items()},
        answered_msg_id=poll.answered_msg_id,
        answered_by=poll.answered_by,
        reminder=_encode_reminder(poll.reminder),
        set_aside={str(user_id): indexes for user_id, indexes in poll.set_aside.items()},
    )
    return json.dumps(record)


def decode_poll(raw: str) -> PollData:
    """Rebuild a poll from its stored JSON."""
    record: StoredPoll = json.loads(raw)
    reminder = record.get("reminder")
    return PollData(
        event_name=record["event_name"],
        description=record["description"],
        creator_id=record["creator_id"],
        guild_id=record["guild_id"],
        channel_id=record["channel_id"],
        dates=record["dates"],
        votes={int(index): set(voters) for index, voters in record["votes"].items()},
        cannot_attend=set(record.get("cannot_attend", [])),
        allow_cannot_attend=record.get("allow_cannot_attend", True),
        expected_respondent_ids=record.get("expected_respondent_ids", []),
        mention_role_id=record.get("mention_role_id"),
        recurring_id=record.get("recurring_id"),
        usual_start=StartTime.from_text(record.get("usual_start_time"), record.get("usual_start_zone")),
        closed=record.get("closed", False),
        scheduled={int(index): event_ts for index, event_ts in record.get("scheduled", {}).items()},
        answered_msg_id=record.get("answered_msg_id"),
        answered_by=record.get("answered_by"),
        reminder=Reminder(**reminder) if reminder else None,
        set_aside={int(user_id): indexes for user_id, indexes in record.get("set_aside", {}).items()},
    )


def save_poll(msg_id: int, poll: PollData) -> None:
    """Insert or update the poll posted as message `msg_id`."""
    with open_session() as session:
        row = session.get(PollRow, msg_id)
        if row:
            row.data = encode_poll(poll)
        else:
            session.add(PollRow(msg_id=msg_id, data=encode_poll(poll)))
        session.commit()


def delete_poll(msg_id: int) -> None:
    """Delete a stored poll; does nothing if it is not there."""
    with open_session() as session:
        row = session.get(PollRow, msg_id)
        if row:
            session.delete(row)
            session.commit()


def load_polls() -> dict[int, PollData]:
    """Return every stored poll by message id."""
    with open_session() as session:
        return {row.msg_id: decode_poll(row.data) for row in session.query(PollRow)}
