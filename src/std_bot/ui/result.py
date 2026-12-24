"""Showing a poll's result, with a button to finalise it.

Covers the "everyone has answered" message and the poll's own message once voting is over.
"""

import logging
from contextlib import suppress
from typing import Self

import discord

from std_bot.bot import StdBot
from std_bot.domain.poll import PollData
from std_bot.embeds import build_closed_poll_embed, build_finalized_poll_embed
from std_bot.guilds import poll_channel
from std_bot.outcomes import answered_text
from std_bot.storage.polls import save_poll
from std_bot.timestamps import format_date
from std_bot.ui.finalize.context import FinalizeContext
from std_bot.ui.finalize.select import FinalizeSelectView

log = logging.getLogger(__name__)


async def start_finalizing(bot: StdBot, poll: PollData, msg_id: int, interaction: discord.Interaction) -> None:
    """Privately offer the dates of the poll posted as `msg_id` that have no event yet."""
    lines = [
        f"**{index + 1}.** {format_date(timestamp)} — {len(poll.voters(index))} votes"
        for index, timestamp in enumerate(poll.dates)
        if index not in poll.scheduled
    ]
    if not lines:
        await interaction.response.send_message("Every date is already scheduled.", ephemeral=True)
        return
    view = FinalizeSelectView(FinalizeContext(bot, poll, msg_id, show_result))
    await interaction.response.send_message(
        "**Pick the winning date:**\n" + "\n".join(lines), view=view, ephemeral=True
    )


class FinalizeView(discord.ui.View):
    """A single button that finalises a poll, usable from any message.

    Persistent: it has no timeout and a fixed custom id, so it keeps working after a restart.
    """

    def __init__(self, bot: StdBot, poll: PollData, msg_id: int) -> None:
        """Create the view for the poll posted as message `msg_id`."""
        super().__init__(timeout=None)
        self.bot = bot
        self.poll = poll
        self.msg_id = msg_id
        self.finalize.label = "Schedule another day" if poll.scheduled else "Finalize Event"

    @discord.ui.button(style=discord.ButtonStyle.success, custom_id="finalize")
    async def finalize(self, interaction: discord.Interaction, _button: discord.ui.Button[Self]) -> None:
        """Start picking the winning date."""
        await start_finalizing(self.bot, self.poll, self.msg_id, interaction)


def _view(bot: StdBot, poll: PollData, msg_id: int) -> FinalizeView | None:
    """Return the button while the poll is tracked and has a date worth picking."""
    if msg_id not in bot.state.polls or not poll.best_dates():
        return None
    return FinalizeView(bot, poll, msg_id)


async def _edit_answered(
    channel: discord.abc.Messageable, poll: PollData, text: str, view: FinalizeView | None
) -> None:
    if poll.answered_msg_id is None:
        return
    with suppress(discord.HTTPException):
        message = await channel.fetch_message(poll.answered_msg_id)
        await message.edit(content=text, view=view)


async def show_result(bot: StdBot, poll: PollData, msg_id: int) -> None:
    """Re-render the messages of a poll that is closed or scheduled; the buttons go once it is untracked."""
    channel = poll_channel(bot, poll)
    if channel is None:
        return
    async with bot.result_lock:
        embed = build_finalized_poll_embed(poll) if poll.scheduled else build_closed_poll_embed(poll)
        with suppress(discord.HTTPException):
            message = await channel.fetch_message(msg_id)
            await message.edit(embed=embed, view=_view(bot, poll, msg_id))
        await _edit_answered(channel, poll, answered_text(poll), _view(bot, poll, msg_id))


async def show_cancelled(bot: StdBot, poll: PollData) -> None:
    """Say on the "everyone has answered" message, if there is one, that the poll was cancelled."""
    channel = poll_channel(bot, poll)
    if channel is None:
        return
    async with bot.result_lock:
        await _edit_answered(channel, poll, f"🚫 **{poll.event_name}** was cancelled.", None)


async def _post_answered(bot: StdBot, channel: discord.abc.Messageable, poll: PollData, msg_id: int) -> None:
    reference = discord.MessageReference(message_id=msg_id, channel_id=poll.channel_id, fail_if_not_exists=False)
    view = _view(bot, poll, msg_id)
    try:
        if view is None:
            message = await channel.send(answered_text(poll), reference=reference)
        else:
            message = await channel.send(answered_text(poll), reference=reference, view=view)
    except discord.HTTPException:
        log.exception("could not announce that everyone answered poll=%d", msg_id)
        return
    poll.answered_msg_id = message.id
    # The poll may have been finalised or cancelled while the message was being sent.
    if msg_id in bot.state.polls:
        save_poll(msg_id, poll)
    log.info("everyone answered poll=%d", msg_id)


async def update_answered(bot: StdBot, poll: PollData, msg_id: int, *, responder_id: int | None = None) -> None:
    """Announce that everyone expected has answered an open poll, or bring that message up to date.

    Args:
        bot: The running bot.
        poll: The poll.
        msg_id: Id of the poll's message.
        responder_id: User whose answer triggered this; they are pinged if it completed the poll.
    """
    channel = poll_channel(bot, poll)
    if channel is None or not poll.expected_respondent_ids:
        return
    async with bot.result_lock:
        if not poll.is_open or msg_id not in bot.state.polls:
            return
        if poll.answered_msg_id is not None:
            await _edit_answered(channel, poll, answered_text(poll), _view(bot, poll, msg_id))
        elif not poll.pending():
            poll.answered_by = responder_id
            await _post_answered(bot, channel, poll, msg_id)
