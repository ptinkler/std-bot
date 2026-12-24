"""Retiring polls that ended but could still be finalised, once their dates are over."""

import logging
from datetime import datetime

from std_bot.bot import StdBot
from std_bot.domain.schedule import is_past
from std_bot.polls.lifecycle import untrack_poll
from std_bot.ui.result import show_result

log = logging.getLogger(__name__)


async def expire_polls(bot: StdBot, now: datetime) -> None:
    """Stop tracking closed or scheduled polls whose dates have all passed, and remove their buttons."""
    for msg_id, poll in list(bot.state.polls.items()):
        if poll.is_open or not all(is_past(date, now) for date in poll.dates):
            continue
        untrack_poll(bot.state, msg_id)
        await show_result(bot, poll, msg_id)
        log.info("poll expired: %s msg=%d", poll.event_name, msg_id)
