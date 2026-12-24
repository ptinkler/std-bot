"""Step 5: create the Discord scheduled event and record it on the poll."""

import logging
from datetime import UTC, datetime, timedelta

import discord

from std_bot.domain.poll import PollData
from std_bot.domain.schedule import is_past
from std_bot.polls.lifecycle import untrack_poll
from std_bot.storage.polls import save_poll
from std_bot.ui.finalize.context import FinalizeContext

log = logging.getLogger(__name__)

EVENT_DURATION = timedelta(hours=2)
UNKNOWN_LOCATION = "TBD"


async def _create_event(
    guild: discord.Guild, poll: PollData, event_ts: int, voice_channel: discord.abc.Snowflake | None
) -> discord.ScheduledEvent:
    start = datetime.fromtimestamp(event_ts, tz=UTC)
    if voice_channel is not None:
        return await guild.create_scheduled_event(
            name=poll.event_name,
            description=poll.description,
            start_time=start,
            end_time=start + EVENT_DURATION,
            entity_type=discord.EntityType.voice,
            privacy_level=discord.PrivacyLevel.guild_only,
            channel=voice_channel,
        )
    return await guild.create_scheduled_event(
        name=poll.event_name,
        description=poll.description,
        start_time=start,
        end_time=start + EVENT_DURATION,
        entity_type=discord.EntityType.external,
        privacy_level=discord.PrivacyLevel.guild_only,
        location=UNKNOWN_LOCATION,
    )


def _record_event(context: FinalizeContext, date_index: int, event_ts: int) -> None:
    """Note the event on the poll, and stop tracking the poll unless another winning date can still be scheduled."""
    poll = context.poll
    poll.scheduled[date_index] = event_ts
    now = datetime.now(UTC)
    more = any(index not in poll.scheduled and not is_past(poll.dates[index], now) for index in poll.winning_dates())
    if more and context.msg_id in context.bot.state.polls:
        save_poll(context.msg_id, poll)
    else:
        untrack_poll(context.bot.state, context.msg_id)


async def finalize_poll(
    context: FinalizeContext,
    interaction: discord.Interaction,
    date_index: int,
    event_ts: int,
    voice_channel: discord.abc.Snowflake | None,
) -> None:
    """Create the scheduled event for date number `date_index` and show it on the poll's messages."""
    poll = context.poll
    guild = interaction.guild
    if guild is None:
        await interaction.response.send_message("This only works in a server.", ephemeral=True)
        return
    if date_index in poll.scheduled:
        await interaction.response.send_message("That date is already scheduled.", ephemeral=True)
        return
    try:
        event = await _create_event(guild, poll, event_ts, voice_channel)
    except discord.HTTPException as error:
        await interaction.response.send_message(f"Failed to create event: {error}", ephemeral=True)
        return

    _record_event(context, date_index, event_ts)
    log.info("event created: %s", poll.event_name)
    await interaction.response.edit_message(content="✅ Event created!", view=None)
    await interaction.followup.send(f"✅ **{poll.event_name}** scheduled for <t:{event_ts}:F>!\n{event.url}")
    await context.show_result(context.bot, poll, context.msg_id)
