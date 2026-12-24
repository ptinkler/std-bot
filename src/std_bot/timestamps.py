"""Date labels for polls.

A candidate date is stored as midnight UTC. If the poll has a usual start time, the date is shown at that time.
Otherwise it needs care: Discord shows timestamps in each viewer's own timezone, where midnight UTC
is still the evening before anywhere west of UTC, so dates are displayed as midday UTC: the same day from UTC-12 to
just short of UTC+12.
"""

from datetime import UTC, datetime, timedelta

from std_bot.domain.poll import PollData

MIDDAY = int(timedelta(hours=12).total_seconds())


def date_label(timestamp: int) -> str:
    """Return a short plain label such as "Tue, Nov 3", for buttons and menus, which cannot show Discord timestamps."""
    moment = datetime.fromtimestamp(timestamp, tz=UTC)
    return moment.strftime(f"%a, %b {moment.day}")


def format_day(timestamp: int) -> str:
    """Return the weekday plus Discord's localised date markup."""
    weekday = datetime.fromtimestamp(timestamp, tz=UTC).strftime("%A")
    return f"{weekday}, <t:{timestamp + MIDDAY}:D>"


def format_candidate(poll: PollData, index: int) -> str:
    """Return a poll's date as Discord markup: at its usual start time if known, else just the day."""
    date = poll.dates[index]
    return f"<t:{poll.usual_start.on(date)}:F>" if poll.usual_start else format_day(date)


def format_date(timestamp: int) -> str:
    """Return the weekday plus Discord's localised date and relative-time markup."""
    return f"{format_day(timestamp)} (<t:{timestamp + MIDDAY}:R>)"
