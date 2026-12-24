"""The message of an open poll: its dates with a vote button each, and the buttons under them."""

import itertools
import logging
from typing import Self

import discord

from std_bot.bot import StdBot
from std_bot.domain.poll import PollData
from std_bot.embeds import build_votes_embed
from std_bot.poll_text import (
    cannot_attend_text,
    date_text,
    has_hidden_names,
    heading_text,
    hint_text,
    status_text,
    vote_count,
)
from std_bot.storage.polls import save_poll
from std_bot.ui.poll_mentions import allowed_mentions
from std_bot.ui.reminder import update_reminder
from std_bot.ui.result import start_finalizing, update_answered

log = logging.getLogger(__name__)

BUTTONS_PER_ROW = 5
# Discord allows 40 components in a message, and a date with its own button takes three.
MAX_DATES_WITH_OWN_BUTTON = 9


class MissingMessageError(RuntimeError):
    """A poll button was used on an interaction that has no message."""

    def __init__(self) -> None:
        """Build the error with its fixed message."""
        super().__init__("poll interaction has no message")


def message_id(interaction: discord.Interaction) -> int:
    """Return the id of the message a component interaction came from."""
    if interaction.message is None:
        raise MissingMessageError
    return interaction.message.id


class VoteButton(discord.ui.Button["PollView"]):
    """The button for one candidate date, green once everyone expected can make it."""

    def __init__(self, owner: "PollView", index: int, *, label: str) -> None:
        """Create the button for date number `index`."""
        won = index in owner.poll.winning_dates()
        super().__init__(
            label=label,
            emoji="✋",
            custom_id=f"vote_{index}",
            style=discord.ButtonStyle.success if won else discord.ButtonStyle.secondary,
        )
        self.owner = owner
        self.index = index

    async def callback(self, interaction: discord.Interaction) -> None:
        """Toggle the user's vote for this date."""
        await self.owner.vote(interaction, self.index)


class CannotAttendButton(discord.ui.Button["PollView"]):
    """The button beside "can't make any", which is an answer like a date and so sits among them."""

    def __init__(self, owner: "PollView") -> None:
        """Create the button, showing how many people pressed it."""
        super().__init__(
            label=str(len(owner.poll.cannot_attend)),
            emoji="🚫",
            custom_id="cannot_attend",
            style=discord.ButtonStyle.secondary,
        )
        self.owner = owner

    async def callback(self, interaction: discord.Interaction) -> None:
        """Toggle the user's "can't make any" mark."""
        await self.owner.toggle_cannot_attend(interaction)


class PollActions(discord.ui.ActionRow["PollView"]):
    """The buttons that are about the whole poll."""

    def __init__(self, owner: "PollView") -> None:
        """Create the row, with See Votes only if the poll had to cut its names."""
        super().__init__()
        self.owner = owner
        if not has_hidden_names(owner.poll):
            self.remove_item(self.see_votes)

    @discord.ui.button(label="See Votes", style=discord.ButtonStyle.primary, custom_id="see_votes")
    async def see_votes(self, interaction: discord.Interaction, _button: discord.ui.Button["PollView"]) -> None:
        """Show who voted for what, privately."""
        await interaction.response.send_message(embed=build_votes_embed(self.owner.poll), ephemeral=True)

    @discord.ui.button(label="Finalize Event", style=discord.ButtonStyle.success, custom_id="finalize")
    async def finalize(self, interaction: discord.Interaction, _button: discord.ui.Button["PollView"]) -> None:
        """Start picking the winning date."""
        await start_finalizing(self.owner.bot, self.owner.poll, message_id(interaction), interaction)


class PollView(discord.ui.LayoutView):
    """The whole message of an open poll, drawn from the poll as it is when the view is created.

    Persistent: it has no timeout and fixed custom ids, so it keeps working after a restart.
    """

    def __init__(self, bot: StdBot, poll: PollData) -> None:
        """Lay out `poll`."""
        super().__init__(timeout=None)
        self.bot = bot
        self.poll = poll
        if poll.mention_role_id is not None:
            self.add_item(discord.ui.TextDisplay(f"<@&{poll.mention_role_id}>"))
        box: discord.ui.Container[Self] = discord.ui.Container(accent_colour=discord.Color.blue())
        box.add_item(discord.ui.TextDisplay(heading_text(poll)))
        if len(poll.dates) <= MAX_DATES_WITH_OWN_BUTTON:
            self._add_dates(box)
        else:
            self._add_numbered_dates(box)
        self._add_cannot_attend(box)
        status = status_text(poll)
        if status:
            box.add_item(discord.ui.TextDisplay(status))
        box.add_item(discord.ui.TextDisplay(hint_text(poll)))
        self.actions = PollActions(self)
        box.add_item(self.actions)
        self.add_item(box)

    def _add_dates(self, box: discord.ui.Container[Self]) -> None:
        for index in range(len(self.poll.dates)):
            button = VoteButton(self, index, label=vote_count(self.poll, index))
            box.add_item(discord.ui.Section(date_text(self.poll, index), accessory=button))

    def _add_numbered_dates(self, box: discord.ui.Container[Self]) -> None:
        indexes = range(len(self.poll.dates))
        box.add_item(discord.ui.TextDisplay("\n".join(date_text(self.poll, index, numbered=True) for index in indexes)))
        for row in itertools.batched(indexes, BUTTONS_PER_ROW, strict=False):
            box.add_item(discord.ui.ActionRow(*(VoteButton(self, index, label=str(index + 1)) for index in row)))

    def _add_cannot_attend(self, box: discord.ui.Container[Self]) -> None:
        text = cannot_attend_text(self.poll)
        if self.poll.allow_cannot_attend:
            box.add_item(discord.ui.Section(text, accessory=CannotAttendButton(self)))
        elif self.poll.cannot_attend:
            # The option was switched off after some people had used it.
            box.add_item(discord.ui.TextDisplay(text))

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        """Refuse a button pressed just after voting ended, before the message changed for that user."""
        if self.poll.is_open:
            return True
        await interaction.response.send_message("This poll is no longer open.", ephemeral=True)
        return False

    async def update_message(self, interaction: discord.Interaction) -> None:
        """Save the poll and redraw its message."""
        save_poll(message_id(interaction), self.poll)
        # Clearing the content and embed converts a message posted before this layout existed.
        await interaction.response.edit_message(
            content=None,
            embed=None,
            view=PollView(self.bot, self.poll),
            allowed_mentions=allowed_mentions(self.poll),
        )
        await update_answered(self.bot, self.poll, message_id(interaction), responder_id=interaction.user.id)
        await update_reminder(self.bot, self.poll, message_id(interaction))

    async def vote(self, interaction: discord.Interaction, index: int) -> None:
        """Toggle a vote and refresh the poll message."""
        added = self.poll.toggle_vote(index, interaction.user.id)
        log.info(
            "vote_%s user=%s poll=%s date=%s",
            "added" if added else "removed",
            interaction.user.id,
            message_id(interaction),
            index,
        )
        await self.update_message(interaction)

    async def toggle_cannot_attend(self, interaction: discord.Interaction) -> None:
        """Toggle a "can't make any" mark and refresh the poll message."""
        added = self.poll.toggle_cannot_attend(interaction.user.id)
        log.info(
            "cannot_attend_%s user=%s poll=%s",
            "added" if added else "removed",
            interaction.user.id,
            message_id(interaction),
        )
        await self.update_message(interaction)
