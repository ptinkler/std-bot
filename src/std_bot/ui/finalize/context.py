"""What every step of finalising a poll carries along."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from std_bot.bot import StdBot
from std_bot.domain.poll import PollData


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
