"""Showing a poll's result, with a button to finalise it.

Covers the "everyone has answered" message and the poll's own message once voting is over.
"""

import logging
from contextlib import suppress
from typing import Any, Self

import discord

from std_bot.bot import StdBot
from std_bot.domain.poll import PollData
from std_bot.guilds import poll_channel
from std_bot.outcomes import answered_text
from std_bot.poll_text import result_text
from std_bot.storage.polls import save_poll
from std_bot.ui.finalize.context import FinalizeContext
from std_bot.ui.finalize.form import open_form
from std_bot.ui.reminder import update_reminder

log = logging.getLogger(__name__)


async def start_finalizing(bot: StdBot, poll: PollData, msg_id: int, interaction: discord.Interaction) -> None:
    """Open the finalise form for the poll posted as `msg_id`."""
    await open_form(FinalizeContext(bot, poll, msg_id, show_result), interaction, editing=False)


def _button_look(poll: PollData) -> tuple[str, discord.ButtonStyle]:
    """Return the button's label and style: low-key when picking a date would leave someone out."""
    if poll.scheduled:
        return "Schedule another day", discord.ButtonStyle.success
    if poll.expected_respondent_ids and not poll.winning_dates():
        return "Schedule anyway", discord.ButtonStyle.secondary
    return "Finalize Event", discord.ButtonStyle.success


class FinalizeButton(discord.ui.Button[Any]):
    """Finalises a poll from any message; its fixed custom id keeps it working after a restart."""

    def __init__(self, bot: StdBot, poll: PollData, msg_id: int) -> None:
        """Create the button for the poll posted as message `msg_id`."""
        label, style = _button_look(poll)
        super().__init__(label=label, style=style, custom_id="finalize")
        self.bot = bot
        self.poll = poll
        self.msg_id = msg_id

    async def callback(self, interaction: discord.Interaction) -> None:
        """Start picking the winning date."""
        await start_finalizing(self.bot, self.poll, self.msg_id, interaction)


def _can_finalize(bot: StdBot, poll: PollData, msg_id: int) -> bool:
    """Return whether the poll is still tracked and has a date worth picking."""
    return msg_id in bot.state.polls and bool(poll.best_dates())


class FinalizeView(discord.ui.View):
    """The button under the "everyone has answered" message."""

    def __init__(self, bot: StdBot, poll: PollData, msg_id: int) -> None:
        """Create the view for the poll posted as message `msg_id`."""
        super().__init__(timeout=None)
        self.add_item(FinalizeButton(bot, poll, msg_id))


class ResultView(discord.ui.LayoutView):
    """The poll's own message once voting is over, with the button while a date can still be scheduled."""

    def __init__(self, bot: StdBot, poll: PollData, msg_id: int) -> None:
        """Lay out the result of the poll posted as message `msg_id`."""
        super().__init__(timeout=None)
        colour = discord.Color.green() if poll.scheduled else discord.Color.dark_gray()
        box: discord.ui.Container[Self] = discord.ui.Container(accent_colour=colour)
        box.add_item(discord.ui.TextDisplay(result_text(poll)))
        if _can_finalize(bot, poll, msg_id):
            row: discord.ui.ActionRow[Self] = discord.ui.ActionRow(FinalizeButton(bot, poll, msg_id))
            box.add_item(row)
        self.add_item(box)


def _answered_content(poll: PollData, msg_id: int) -> str:
    """Return the "everyone has answered" text, with a link back to the poll while votes can still be changed."""
    text = answered_text(poll)
    if not poll.is_open:
        return text
    url = f"https://discord.com/channels/{poll.guild_id}/{poll.channel_id}/{msg_id}"
    return f"{text}\n-# Plans changed? The poll is still open: [change your vote]({url})"


def _view(bot: StdBot, poll: PollData, msg_id: int) -> FinalizeView | None:
    return FinalizeView(bot, poll, msg_id) if _can_finalize(bot, poll, msg_id) else None


