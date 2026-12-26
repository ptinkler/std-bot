"""The "everyone has answered" message and the life of a poll after voting."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import MagicMock

import discord
import pytest

from std_bot.bot import StdBot
from std_bot.domain.poll import PollData
from std_bot.scheduler.expiry import expire_polls
from std_bot.storage.polls import load_polls, save_poll
from std_bot.ui.poll_view import PollView
from std_bot.ui.result import FinalizeButton, FinalizeView, show_result, start_finalizing
from tests.factories import layout_text, make_channel, make_guild, make_interaction, make_poll, serve_guild

ANSWERED_ID = 888


def _track(bot: StdBot, monkeypatch: pytest.MonkeyPatch, **changes: object) -> tuple[PollData, Any]:
    channel = make_channel(ANSWERED_ID)
    serve_guild(bot, monkeypatch, make_guild(channel))
    poll = make_poll(**{"expected_respondent_ids": [10, 11], **changes})
    bot.state.polls[555] = poll
    save_poll(555, poll)
    return poll, channel


async def test_the_last_answer_posts_one_message_with_a_button(bot: StdBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """Nothing is sent while someone is missing; the last person is pinged, replying to the poll."""
    poll, channel = _track(bot, monkeypatch)
    view = PollView(bot, poll)
    await view.vote(make_interaction(10), 0)
    channel.send.assert_not_awaited()

    await view.vote(make_interaction(11), 0)

    channel.send.assert_awaited_once()
    assert "<@11> you were last" in channel.send.await_args.args[0]
    assert channel.send.await_args.kwargs["reference"].message_id == 555
    assert isinstance(channel.send.await_args.kwargs["view"], FinalizeView)
    assert load_polls()[555].answered_msg_id == ANSWERED_ID


async def test_quick_votes_edit_the_message_instead_of_posting_again(
    bot: StdBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two votes handled at once give one message, updated with both dates."""
    poll, channel = _track(bot, monkeypatch, votes={0: {10}, 1: {10}})

    async def slow_send(*_args: object, **_kwargs: object) -> MagicMock:
        await asyncio.sleep(0)
        return MagicMock(id=ANSWERED_ID)

    channel.send.side_effect = slow_send
    view = PollView(bot, poll)
    await asyncio.gather(view.vote(make_interaction(11), 0), view.vote(make_interaction(11), 1))

    channel.send.assert_awaited_once()
    content = channel.fetch_message.return_value.edit.await_args.kwargs["content"]
    assert "- Monday, <t:1043200:D>\n- Tuesday, <t:1129600:D>" in content


