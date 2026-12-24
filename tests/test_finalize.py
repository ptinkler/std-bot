"""Finalising a poll into a Discord scheduled event."""

from dataclasses import replace
from datetime import UTC, datetime, time, timedelta
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from std_bot.bot import StdBot
from std_bot.domain.start_time import StartTime
from std_bot.storage.polls import load_polls, save_poll
from std_bot.storage.preferences import load_member_start
from std_bot.storage.recurring import load_recurring, save_recurring
from std_bot.ui.finalize.context import EventChoice, FinalizeContext
from std_bot.ui.finalize.event import finalize_poll
from std_bot.ui.result import show_result
from tests.factories import make_channel, make_draft, make_guild, make_interaction, make_poll, serve_guild

CHOICE = EventChoice(0, StartTime(time(19, 0), "America/New_York"))
# 19:00 in New York (EST in November) on the 28th is midnight UTC on the 29th.
EVENT_START = datetime(2026, 11, 29, tzinfo=UTC)


def _context(bot: StdBot) -> FinalizeContext:
    poll = make_poll(dates=[int(datetime(2026, 11, 28, tzinfo=UTC).timestamp())])
    bot.state.polls[555] = poll
    save_poll(555, poll)
    return FinalizeContext(bot, poll, 555, show_result)


def _interaction_in_guild(channel: object) -> MagicMock:
    interaction = make_interaction()
    interaction.guild = make_guild(channel)
    interaction.guild.create_scheduled_event = AsyncMock(return_value=MagicMock(url="https://discord.test/event"))
    return interaction


async def test_finalizing_creates_an_external_event_and_closes_the_poll(
    bot: StdBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without a voice channel the event is external; the poll message is edited and the poll forgotten."""
    channel = make_channel()
    interaction = _interaction_in_guild(channel)
    serve_guild(bot, monkeypatch, interaction.guild)

    await finalize_poll(_context(bot), interaction, CHOICE)

    kwargs = interaction.guild.create_scheduled_event.await_args.kwargs
    assert kwargs["entity_type"] == discord.EntityType.external
    assert kwargs["location"] == "TBD"
    assert kwargs["start_time"] == EVENT_START
    assert kwargs["end_time"] - kwargs["start_time"] == timedelta(hours=2)
    assert bot.state.polls == {}
    assert load_polls() == {}
    channel.fetch_message.return_value.edit.assert_awaited_once()
    assert not channel.fetch_message.return_value.edit.await_args.kwargs["view"].is_dispatchable()
    interaction.followup.send.assert_awaited_once()


async def test_finalizing_with_a_voice_channel_creates_a_voice_event(bot: StdBot) -> None:
    """The chosen channel is passed on and the event is a voice event."""
    interaction = _interaction_in_guild(make_channel())
    voice = MagicMock(id=44)
    await finalize_poll(_context(bot), interaction, replace(CHOICE, voice_channel=voice))
    kwargs = interaction.guild.create_scheduled_event.await_args.kwargs
    assert kwargs["entity_type"] == discord.EntityType.voice
    assert kwargs["channel"] is voice


async def test_a_discord_error_is_reported_and_the_poll_is_kept(bot: StdBot) -> None:
    """If Discord refuses the event, the user is told and nothing is closed."""
    interaction = _interaction_in_guild(make_channel())
    interaction.guild.create_scheduled_event.side_effect = discord.HTTPException(MagicMock(status=400), "nope")
    await finalize_poll(_context(bot), interaction, CHOICE)
    assert "Failed to create event" in interaction.response.send_message.await_args.args[0]
    assert 555 in bot.state.polls


async def test_a_date_cannot_be_scheduled_twice(bot: StdBot) -> None:
    """A second person finishing the same flow is told, and no duplicate event is made."""
    context = _context(bot)
    await finalize_poll(context, _interaction_in_guild(make_channel()), CHOICE)
    second = _interaction_in_guild(make_channel())
    await finalize_poll(context, second, CHOICE)
    second.guild.create_scheduled_event.assert_not_awaited()


@pytest.mark.parametrize(("other_day", "kept"), [(timedelta(days=3), True), (timedelta(days=-3), False)])
async def test_another_winning_date_keeps_the_poll_until_it_is_past(
    bot: StdBot, monkeypatch: pytest.MonkeyPatch, other_day: timedelta, kept: bool
) -> None:
    """The message offers "Schedule another day" only while a second winning date is still to come."""
    now = datetime.now(UTC)
    dates = [int((now + timedelta(days=1)).timestamp()), int((now + other_day).timestamp())]
    poll = make_poll(dates=dates, votes={0: {10}, 1: {10}}, expected_respondent_ids=[10])
    bot.state.polls[555] = poll
    channel = make_channel()
    interaction = _interaction_in_guild(channel)
    serve_guild(bot, monkeypatch, interaction.guild)

    await finalize_poll(FinalizeContext(bot, poll, 555, show_result), interaction, CHOICE)

    assert (555 in bot.state.polls) is kept
    assert (555 in load_polls()) is kept
    view = channel.fetch_message.return_value.edit.await_args.kwargs["view"]
    labels = [item.label for item in view.walk_children() if isinstance(item, discord.ui.Button)]
    assert labels == (["Schedule another day"] if kept else [])


async def test_the_start_time_is_remembered_for_the_member_and_the_recurring_poll(bot: StdBot) -> None:
    """The next form is filled in for this member, and the next weekly poll shows its dates at this time."""
    config = save_recurring(make_draft())
    bot.state.recurring[config.id] = config
    context = _context(bot)
    context.poll.recurring_id = config.id
    assert load_member_start(1) is None

    await finalize_poll(context, _interaction_in_guild(make_channel()), CHOICE)

    assert load_member_start(1) == CHOICE.start
    assert load_member_start(2) is None
    assert config.usual_start == CHOICE.start
    assert load_recurring()[config.id].usual_start == CHOICE.start
