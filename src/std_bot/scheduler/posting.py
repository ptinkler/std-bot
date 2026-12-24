"""Posting the weekly poll of a recurring config."""

import logging
from datetime import datetime

import discord

from std_bot.bot import StdBot
from std_bot.domain.poll import PollData
from std_bot.domain.recurring import RecurringPollConfig
from std_bot.domain.schedule import next_week_dates
from std_bot.guilds import resolve_expected_ids
from std_bot.polls.lifecycle import untrack_poll
from std_bot.storage.polls import save_poll
from std_bot.storage.recurring import mark_posted
from std_bot.ui.publish import publish_poll
from std_bot.ui.result import show_result

log = logging.getLogger(__name__)


async def _close_previous_poll(bot: StdBot, config: RecurringPollConfig) -> None:
    """End voting on last week's poll and shrink it to its result, which can still be finalised."""
    msg_id = config.last_poll_msg_id
    poll = bot.state.polls.get(msg_id) if msg_id is not None else None
    if msg_id is None or poll is None:
        return
    poll.closed = True
    if poll.best_dates():
        save_poll(msg_id, poll)
    else:
        untrack_poll(bot.state, msg_id)
    await show_result(bot, poll, msg_id)


async def post_recurring_poll(bot: StdBot, config: RecurringPollConfig, week: str, now: datetime) -> None:
    """Close last week's poll and post this week's, then record it as posted for `week`.

    Does nothing if the server or channel can no longer be found.
    """
    guild = bot.get_guild(config.guild_id)
    channel = guild.get_channel(config.channel_id) if guild else None
    if guild is None or not isinstance(channel, discord.abc.Messageable):
        return

    await _close_previous_poll(bot, config)

    dates = next_week_dates(now)
    poll = PollData(
        event_name=config.event_name,
        description=config.description,
        creator_id=config.creator_id,
        guild_id=config.guild_id,
        channel_id=config.channel_id,
        dates=dates,
        votes={index: set() for index in range(len(dates))},
        allow_cannot_attend=config.allow_cannot_attend,
        expected_respondent_ids=resolve_expected_ids(guild, config.expected_role_id, config.expected_respondent_ids),
        mention_role_id=config.mention_role_id,
        recurring_id=config.id,
        usual_start=config.usual_start,
    )
    msg_id = await publish_poll(bot, channel, poll)
    mark_posted(config.id, week, msg_id)
    config.last_posted_week = week
    config.last_poll_msg_id = msg_id
    log.info("recurring poll posted: %s week=%s msg=%d", config.event_name, week, msg_id)
