"""Loading stored polls back into the running bot."""

import logging

from std_bot.bot import StdBot
from std_bot.storage.polls import load_polls
from std_bot.storage.recurring import load_recurring
from std_bot.ui.poll_view import PollView
from std_bot.ui.result import FinalizeView, ResultView

log = logging.getLogger(__name__)


def _link_polls_to_their_config(bot: StdBot) -> None:
    """Fill in which recurring poll posted an open poll, for polls stored before that was recorded."""
    for config in bot.state.recurring.values():
        poll = bot.state.polls.get(config.last_poll_msg_id) if config.last_poll_msg_id is not None else None
        if poll is not None:
            poll.recurring_id = config.id


def restore_state(bot: StdBot) -> None:
    """Track every stored poll and recurring config, and re-attach the buttons of their messages."""
    bot.state.polls.update(load_polls())
    for msg_id, poll in bot.state.polls.items():
        view = PollView(bot, poll) if poll.is_open else ResultView(bot, poll, msg_id)
        bot.add_view(view, message_id=msg_id)
        if poll.answered_msg_id is not None:
            bot.add_view(FinalizeView(bot, poll, msg_id), message_id=poll.answered_msg_id)
    log.info("restored %d active poll(s)", len(bot.state.polls))
    bot.state.recurring.update(load_recurring())
    _link_polls_to_their_config(bot)
    log.info("restored %d recurring poll config(s)", len(bot.state.recurring))
