"""Lookups on a Discord guild."""

import discord

from std_bot.domain.poll import PollData


def resolve_expected_ids(guild: discord.Guild | None, role_id: int | None, user_ids: list[int]) -> list[int]:
    """Return the expected respondents: the listed users plus the non-bot members of the role, sorted."""
    ids = set(user_ids)
    if role_id and guild is not None:
        role = guild.get_role(role_id)
        if role is not None:
            ids |= {member.id for member in role.members if not member.bot}
    return sorted(ids)


def poll_channel(client: discord.Client, poll: PollData) -> discord.abc.Messageable | None:
    """Return the channel a poll was posted in, or None if it can no longer be found."""
    guild = client.get_guild(poll.guild_id)
    channel = guild.get_channel(poll.channel_id) if guild else None
    return channel if isinstance(channel, discord.abc.Messageable) else None
