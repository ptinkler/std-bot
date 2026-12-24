"""Erasing data that is no longer needed because a member left a server, or the bot did."""

import asyncio
import logging
from functools import partial

import discord

from std_bot.backup.erase import erase_from_backups
from std_bot.backup.settings import backup_dir
from std_bot.bot import StdBot
from std_bot.database.engine import get_engine
from std_bot.domain.poll import NOBODY
from std_bot.storage.erasure import erase_guild, erase_member_settings
from std_bot.storage.preferences import members_with_settings
from std_bot.ui.forget import forget_member

log = logging.getLogger(__name__)


async def _is_member(guild: discord.Guild, user_id: int) -> bool:
    """Return whether a user is in a server; only a clear "no" from Discord counts as having left."""
    if guild.get_member(user_id) is not None:
        return True
    try:
        await guild.fetch_member(user_id)
    except discord.NotFound:
        return False
    except discord.HTTPException:
        log.warning("could not check a member of guild=%d, assuming they are still there", guild.id)
    return True


async def _forget_settings_unless_shared(bot: StdBot, user_id: int) -> None:
    """Erase a member's saved timezone and start time if they are in no server with the bot any more."""
    for guild in bot.guilds:
        if await _is_member(guild, user_id):
            return
    erase = partial(erase_member_settings, user_id=user_id)
    erase(get_engine())
    await asyncio.to_thread(erase_from_backups, backup_dir(), erase)


async def member_left(bot: StdBot, guild_id: int, user_id: int) -> None:
    """Erase a member from the polls of a server they left, and their settings if it was the last one shared."""
    await forget_member(bot, user_id, guild_id=guild_id)
    await _forget_settings_unless_shared(bot, user_id)


async def guild_left(bot: StdBot, guild_id: int) -> None:
    """Erase everything about a server the bot is no longer in."""
    state = bot.state
    state.polls = {msg_id: poll for msg_id, poll in state.polls.items() if poll.guild_id != guild_id}
    state.recurring = {key: config for key, config in state.recurring.items() if config.guild_id != guild_id}
    erase = partial(erase_guild, guild_id=guild_id)
    erase(get_engine())
    failed = await asyncio.to_thread(erase_from_backups, backup_dir(), erase)
    log.info("server data erased guild=%d backups failed=%d", guild_id, failed)
    for user_id in members_with_settings():
        await _forget_settings_unless_shared(bot, user_id)


def _known_members(bot: StdBot) -> dict[int, set[int]]:
    """Return the users stored for each server."""
    known: dict[int, set[int]] = {}
    for item in (*bot.state.polls.values(), *bot.state.recurring.values()):
        known.setdefault(item.guild_id, set()).update(item.known_users() - {NOBODY})
    return known


async def _is_gone(bot: StdBot, guild_id: int) -> bool:
    try:
        await bot.fetch_guild(guild_id)
    except discord.NotFound:
        return True
    except discord.HTTPException:
        log.warning("could not check guild=%d, assuming the bot is still in it", guild_id)
    return False


async def catch_up_on_departures(bot: StdBot) -> None:
    """Erase whoever left, and any server that removed the bot, while it was offline."""
    for guild_id, user_ids in _known_members(bot).items():
        guild = bot.get_guild(guild_id)
        if guild is None:
            if await _is_gone(bot, guild_id):
                await guild_left(bot, guild_id)
            continue
        for user_id in user_ids:
            if not await _is_member(guild, user_id):
                await member_left(bot, guild_id, user_id)
    for user_id in members_with_settings():
        await _forget_settings_unless_shared(bot, user_id)


def register_departures(bot: StdBot) -> None:
    """Listen for members leaving and for the bot being removed from a server."""

    @bot.event
    async def on_raw_member_remove(payload: discord.RawMemberRemoveEvent) -> None:
        await member_left(bot, payload.guild_id, payload.user.id)

    @bot.event
    async def on_guild_remove(guild: discord.Guild) -> None:
        await guild_left(bot, guild.id)
