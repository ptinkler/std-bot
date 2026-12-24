"""Posting polls and redrawing old ones."""

from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from std_bot.bot import StdBot
from std_bot.ui.poll_view import PollView
from std_bot.ui.publish import publish_poll, upgrade_open_polls
from tests.factories import make_channel, make_guild, make_poll, serve_guild


async def test_publishing_never_pings_the_people_awaited(bot: StdBot) -> None:
    """The poll names who it is waiting on, but may only ping its role."""
    channel = make_channel()
    await publish_poll(bot, channel, make_poll(expected_respondent_ids=[10], mention_role_id=55))
    assert channel.send.await_args.kwargs["allowed_mentions"].to_dict() == {"parse": [], "roles": [55]}


@pytest.mark.parametrize(("new_layout", "edited"), [(False, True), (True, False)])
async def test_only_old_layouts_are_redrawn(
    bot: StdBot, monkeypatch: pytest.MonkeyPatch, new_layout: bool, edited: bool
) -> None:
    """A poll posted with an embed is converted once; content and embed must be cleared for Discord to accept it."""
    channel = make_channel()
    message = MagicMock(edit=AsyncMock(), flags=discord.MessageFlags(components_v2=new_layout))
    channel.fetch_message.return_value = message
    serve_guild(bot, monkeypatch, make_guild(channel))
    bot.state.polls[555] = make_poll()

    await upgrade_open_polls(bot)

    assert message.edit.await_count == int(edited)
    if edited:
        kwargs = message.edit.await_args.kwargs
        assert isinstance(kwargs["view"], PollView)
        assert (kwargs["content"], kwargs["embed"]) == (None, None)


async def test_finished_and_unreachable_polls_are_skipped(bot: StdBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """Closed polls keep their message, and a deleted message does not stop start-up."""
    channel = make_channel()
    channel.fetch_message.side_effect = discord.HTTPException(MagicMock(status=404), "gone")
    serve_guild(bot, monkeypatch, make_guild(channel))
    bot.state.polls.update({1: make_poll(closed=True), 2: make_poll()})
    await upgrade_open_polls(bot)
    channel.fetch_message.assert_awaited_once_with(2)
