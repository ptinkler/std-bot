"""Start times and how poll dates are shown with them."""

from datetime import UTC, datetime, time

import pytest

from std_bot.domain.start_time import StartTime
from std_bot.outcomes import describe_result
from std_bot.poll_text import date_text, hint_text
from tests.factories import make_poll


@pytest.mark.parametrize(
    ("zone", "month", "utc"),
    [("Europe/London", 1, (5, 19)), ("Europe/London", 7, (5, 18)), ("America/New_York", 1, (6, 0))],
)
def test_the_day_is_the_one_in_the_timezone(zone: str, month: int, utc: tuple[int, int]) -> None:
    """19:00 on the 5th follows daylight saving, and may be the 6th in UTC."""
    date = int(datetime(2026, month, 5, tzinfo=UTC).timestamp())
    moment = datetime.fromtimestamp(StartTime(time(19, 0), zone).on(date), tz=UTC)
    assert (moment.day, moment.hour) == utc


def test_stored_text_round_trips() -> None:
    """Rows without a start time give none."""
    start = StartTime(time(9, 5), "UTC")
    assert StartTime.from_text(start.text, start.zone) == start
    assert StartTime.from_text(None, None) is None


def test_poll_dates_use_the_usual_start_as_one_full_timestamp() -> None:
    """Discord then localises the weekday too, and hovering gives the real time."""
    date = int(datetime(2026, 12, 28, tzinfo=UTC).timestamp())
    poll = make_poll(dates=[date], votes={0: {10}}, usual_start=StartTime(time(19, 0), "Europe/London"))
    markup = f"<t:{date + 19 * 3600}:F>"
    assert date_text(poll, 0) == f"🟢 {markup}\n<@10>"
    assert markup in describe_result(poll)
    assert "times are the usual start" in hint_text(poll)
    assert "usual start" not in hint_text(make_poll())
