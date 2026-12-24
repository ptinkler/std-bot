"""The reminder message after it has been posted."""

from typing import Any

import pytest

from std_bot.bot import StdBot
from std_bot.domain.poll import PollData, Reminder
from std_bot.storage.polls import load_polls, save_poll
from std_bot.ui.cancel_poll import CancelPollView
from std_bot.ui.poll_view import PollView
from std_bot.ui.reminder import post_reminder, update_reminder
from std_bot.ui.result import show_result
from tests.factories import make_channel, make_guild, make_interaction, make_poll, serve_guild


def _reminded(bot: StdBot, monkeypatch: pytest.MonkeyPatch) -> tuple[PollData, Any, Any]:
    """Track a poll that reminded 10 and 11; return it, its channel and the reminder message."""
    channel = make_channel(999)
    serve_guild(bot, monkeypatch, make_guild(channel))
    reminder = Reminder(msg_id=999, resets_at=1234, user_ids=[10, 11])
    poll = make_poll(expected_respondent_ids=[10, 11, 12], reminder=reminder)
    bot.state.polls[555] = poll
    save_poll(555, poll)
    return poll, channel, channel.fetch_message.return_value


async def test_names_drop_off_as_people_answer(bot: StdBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """The message is edited for the first answer and deleted at the last, even if someone else is still missing."""
    poll, channel, message = _reminded(bot, monkeypatch)

    await PollView(bot, poll).vote(make_interaction(10), 0)
    content = message.edit.await_args.kwargs["content"]
    assert "<@11>" in content
    assert "<@10>" not in content
    message.delete.assert_not_awaited()

    await PollView(bot, poll).actions.cannot_attend.callback(make_interaction(11))
    message.delete.assert_awaited_once()
    channel.fetch_message.assert_awaited_with(999)
    assert load_polls()[555].reminder is None


async def test_an_unchanged_reminder_is_not_edited(bot: StdBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """Votes by people it does not name leave it alone."""
    poll, _channel, message = _reminded(bot, monkeypatch)
    await update_reminder(bot, poll, 555)
    message.content = message.edit.await_args.kwargs["content"]
    message.edit.reset_mock()
    await PollView(bot, poll).vote(make_interaction(12), 0)
    message.edit.assert_not_awaited()


@pytest.mark.parametrize("change", [{"closed": True}, {"scheduled": {0: 1234}}])
async def test_it_goes_when_the_poll_closes_or_is_finalised(
    bot: StdBot, monkeypatch: pytest.MonkeyPatch, change: dict[str, Any]
) -> None:
    """Nobody can answer any more, whoever is still missing."""
    poll, _channel, message = _reminded(bot, monkeypatch)
    for name, value in change.items():
        setattr(poll, name, value)
    await show_result(bot, poll, 555)
    message.delete.assert_awaited_once()


async def test_it_goes_when_the_poll_is_cancelled(bot: StdBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """Both the poll and its reminder are deleted, and the poll is not stored again."""
    _poll, channel, message = _reminded(bot, monkeypatch)
    await CancelPollView(bot, 555).confirm.callback(make_interaction())
    assert [call.args[0] for call in channel.fetch_message.await_args_list] == [555, 999]
    assert message.delete.await_count == 2
    assert load_polls() == {}


async def test_an_answer_while_it_is_being_sent_still_counts(bot: StdBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """The message is checked once more after it was posted."""
    poll, channel, message = _reminded(bot, monkeypatch)
    poll.reminder = None
    sent = channel.send.return_value

    async def answer_meanwhile(_text: str) -> Any:
        poll.toggle_vote(0, 10)
        return sent

    channel.send.side_effect = answer_meanwhile
    await post_reminder(bot, channel, 555, resets_at=1234, pending=[10])
    message.delete.assert_awaited_once()
