"""Deleting what the bot stores about a member, at their request."""

import logging
from typing import Self

import discord

from std_bot.bot import StdBot
from std_bot.domain.poll import PollData
from std_bot.storage.polls import save_poll
from std_bot.storage.preferences import delete_member_start
from std_bot.ui.publish import refresh_poll_message
from std_bot.ui.reminder import update_reminder
from std_bot.ui.result import show_result, update_answered

log = logging.getLogger(__name__)

FORGET_PROMPT = (
    "**Delete what the bot stores about you?** In every server, this removes:\n"
    "• your saved timezone and start time\n"
    "• your votes and 🚫 marks on current polls\n"
    "-# It does not remove you from a poll's list of expected people (ask whoever runs the poll), or as the creator "
    "of your own polls. The bot's logs and automatic backups are not changed; old backups are replaced over time."
)


def _forget_votes(bot: StdBot, user_id: int) -> dict[int, PollData]:
    """Remove the member from every tracked poll and return the polls that changed, by message id."""
    changed = {msg_id: poll for msg_id, poll in bot.state.polls.items() if poll.forget(user_id)}
    for msg_id, poll in changed.items():
        save_poll(msg_id, poll)
    return changed


async def _redraw(bot: StdBot, msg_id: int, poll: PollData) -> None:
    if poll.is_open:
        await refresh_poll_message(bot, msg_id, poll)
        await update_answered(bot, poll, msg_id)
        await update_reminder(bot, poll, msg_id)
    else:
        await show_result(bot, poll, msg_id)


class ForgetView(discord.ui.View):
    """The confirmation button."""

    def __init__(self, bot: StdBot) -> None:
        """Create the view."""
        super().__init__(timeout=120)
        self.bot = bot

    @discord.ui.button(label="Delete My Data", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction: discord.Interaction, _button: discord.ui.Button[Self]) -> None:
        """Delete the data of whoever pressed the button, then take their name off the poll messages."""
        user_id = interaction.user.id
        delete_member_start(user_id)
        changed = _forget_votes(self.bot, user_id)
        # Deliberately without the user's id.
        log.info("member data deleted, polls changed=%d", len(changed))
        await interaction.response.edit_message(content="✅ Your saved settings and votes are deleted.", view=None)
        for msg_id, poll in changed.items():
            await _redraw(self.bot, msg_id, poll)
