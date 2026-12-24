"""Deleting a member's data from /std."""

from datetime import time
from typing import Any

import pytest

from std_bot.bot import StdBot
from std_bot.domain.poll import PollData, Reminder
from std_bot.domain.start_time import StartTime
from std_bot.storage.polls import load_polls, save_poll
from std_bot.storage.preferences import load_member_start, save_member_start
from std_bot.ui.forget import ForgetView
from std_bot.ui.poll_type import PollTypeView
from tests.factories import layout_text, make_channel, make_guild, make_interaction, make_poll, serve_guild

LONDON_19 = StartTime(time(19, 0), "Europe/London")


def _track(bot: StdBot, monkeypatch: pytest.MonkeyPatch, polls: dict[int, PollData]) -> Any:
    channel = make_channel()
    serve_guild(bot, monkeypatch, make_guild(channel))
    bot.state.polls.update(polls)
    for msg_id, poll in polls.items():
        save_poll(msg_id, poll)
    return channel


async def test_the_menu_asks_before_deleting(bot: StdBot) -> None:
    """Pressing the button only explains and offers to confirm, privately."""
    save_member_start(10, LONDON_19)
    interaction = make_interaction(10)
    await PollTypeView(bot).forget.callback(interaction)
    kwargs = interaction.response.send_message.await_args.kwargs
    assert isinstance(kwargs["view"], ForgetView)
    assert kwargs["ephemeral"] is True
    assert load_member_start(10) == LONDON_19


async def test_confirming_deletes_only_that_members_data(bot: StdBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings and answers go from open and closed polls in every server; other people's stay."""
    channel = _track(
        bot,
        monkeypatch,
        {
            1: make_poll(votes={0: {10, 11}, 1: {10}}, expected_respondent_ids=[10, 11]),
            2: make_poll(cannot_attend={10}, set_aside={10: [0]}, guild_id=99),
            3: make_poll(votes={0: {10, 11}}, closed=True, answered_by=10),
            4: make_poll(votes={0: {11}}),
        },
    )
    save_member_start(10, LONDON_19)
    save_member_start(11, LONDON_19)

    await ForgetView(bot).confirm.callback(make_interaction(10))

    assert load_member_start(10) is None
    assert load_member_start(11) == LONDON_19
    polls = load_polls()
    assert polls == bot.state.polls
    assert polls[1].votes == {0: {11}, 1: set()}
    assert polls[1].expected_respondent_ids == [10, 11]
    assert (polls[2].cannot_attend, polls[2].set_aside) == (set(), {})
    assert (polls[3].votes, polls[3].answered_by) == ({0: {11}}, None)
    assert [call.args[0] for call in channel.fetch_message.await_args_list] == [1, 2, 3]


async def test_the_name_leaves_the_poll_and_its_reminder(bot: StdBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """The poll is redrawn, and a reminder that named only this member is deleted."""
    reminder = Reminder(msg_id=999, resets_at=1234, user_ids=[10])
    channel = _track(bot, monkeypatch, {1: make_poll(votes={0: {10, 11}}, reminder=reminder)})
    await ForgetView(bot).confirm.callback(make_interaction(10))
    message = channel.fetch_message.return_value
    assert "<@10>" not in layout_text(message.edit.await_args.kwargs["view"])
    message.delete.assert_awaited_once()
    assert load_polls()[1].reminder is None


async def test_forgetting_someone_unknown_changes_nothing(bot: StdBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """Pressing it twice, or without ever having voted, is harmless."""
    channel = _track(bot, monkeypatch, {1: make_poll(votes={0: {11}})})
    interaction = make_interaction(10)
    await ForgetView(bot).confirm.callback(interaction)
    interaction.response.edit_message.assert_awaited_once()
    channel.fetch_message.assert_not_awaited()