async def test_everyone_unavailable_is_announced_without_a_button(bot: StdBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """A "can't make any" tick counts as an answer, but leaves nothing to finalise."""
    poll, channel = _track(bot, monkeypatch, cannot_attend={10})
    await PollView(bot, poll).toggle_cannot_attend(make_interaction(11))
    assert "No date works for anyone." in channel.send.await_args.args[0]
    assert "view" not in channel.send.await_args.kwargs


async def test_a_date_that_leaves_someone_out_can_still_be_picked(bot: StdBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """Without a date for everyone nobody is told to pick, but a low-key button still allows it."""
    poll, channel = _track(bot, monkeypatch, votes={0: {10}})
    await PollView(bot, poll).toggle_cannot_attend(make_interaction(11))
    assert "you were last" not in channel.send.await_args.args[0]
    button = channel.send.await_args.kwargs["view"].children[0]
    assert (button.label, button.style) == ("Schedule anyway", discord.ButtonStyle.secondary)


async def test_a_vote_can_be_changed_after_everyone_answered(bot: StdBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """The last "can't make any" leaves the poll open, and the message links back to it until voting ends."""
    poll, channel = _track(bot, monkeypatch, votes={0: {10}})
    view = PollView(bot, poll)
    interaction = make_interaction(11)
    await view.toggle_cannot_attend(interaction)
    assert "/2/3/555)" in channel.send.await_args.args[0]
    assert isinstance(interaction.response.edit_message.await_args.kwargs["view"], PollView)

    assert await view.interaction_check(make_interaction(11))
    await view.vote(make_interaction(11), 0)
    edit = channel.fetch_message.return_value.edit
    assert "Works for everyone" in edit.await_args.kwargs["content"]

    poll.closed = True
    await show_result(bot, poll, 555)
    assert "change your vote" not in edit.await_args.kwargs["content"]


async def test_the_message_goes_when_an_answer_is_missing_again(bot: StdBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """Unticking "can't make any" removes the message; answering again posts a new one."""
    poll, channel = _track(bot, monkeypatch, votes={0: {10}})
    view = PollView(bot, poll)
    await view.toggle_cannot_attend(make_interaction(11))
    await view.toggle_cannot_attend(make_interaction(11))
    channel.fetch_message.return_value.delete.assert_awaited_once()
    assert load_polls()[555].answered_msg_id is None

    await view.vote(make_interaction(11), 0)
    assert channel.send.await_count == 2
    assert "<@11> you were last" in channel.send.await_args.args[0]


async def test_unticking_that_restores_votes_keeps_the_message(bot: StdBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """Someone whose earlier dates come back has still answered."""
    poll, channel = _track(bot, monkeypatch, votes={0: {10}, 1: {11}}, answered_msg_id=ANSWERED_ID)
    view = PollView(bot, poll)
    await view.toggle_cannot_attend(make_interaction(11))
    await view.toggle_cannot_attend(make_interaction(11))
    channel.fetch_message.return_value.delete.assert_not_awaited()
    assert "Everyone's answered" in channel.fetch_message.return_value.edit.await_args.kwargs["content"]


@pytest.mark.parametrize(("status", "kept"), [(404, None), (403, ANSWERED_ID)])
async def test_a_failed_removal_is_retried_unless_the_message_is_gone(
    bot: StdBot, monkeypatch: pytest.MonkeyPatch, status: int, kept: int | None
) -> None:
    """The message is only forgotten once it no longer exists."""
    poll, channel = _track(bot, monkeypatch, votes={0: {10, 11}}, answered_msg_id=ANSWERED_ID)
    error = discord.NotFound if status == 404 else discord.Forbidden
    channel.fetch_message.side_effect = error(MagicMock(status=status), "nope")
    await PollView(bot, poll).vote(make_interaction(11), 0)
    assert poll.answered_msg_id == kept


async def test_a_failed_announcement_is_retried_on_the_next_vote(bot: StdBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """If Discord refuses the message the vote still counts, and nothing is recorded as posted."""
    poll, channel = _track(bot, monkeypatch, votes={0: {10}})
    channel.send.side_effect = discord.HTTPException(MagicMock(status=403), "nope")
    await PollView(bot, poll).vote(make_interaction(11), 0)
    assert load_polls()[555].votes[0] == {10, 11}
    assert poll.answered_msg_id is None


async def test_polls_without_expected_people_are_not_announced(bot: StdBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """Without expected respondents nobody can be last."""
    poll, channel = _track(bot, monkeypatch, expected_respondent_ids=[])
    await PollView(bot, poll).vote(make_interaction(10), 0)
    channel.send.assert_not_awaited()


async def test_votes_are_refused_once_the_poll_is_not_open(bot: StdBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """A stale vote button must not bring the old message back."""
    poll, _channel = _track(bot, monkeypatch)
    view = PollView(bot, poll)
    assert await view.interaction_check(make_interaction(10))
    poll.closed = True
    assert not await view.interaction_check(make_interaction(10))


async def test_finalizing_offers_only_unscheduled_dates(bot: StdBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """The second time round, the date that already has an event is left out."""
    poll, _channel = _track(bot, monkeypatch, scheduled={0: 1234}, dates=[4_000_000_000, 4_000_086_400])
    interaction = make_interaction()
    await FinalizeButton(bot, poll, 555).callback(interaction)
    options = interaction.response.send_modal.await_args.args[0].date.options
    assert [option.value for option in options] == ["1"]

    poll.scheduled[1] = 5678
    await start_finalizing(bot, poll, 555, interaction)
    assert "no dates left" in interaction.response.send_message.await_args.args[0]


async def test_closed_polls_expire_when_their_dates_are_over(bot: StdBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """The buttons go from both messages once the last date has ended everywhere, not before."""
    last = datetime(2026, 11, 29, tzinfo=UTC)
    changes = {"dates": [int(last.timestamp())], "votes": {0: {10, 11}}, "answered_msg_id": ANSWERED_ID}
    _poll, channel = _track(bot, monkeypatch, closed=True, **changes)

    await expire_polls(bot, last + timedelta(hours=35))
    assert 555 in bot.state.polls

    await expire_polls(bot, last + timedelta(hours=36))
    assert bot.state.polls == {}
    assert load_polls() == {}
    edits = channel.fetch_message.return_value.edit.await_args_list
    assert not edits[0].kwargs["view"].is_dispatchable()
    assert edits[1].kwargs["view"] is None
    assert "Works for everyone" in edits[1].kwargs["content"]


async def test_an_open_poll_closes_when_its_dates_are_over(bot: StdBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """A one-time poll nobody finalised is not kept forever; its message shows the result."""
    _poll, channel = _track(bot, monkeypatch, votes={0: {10}})
    await expire_polls(bot, datetime(1970, 1, 1, tzinfo=UTC))
    assert 555 in bot.state.polls
    await expire_polls(bot, datetime(2030, 1, 1, tzinfo=UTC))
    assert load_polls() == {}
    view = channel.fetch_message.return_value.edit.await_args.kwargs["view"]
    assert "Poll Closed" in layout_text(view)
    assert not view.is_dispatchable()
