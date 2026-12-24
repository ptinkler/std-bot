"""Deleting a member's data from /std."""

import os
import sqlite3
from contextlib import closing
from datetime import time
from pathlib import Path
from typing import Any

import pytest

from std_bot.backup.runner import run_backup
from std_bot.backup.settings import backup_dir
from std_bot.bot import StdBot
from std_bot.domain.poll import NOBODY, PollData, Reminder
from std_bot.domain.start_time import StartTime
from std_bot.storage.polls import load_polls, save_poll
from std_bot.storage.preferences import load_member_start, save_member_start
from std_bot.storage.recurring import load_recurring, save_recurring
from std_bot.ui.forget import ForgetView, forget_member
from std_bot.ui.poll_type import PollTypeView
from tests.factories import layout_text, make_channel, make_draft, make_guild, make_interaction, make_poll, serve_guild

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


async def test_confirming_erases_only_that_member_everywhere(bot: StdBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings, answers, expected lists and authorship go, in every server; other people's stay."""
    channel = _track(
        bot,
        monkeypatch,
        {
            1: make_poll(votes={0: {10, 11}, 1: {10}}, expected_respondent_ids=[10, 11], creator_id=10),
            2: make_poll(cannot_attend={10}, set_aside={10: [0]}, guild_id=99),
            3: make_poll(votes={0: {10, 11}}, closed=True, answered_by=10),
            4: make_poll(votes={0: {11}}),
        },
    )
    config = save_recurring(make_draft(creator_id=10, expected_respondent_ids=[10, 11]))
    bot.state.recurring[config.id] = config
    save_member_start(10, LONDON_19)
    save_member_start(11, LONDON_19)
    interaction = make_interaction(10)

    await ForgetView(bot).confirm.callback(interaction)

    assert load_member_start(10) is None
    assert load_member_start(11) == LONDON_19
    polls = load_polls()
    assert polls == bot.state.polls
    assert polls[1].votes == {0: {11}, 1: set()}
    assert (polls[1].expected_respondent_ids, polls[1].creator_id) == ([11], NOBODY)
    assert (polls[2].cannot_attend, polls[2].set_aside) == (set(), {})
    assert (polls[3].votes, polls[3].answered_by) == ({0: {11}}, None)
    assert load_recurring() == bot.state.recurring
    assert (config.expected_respondent_ids, config.creator_id) == ([11], NOBODY)
    assert {call.args[0] for call in channel.fetch_message.await_args_list} == {1, 2, 3}
    assert "has deleted everything" in interaction.edit_original_response.await_args.kwargs["content"]


async def test_no_file_mentions_the_member_afterwards(bot: StdBot, tmp_path: Path) -> None:
    """Their id is gone from the bytes of the database and the backups, whose dates are unchanged."""
    member = 987654321012345678
    save_poll(1, make_poll(votes={0: {member}}, expected_respondent_ids=[member], creator_id=member))
    save_recurring(make_draft(creator_id=5, expected_respondent_ids=[member]))
    bot.state.polls.update(load_polls())
    backup = run_backup(backup_dir(), keep=2)
    os.utime(backup, (1000, 1000))
    assert str(member).encode() in backup.read_bytes()

    assert await forget_member(bot, member) == 0

    for path in (tmp_path / "polls.db", backup):
        assert str(member).encode() not in path.read_bytes()
    assert backup.stat().st_mtime == 1000


async def test_a_backup_from_an_older_version_is_erased_too(bot: StdBot) -> None:
    """Early databases lack the newer tables and columns."""
    backup_dir().mkdir()
    path = backup_dir() / "polls-20260101-000000.db"
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("CREATE TABLE recurring_polls (id INTEGER PRIMARY KEY, creator_id INTEGER)")
        connection.execute("INSERT INTO recurring_polls VALUES (1, 10)")
    assert await forget_member(bot, 10) == 0
    with closing(sqlite3.connect(path)) as connection:
        assert connection.execute("SELECT creator_id FROM recurring_polls").fetchone() == (NOBODY,)


async def test_a_backup_that_cannot_be_erased_is_admitted(bot: StdBot) -> None:
    """The member must not be told everything is gone when it is not."""
    backup_dir().mkdir()
    (backup_dir() / "polls-20260101-000000.db").write_bytes(b"not a database, but long enough to be read as one" * 20)
    interaction = make_interaction(10)
    await ForgetView(bot).confirm.callback(interaction)
    assert "1 backup(s) could not be changed" in interaction.edit_original_response.await_args.kwargs["content"]


async def test_the_answered_message_drops_the_name(bot: StdBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """Even when nobody is left on the expected list."""
    poll = make_poll(votes={0: {10}}, expected_respondent_ids=[10], answered_by=10, answered_msg_id=888)
    channel = _track(bot, monkeypatch, {1: poll})
    await forget_member(bot, 10)
    assert "<@10>" not in channel.fetch_message.return_value.edit.await_args.kwargs["content"]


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
    interaction.edit_original_response.assert_awaited_once()
    channel.fetch_message.assert_not_awaited()
