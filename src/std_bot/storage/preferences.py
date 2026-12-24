"""What each member last entered when finalising, to fill the form in for them next time."""

from sqlalchemy import select

from std_bot.database.engine import open_session
from std_bot.database.tables import MemberPreferenceRow
from std_bot.domain.start_time import StartTime


def load_member_start(user_id: int) -> StartTime | None:
    """Return the start time and timezone a member last used, or None if they never finalised."""
    with open_session() as session:
        row = session.get(MemberPreferenceRow, user_id)
        return StartTime.from_text(row.start_time, row.timezone) if row else None


def save_member_start(user_id: int, start: StartTime) -> None:
    """Remember the start time and timezone a member used."""
    with open_session() as session:
        session.merge(MemberPreferenceRow(user_id=user_id, start_time=start.text, timezone=start.zone))
        session.commit()


def members_with_settings() -> list[int]:
    """Return the ids of the members whose start time and timezone are stored."""
    with open_session() as session:
        return list(session.scalars(select(MemberPreferenceRow.user_id)))
