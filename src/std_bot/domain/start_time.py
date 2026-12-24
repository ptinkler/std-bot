"""A time of day in a timezone, as someone enters it for an event."""

from dataclasses import dataclass
from datetime import UTC, datetime, time
from typing import Self
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class StartTime:
    """When an event starts on its day.

    Attributes:
        at: Local time of day.
        zone: IANA timezone key `at` is in.
    """

    at: time
    zone: str

    @classmethod
    def from_text(cls, at: str | None, zone: str | None) -> Self | None:
        """Rebuild a stored start time from `text` and `zone`; None if either is missing."""
        return cls(time.fromisoformat(at), zone) if at and zone else None

    @property
    def text(self) -> str:
        """The time of day as "HH:MM"."""
        return self.at.strftime("%H:%M")

    def on(self, date_ts: int) -> int:
        """Return the unix timestamp of this time on a candidate date (midnight UTC timestamp)."""
        day = datetime.fromtimestamp(date_ts, tz=UTC).date()
        return int(datetime.combine(day, self.at, tzinfo=ZoneInfo(self.zone)).timestamp())
