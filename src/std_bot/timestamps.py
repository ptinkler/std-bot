"""Date labels for polls.

A candidate date is stored as midnight UTC. Discord shows timestamps in each viewer's own timezone, where midnight UTC
is still the evening before anywhere west of UTC, so dates are displayed as midday UTC: the same day from UTC-12 to
just short of UTC+12.
"""

from datetime import UTC, datetime, timedelta

MIDDAY = int(timedelta(hours=12).total_seconds())


def date_label(timestamp: int) -> str:
    """Return a short plain label such as "Tue, Nov 3", for buttons and menus, which cannot show Discord timestamps."""
    moment = datetime.fromtimestamp(timestamp, tz=UTC)
    return moment.strftime(f"%a, %b {moment.day}")


def format_day(timestamp: int) -> str:
    """Return the weekday plus Discord's localised date markup."""
    weekday = datetime.fromtimestamp(timestamp, tz=UTC).strftime("%A")
    return f"{weekday}, <t:{timestamp + MIDDAY}:D>"


def format_date(timestamp: int) -> str:
    """Return the weekday plus Discord's localised date and relative-time markup."""
    return f"{format_day(timestamp)} (<t:{timestamp + MIDDAY}:R>)"
