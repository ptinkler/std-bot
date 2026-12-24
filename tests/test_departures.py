"""Erasing data after members or the bot leave a server."""

from datetime import time
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from std_bot.backup.runner import run_backup
from std_bot.backup.settings import backup_dir
from std_bot.bot import StdBot
from std_bot.departures import catch_up_on_departures, guild_left, member_left, register_departures
from std_bot.domain.start_time import StartTime
from std_bot.storage.polls import load_polls, save_poll
from std_bot.storage.preferences import load_member_start, save_member_start
from std_bot.storage.recurring import load_recurring, save_recurring
from tests.factories import make_draft, make_poll

HOME, OTHER = 2, 99
LEAVER, STAYER = 987654321012345678, 11


def _error(kind: type[discord.HTTPException], status: int) -> discord.HTTPException:
    return kind(MagicMock(status=status), "no")


def _guild(guild_id: int, members: set[int], error: discord.HTTPException | None = None) -> Any:
    """Return a server with these members; asking Discord about anyone else raises `error`, by default "not found"."""
    guild = MagicMock(spec=discord.Guild, id=guild_id)

    def get_member(user_id: int) -> Any:
        return MagicMock() if user_id in members else None

    guild.get_member.side_effect = get_member
    guild.fetch_member = AsyncMock(side_effect=error or _error(discord.NotFound, 404))
    guild.get_channel.return_value = None
    return guild


def _serve(bot: StdBot, monkeypatch: pytest.MonkeyPatch, *guilds: Any) -> None:
    by_id = {guild.id: guild for guild in guilds}
    monkeypatch.setattr(StdBot, "guilds", property(lambda _bot: list(guilds)))
    monkeypatch.setattr(bot, "get_guild", by_id.get)
    monkeypatch.setattr(bot, "fetch_guild", AsyncMock(side_effect=_error(discord.NotFound, 404)))


@pytest.fixture(autouse=True)
def stored(bot: StdBot) -> None:
    """Store a poll and a weekly poll in two servers, both involving the leaver and the stayer."""
    for msg_id, guild_id in ((1, HOME), (2, OTHER)):
        poll = make_poll(guild_id=guild_id, votes={0: {LEAVER, STAYER}}, creator_id=STAYER)
        save_poll(msg_id, poll)
        bot.state.polls[msg_id] = poll
        config = save_recurring(
            make_draft(guild_id=guild_id, creator_id=STAYER, expected_respondent_ids=[LEAVER, STAYER])
        )
        bot.state.recurring[config.id] = config
    for user_id in (LEAVER, STAYER):
        save_member_start(user_id, StartTime(time(19, 0), "Europe/London"))


def _assert_erased_from_home_only(bot: StdBot) -> None:
    assert load_polls() == bot.state.polls
    assert load_recurring() == bot.state.recurring
    assert (bot.state.polls[1].votes, bot.state.polls[2].votes) == ({0: {STAYER}}, {0: {LEAVER, STAYER}})
    expected = {config.guild_id: config.expected_respondent_ids for config in bot.state.recurring.values()}
    assert expected == {HOME: [STAYER], OTHER: [LEAVER, STAYER]}


async def test_leaving_one_server_keeps_the_others(bot: StdBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """Only that server's data goes, and the settings stay while another server is shared."""
    _serve(bot, monkeypatch, _guild(HOME, {STAYER}), _guild(OTHER, {LEAVER, STAYER}))
    await member_left(bot, HOME, LEAVER)
    _assert_erased_from_home_only(bot)
    assert load_member_start(LEAVER) is not None


async def test_leaving_the_last_server_erases_the_settings(bot: StdBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """Nothing about them is left, in the backups either."""
    await guild_left_quietly(bot, monkeypatch)
    backup = run_backup(backup_dir(), keep=2)
    assert str(LEAVER).encode() in backup.read_bytes()
    _serve(bot, monkeypatch, _guild(HOME, {STAYER}))
    await member_left(bot, HOME, LEAVER)
    assert load_member_start(LEAVER) is None
    assert load_member_start(STAYER) is not None
    assert str(LEAVER).encode() not in backup.read_bytes()


async def guild_left_quietly(bot: StdBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove the bot from the other server while both members are still at home."""
    _serve(bot, monkeypatch, _guild(HOME, {LEAVER, STAYER}))
    await guild_left(bot, OTHER)


async def test_removing_the_bot_erases_the_server(bot: StdBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """Its polls and weekly polls go; the settings of members still shared stay."""
    await guild_left_quietly(bot, monkeypatch)
    assert list(load_polls()) == list(bot.state.polls) == [1]
    assert [config.guild_id for config in load_recurring().values()] == [HOME]
    assert load_recurring() == bot.state.recurring
    assert load_member_start(LEAVER) is not None


async def test_departures_while_offline_are_caught_up_on(bot: StdBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """At start-up, members Discord no longer finds are erased."""
    _serve(bot, monkeypatch, _guild(HOME, {STAYER}), _guild(OTHER, {LEAVER, STAYER}))
    await catch_up_on_departures(bot)
    _assert_erased_from_home_only(bot)


async def test_a_server_that_removed_the_bot_while_offline_is_erased(
    bot: StdBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Discord says it does not know the server."""
    _serve(bot, monkeypatch, _guild(HOME, {LEAVER, STAYER}))
    await catch_up_on_departures(bot)
    assert list(load_polls()) == [1]


async def test_nothing_is_erased_when_discord_cannot_say(bot: StdBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """An outage must not look like everybody left."""
    outage = _error(discord.HTTPException, 503)
    _serve(bot, monkeypatch, _guild(HOME, set(), outage))
    monkeypatch.setattr(bot, "fetch_guild", AsyncMock(side_effect=outage))
    before = load_polls()
    await catch_up_on_departures(bot)
    assert load_polls() == before
    assert load_member_start(LEAVER) is not None


async def test_the_events_are_listened_for(bot: StdBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """Discord's events lead to the erasure."""
    _serve(bot, monkeypatch, _guild(OTHER, {LEAVER, STAYER}))
    register_departures(bot)
    listeners: Any = bot
    await listeners.on_raw_member_remove(MagicMock(guild_id=HOME, user=MagicMock(id=LEAVER)))
    _assert_erased_from_home_only(bot)
    await listeners.on_guild_remove(MagicMock(id=HOME))
    assert list(load_polls()) == [2]
