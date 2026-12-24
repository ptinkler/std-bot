"""Cancelling an open poll: pick it from a list, then confirm."""

import logging
from contextlib import suppress
from typing import Self

import discord

from std_bot.bot import StdBot
from std_bot.domain.poll import PollData
from std_bot.guilds import poll_channel
from std_bot.polls.lifecycle import untrack_poll
from std_bot.timestamps import date_label
from std_bot.ui.permissions import can_manage
from std_bot.ui.result import show_cancelled

log = logging.getLogger(__name__)

MAX_OPTIONS = 25
MAX_LABEL_LENGTH = 100


def open_polls_in(bot: StdBot, guild_id: int | None) -> dict[int, PollData]:
    """Return the polls of a server that still take votes, by message id."""
    return {msg_id: poll for msg_id, poll in bot.state.polls.items() if poll.guild_id == guild_id and poll.is_open}


class OpenPollSelect(discord.ui.Select[discord.ui.View]):
    """A drop-down of open polls, newest first; choosing one asks to confirm cancelling it."""

    def __init__(self, bot: StdBot, polls: dict[int, PollData]) -> None:
        """Create the drop-down listing `polls`, which must not be empty."""
        newest = sorted(polls.items(), reverse=True)[:MAX_OPTIONS]
        super().__init__(
            placeholder="Cancel an open poll...",
            options=[
                discord.SelectOption(
                    label=poll.event_name[:MAX_LABEL_LENGTH],
                    description=f"{date_label(poll.dates[0])} to {date_label(poll.dates[-1])}" if poll.dates else None,
                    value=str(msg_id),
                )
                for msg_id, poll in newest
            ],
        )
        self.bot = bot
        self.polls = polls

    async def callback(self, interaction: discord.Interaction) -> None:
        """Ask to confirm, if the user may cancel the chosen poll."""
        msg_id = int(self.values[0])
        poll = self.polls[msg_id]
        if not can_manage(interaction, poll.creator_id):
            await interaction.response.send_message(
                "Only the poll creator or a server admin can cancel this.", ephemeral=True
            )
            return
        await interaction.response.edit_message(
            content=(
                f"Cancel the open poll **{poll.event_name}** and delete its votes? "
                "If it is a weekly poll, the next one still posts."
            ),
            view=CancelPollView(self.bot, msg_id),
        )


class CancelPollView(discord.ui.View):
    """The confirmation button."""

    def __init__(self, bot: StdBot, msg_id: int) -> None:
        """Create the view for the poll posted as message `msg_id`."""
        super().__init__(timeout=120)
        self.bot = bot
        self.msg_id = msg_id

    @discord.ui.button(label="Cancel Poll", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction: discord.Interaction, _button: discord.ui.Button[Self]) -> None:
        """Forget the poll and delete its message, unless voting has ended meanwhile."""
        poll = self.bot.state.polls.get(self.msg_id)
        if poll is None or not poll.is_open:
            await interaction.response.edit_message(content="That poll is no longer open.", view=None)
            return
        untrack_poll(self.bot.state, self.msg_id)
        log.info("poll cancelled: %s", poll.event_name)
        await interaction.response.edit_message(content=f"✅ Poll **{poll.event_name}** cancelled.", view=None)
        channel = poll_channel(self.bot, poll)
        if channel is not None:
            with suppress(discord.HTTPException):
                message = await channel.fetch_message(self.msg_id)
                await message.delete()
        await show_cancelled(self.bot, poll, self.msg_id)
