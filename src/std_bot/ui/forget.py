"""Deleting everything the bot stores about a member, at their request."""

import asyncio
import logging
from functools import partial
from typing import Self

import discord

from std_bot.backup.erase import erase_from_backups
from std_bot.backup.settings import backup_dir
from std_bot.bot import StdBot
from std_bot.config import PRIVACY_POLICY_URL
from std_bot.database.engine import get_engine
from std_bot.domain.poll import PollData
from std_bot.storage.erasure import erase_member
from std_bot.ui.publish import refresh_poll_message
from std_bot.ui.reminder import update_reminder
from std_bot.ui.result import show_result, update_answered

log = logging.getLogger(__name__)

FORGET_PROMPT = (
    "**Delete everything the bot stores about you?** In every server, and in its backups, this removes:\n"
    "• your saved timezone and start time\n"
    "• your votes and 🚫 marks\n"
    "• your place on lists of expected people, so polls stop waiting for you\n"
    "• you as the creator of your polls, so only server admins can manage them\n"
    "-# This cannot be undone. If a weekly poll expects everyone in a role you have, its next poll adds you again. "
    "Backups of the whole server, if the operator makes any, expire on their own: see the privacy policy."
)
DONE = "✅ The bot has deleted everything it stored about you."
BACKUPS_FAILED = (
    "⚠️ Your data is deleted, but {count} backup(s) could not be changed. Please tell whoever runs the bot, "
    "so they can remove them."
)


async def _redraw(bot: StdBot, msg_id: int, poll: PollData) -> None:
    if poll.is_open:
        await refresh_poll_message(bot, msg_id, poll)
        await update_answered(bot, poll, msg_id)
        await update_reminder(bot, poll, msg_id)
    else:
        await show_result(bot, poll, msg_id)


async def forget_member(bot: StdBot, user_id: int, *, guild_id: int | None = None) -> int:
    """Erase a member from memory, the database, the backups and the poll messages, in one server or everywhere.

    Returns:
        How many backups could not be changed.
    """
    changed = {
        msg_id: poll
        for msg_id, poll in bot.state.polls.items()
        if guild_id in {None, poll.guild_id} and poll.forget(user_id)
    }
    for config in bot.state.recurring.values():
        if guild_id in {None, config.guild_id}:
            config.forget(user_id)
    erase = partial(erase_member, user_id=user_id, guild_id=guild_id)
    erase(get_engine())
    failed = await asyncio.to_thread(erase_from_backups, backup_dir(), erase)
    log.info("member data erased, polls changed=%d backups failed=%d", len(changed), failed)
    for msg_id, poll in changed.items():
        await _redraw(bot, msg_id, poll)
    return failed


class ForgetView(discord.ui.View):
    """The confirmation button."""

    def __init__(self, bot: StdBot) -> None:
        """Create the view."""
        super().__init__(timeout=120)
        self.bot = bot
        self.add_item(discord.ui.Button(label="Privacy Policy", url=PRIVACY_POLICY_URL))

    @discord.ui.button(label="Delete My Data", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction: discord.Interaction, _button: discord.ui.Button[Self]) -> None:
        """Erase whoever pressed the button."""
        await interaction.response.defer()
        failed = await forget_member(self.bot, interaction.user.id)
        text = BACKUPS_FAILED.format(count=failed) if failed else DONE
        await interaction.edit_original_response(content=text, view=None)
