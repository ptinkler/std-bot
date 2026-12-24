"""Step 2: confirm the time, or go back to the form."""

from collections.abc import Awaitable, Callable
from typing import Self

import discord

from std_bot.ui.finalize.context import EventChoice, FinalizeContext
from std_bot.ui.finalize.event import finalize_poll

TIMEOUT_SECONDS = 600

type Reopen = Callable[[discord.Interaction], Awaitable[None]]


class ChangeView(discord.ui.View):
    """Only the way back to the form, for when the choice cannot be used."""

    def __init__(self, reopen: Reopen) -> None:
        """Create the view; `reopen` shows the form again as it was filled in."""
        super().__init__(timeout=TIMEOUT_SECONDS)
        self.reopen = reopen

    @discord.ui.button(label="Change", style=discord.ButtonStyle.secondary)
    async def change(self, interaction: discord.Interaction, _button: discord.ui.Button[Self]) -> None:
        """Go back to the form."""
        await self.reopen(interaction)


class ConfirmView(discord.ui.View):
    """Create the event, or go back to the form."""

    def __init__(self, context: FinalizeContext, choice: EventChoice, reopen: Reopen) -> None:
        """Create the view for `choice`; `reopen` shows the form again as it was filled in."""
        super().__init__(timeout=TIMEOUT_SECONDS)
        self.context = context
        self.choice = choice
        self.reopen = reopen

    @discord.ui.button(label="Create Event", style=discord.ButtonStyle.success)
    async def create(self, interaction: discord.Interaction, _button: discord.ui.Button[Self]) -> None:
        """Create the event."""
        await finalize_poll(self.context, interaction, self.choice)

    @discord.ui.button(label="Change", style=discord.ButtonStyle.secondary)
    async def change(self, interaction: discord.Interaction, _button: discord.ui.Button[Self]) -> None:
        """Go back to the form."""
        await self.reopen(interaction)
