"""Who a poll message may ping."""

import discord

from std_bot.domain.poll import PollData


def allowed_mentions(poll: PollData) -> discord.AllowedMentions:
    """Allow only the poll's role to be pinged; the voters and awaited people named in the message are not."""
    roles = [discord.Object(poll.mention_role_id)] if poll.mention_role_id is not None else False
    return discord.AllowedMentions(everyone=False, users=False, roles=roles, replied_user=False)
