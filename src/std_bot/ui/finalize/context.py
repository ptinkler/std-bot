"""What the steps of finalising a poll pass along."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import discord

from std_bot.bot import StdBot
from std_bot.domain.poll import PollData
from std_bot.domain.start_time import StartTime


@dataclass(frozen=True)
class FinalizeContext:
    """The poll being finalised.

    Attributes:
        bot: The running bot.
        poll: The poll.
        msg_id: Id of the poll's message.
        show_result: Re-renders the poll's messages after an event has been created.
    """

    bot: StdBot
    poll: PollData
    msg_id: int
    show_result: Callable[[StdBot, PollData, int], Awaitable[None]]


@dataclass(frozen=True)
class FormValues:
    """The form as it was filled in, before the time is checked.

    Attributes:
        date_index: Chosen date of the poll; None to preselect the best one.
        time_text: Start time as typed.
        zone: IANA timezone key; None if not chosen yet.
        voice_channel: Where the event takes place, if anywhere.
    """

    date_index: int | None = None
    time_text: str = ""
    zone: str | None = None
    voice_channel: discord.abc.Snowflake | None = None


@dataclass(frozen=True)
class EventChoice:
    """A checked choice, ready to become an event.

    Attributes:
        date_index: Chosen date of the poll.
        start: Start time on that date.
        voice_channel: Where the event takes place, if anywhere.
    """

    date_index: int
    start: StartTime
    voice_channel: discord.abc.Snowflake | None = None

    def event_ts(self, poll: PollData) -> int:
        """Return the unix timestamp the event starts at."""
        return self.start.on(poll.dates[self.date_index])
