"""Cancelling an open poll from /std."""

from typing import Any

import discord
import pytest

from std_bot.bot import StdBot
from std_bot.storage.polls import load_polls, save_poll
from std_bot.ui.cancel_poll import CancelPollView, OpenPollSelect
from std_bot.ui.poll_type import PollTypeView
from tests.factories import make_channel, make_guild, make_interaction, make_poll, serve_guild


def _track(bot: StdBot, monkeypatch: pytest.MonkeyPatch, **changes: object) -> Any:
    channel = make_channel()
    serve_guild(bot, monkeypatch, make_guild(channel))
    poll = make_poll(**changes)
    bot.state.polls[555] = poll
    save_poll(555, poll)
    return channel


async def test_manage_lists_the_open_polls_of_this_server(bot: StdBot) -> None:
    """Closed polls and other servers' polls are left out, newest first."""
    bot.state.polls.update(
        {1: make_poll(), 2: make_poll(), 3: make_poll(guild_id=99), 4: make_poll(closed=True)},
    )
    interaction = make_interaction()
    await PollTypeView(bot).manage.callback(interaction)
    view = interaction.response.send_message.await_args.kwargs["view"]
    select = next(item for item in view.children if isinstance(item, OpenPollSelect))
    assert [option.value for option in select.options] == ["2", "1"]


async def test_only_the_creator_or_an_admin_gets_the_confirmation(bot: StdBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """A stranger is refused before anything happens."""
    monkeypatch.setattr(discord.ui.Select, "values", property(lambda _item: ["555"]))
    select = OpenPollSelect(bot, {555: make_poll(creator_id=1)})

    stranger = make_interaction(99)
    await select.callback(stranger)
    stranger.response.edit_message.assert_not_awaited()

    for allowed in (make_interaction(1), make_interaction(99, manage_guild=True)):
        await select.callback(allowed)
        assert isinstance(allowed.response.edit_message.await_args.kwargs["view"], CancelPollView)


async def test_confirming_removes_the_poll_and_its_message(bot: StdBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """The poll is forgotten, its message deleted, and its "everyone has answered" message loses the button."""
    channel = _track(bot, monkeypatch, answered_msg_id=888)
    await CancelPollView(bot, 555).confirm.callback(make_interaction())
    assert bot.state.polls == {}
    assert load_polls() == {}
    message = channel.fetch_message.return_value
    message.delete.assert_awaited_once()
    assert "was cancelled" in message.edit.await_args.kwargs["content"]
    assert message.edit.await_args.kwargs["view"] is None


async def test_a_poll_that_closed_meanwhile_is_kept(bot: StdBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """Its result can still be finalised, so a late confirmation must not delete it."""
    channel = _track(bot, monkeypatch, closed=True)
    await CancelPollView(bot, 555).confirm.callback(make_interaction())
    assert 555 in bot.state.polls
    channel.fetch_message.assert_not_awaited()
