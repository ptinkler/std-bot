"""The /std-help command."""

import discord
from discord import app_commands

from std_bot.config import PRIVACY_POLICY_URL

HELP_FIELDS = (
    (
        "/std → One-time Poll",
        (
            "Creates a poll with selectable dates from the next 25 days.\n"
            "Members click dates to toggle availability.\n"
            "Creator can **Finalize** to pick a date and schedule a Discord event, "
            "or cancel the poll from **/std → Manage Polls**."
        ),
    ),
    (
        "/std → Weekly Recurring Poll",
        (
            "Posts a new availability poll automatically every week.\n"
            "You pick: poll name, which weekday to post, what time, and timezone.\n"
            "Optionally ping a role when the poll goes out.\n"
            "Optionally set **expected respondents** — a list of people and/or a whole role. "
            "Anyone expected who hasn't responded ~24h before the poll resets gets an @ping "
            "in the channel. Once they have all responded, the bot posts the best dates with a **Finalize** button.\n"
            "Each poll shows **Mon-Sun of the following week** for members to vote on.\n"
            "When the new poll posts, last week's shrinks to its result and can be finalized until its dates pass.\n"
            "Dates show the start time last used to finalize it, in everyone's own timezone."
        ),
    ),
    (
        '🚫 "Can\'t make any" option',
        (
            "Both poll types can offer a **Can't make any** button (toggle it on/off when creating).\n"
            "Ticking it counts as responding, so expected respondents who genuinely can't "
            "attend won't be reminded. Pressing it again brings back the dates you had ticked."
        ),
    ),
    (
        "/std → Manage Polls",
        (
            "Lists the recurring polls and open polls in this server.\n"
            "Poll creator or server admins can **edit** the name, day, time, mention role, "
            "expected respondents, and the can't-make-any option, or **cancel** a recurring or open poll."
        ),
    ),
    (
        "/std → Forget Me",
        (
            "Deletes everything the bot stores about you, in every server and in its backups.\n"
            "The bot knows you only by your Discord user ID. "
            f"[Privacy policy]({PRIVACY_POLICY_URL})"
        ),
    ),
)


def build_help_embed() -> discord.Embed:
    """Return the help text as an embed."""
    embed = discord.Embed(title="📅 STD Bot — Help", color=discord.Color.blurple())
    for name, value in HELP_FIELDS:
        embed.add_field(name=name, value=value, inline=False)
    embed.set_footer(text="Votes are saved across bot restarts.")
    return embed


def register_help(tree: app_commands.CommandTree) -> None:
    """Add /std-help to a command tree."""

    @tree.command(name="std-help", description="How to use the STD availability poll bot")
    async def std_help(interaction: discord.Interaction) -> None:
        await interaction.response.send_message(embed=build_help_embed(), ephemeral=True)