async def _edit_answered(
    channel: discord.abc.Messageable, poll: PollData, text: str, view: FinalizeView | None
) -> None:
    if poll.answered_msg_id is None:
        return
    try:
        message = await channel.fetch_message(poll.answered_msg_id)
        await message.edit(content=text, view=view)
    except discord.HTTPException:
        log.exception("could not update the answered message msg=%d", poll.answered_msg_id)


async def _delete_answered(bot: StdBot, channel: discord.abc.Messageable, poll: PollData, msg_id: int) -> None:
    """Remove the message, so that a new one is posted when everyone has answered again."""
    if poll.answered_msg_id is None:
        return
    try:
        message = await channel.fetch_message(poll.answered_msg_id)
        await message.delete()
    except discord.NotFound:
        log.info("answered message was already gone poll=%d", msg_id)
    except discord.HTTPException:
        # Its id is kept, so the next change to the poll tries again.
        log.exception("could not delete the answered message poll=%d", msg_id)
        return
    poll.answered_msg_id = None
    poll.answered_by = None
    if msg_id in bot.state.polls:
        save_poll(msg_id, poll)


async def _refresh_answered(bot: StdBot, channel: discord.abc.Messageable, poll: PollData, msg_id: int) -> None:
    """Bring the message up to date, or remove it if someone's answer is missing again."""
    if poll.pending() and not poll.scheduled:
        await _delete_answered(bot, channel, poll, msg_id)
    else:
        await _edit_answered(channel, poll, _answered_content(poll, msg_id), _view(bot, poll, msg_id))


async def show_result(bot: StdBot, poll: PollData, msg_id: int) -> None:
    """Re-render the messages of a poll that is closed or scheduled; the buttons go once it is untracked."""
    channel = poll_channel(bot, poll)
    if channel is None:
        return
    async with bot.result_lock:
        with suppress(discord.HTTPException):
            message = await channel.fetch_message(msg_id)
            await message.edit(
                content=None,
                embed=None,
                view=ResultView(bot, poll, msg_id),
                allowed_mentions=discord.AllowedMentions.none(),
            )
        await _refresh_answered(bot, channel, poll, msg_id)
    await update_reminder(bot, poll, msg_id)


async def show_cancelled(bot: StdBot, poll: PollData, msg_id: int) -> None:
    """Say on the "everyone has answered" message that the untracked poll was cancelled, and remove its reminder."""
    channel = poll_channel(bot, poll)
    if channel is None:
        return
    async with bot.result_lock:
        await _edit_answered(channel, poll, f"🚫 **{poll.event_name}** was cancelled.", None)
    await update_reminder(bot, poll, msg_id)


async def _post_answered(bot: StdBot, channel: discord.abc.Messageable, poll: PollData, msg_id: int) -> None:
    reference = discord.MessageReference(message_id=msg_id, channel_id=poll.channel_id, fail_if_not_exists=False)
    view = _view(bot, poll, msg_id)
    try:
        if view is None:
            message = await channel.send(_answered_content(poll, msg_id), reference=reference)
        else:
            message = await channel.send(_answered_content(poll, msg_id), reference=reference, view=view)
    except discord.HTTPException:
        log.exception("could not announce that everyone answered poll=%d", msg_id)
        return
    poll.answered_msg_id = message.id
    # The poll may have been finalised or cancelled while the message was being sent.
    if msg_id in bot.state.polls:
        save_poll(msg_id, poll)
    log.info("everyone answered poll=%d", msg_id)


async def update_answered(bot: StdBot, poll: PollData, msg_id: int, *, responder_id: int | None = None) -> None:
    """Announce that everyone expected has answered an open poll, or update or remove that message.

    Args:
        bot: The running bot.
        poll: The poll.
        msg_id: Id of the poll's message.
        responder_id: User whose answer triggered this; they are pinged if it completed the poll.
    """
    channel = poll_channel(bot, poll)
    if channel is None or not (poll.expected_respondent_ids or poll.answered_msg_id):
        return
    async with bot.result_lock:
        if not poll.is_open or msg_id not in bot.state.polls:
            return
        if poll.answered_msg_id is not None:
            await _refresh_answered(bot, channel, poll, msg_id)
        elif not poll.pending():
            poll.answered_by = responder_id
            await _post_answered(bot, channel, poll, msg_id)
