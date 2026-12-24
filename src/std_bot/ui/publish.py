"""Posting a poll message and keeping it up to date."""

import logging
from contextlib import suppress

import discord

from std_bot.bot import StdBot
from std_bot.domain.poll import PollData
from std_bot.guilds import poll_channel
from std_bot.polls.lifecycle import track_poll
from std_bot.ui.poll_mentions import allowed_mentions
from std_bot.ui.poll_view import PollView

log = logging.getLogger(__name__)


async def publish_poll(bot: StdBot, channel: discord.abc.Messageable, poll: PollData) -> int:
    """Post a poll, track and store it, and register its buttons so they survive a restart.

    Returns:
        The id of the new message.
    """
    view = PollView(bot, poll)
    message = await channel.send(view=view, allowed_mentions=allowed_mentions(poll))
    track_poll(bot.state, message.id, poll)
    bot.add_view(view, message_id=message.id)
    return message.id


async def _redraw(bot: StdBot, message: discord.Message, poll: PollData) -> None:
    await message.edit(content=None, embed=None, view=PollView(bot, poll), allowed_mentions=allowed_mentions(poll))


async def refresh_poll_message(bot: StdBot, msg_id: int, poll: PollData) -> None:
    """Redraw the message of an open poll, ignoring a message or channel that is gone."""
    channel = poll_channel(bot, poll)
    if channel is None:
        return
    with suppress(discord.HTTPException):
        await _redraw(bot, await channel.fetch_message(msg_id), poll)


async def upgrade_open_polls(bot: StdBot) -> None:
    """Redraw the open polls whose message still has the embed layout, whose buttons no longer all exist."""
    for msg_id, poll in list(bot.state.polls.items()):
        channel = poll_channel(bot, poll)
        if channel is None or not poll.is_open:
            continue
        with suppress(discord.HTTPException):
            message = await channel.fetch_message(msg_id)
            if not message.flags.components_v2:
                await _redraw(bot, message, poll)
                log.info("poll message upgraded to the new layout msg=%d", msg_id)
