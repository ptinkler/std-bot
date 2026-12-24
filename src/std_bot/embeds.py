"""The private "See Votes" embed."""

import discord

from std_bot.domain.poll import PollData
from std_bot.formatting import mention_limited, person_count
from std_bot.timestamps import format_candidate

# An embed field holds 1024 characters, about this many mentions.
MAX_MENTIONS_PER_FIELD = 40


def build_votes_embed(poll: PollData) -> discord.Embed:
    """Return the private "See Votes" embed: everyone who voted for each date."""
    embed = discord.Embed(title=f"📅 {poll.event_name} — Votes", color=discord.Color.blurple())
    for index in range(len(poll.dates)):
        voters = poll.voters(index)
        embed.add_field(
            name=f"{format_candidate(poll, index)} — {len(voters)} {person_count(len(voters))}",
            value=mention_limited(sorted(voters), MAX_MENTIONS_PER_FIELD) or "*no votes*",
            inline=False,
        )
    if poll.cannot_attend:
        embed.add_field(
            name=f"🚫 Can't make any — {len(poll.cannot_attend)}",
            value=mention_limited(sorted(poll.cannot_attend), MAX_MENTIONS_PER_FIELD),
            inline=False,
        )
    if poll.expected_respondent_ids:
        pending = poll.pending()
        embed.add_field(
            name="⏳ Expected but not yet responded",
            value=mention_limited(pending, MAX_MENTIONS_PER_FIELD) or "*everyone has responded*",
            inline=False,
        )
    return embed
