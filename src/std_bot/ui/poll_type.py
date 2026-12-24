"""The first screen of /std: one-time, recurring, manage polls, or forget me."""

from typing import Self

import discord

from std_bot.bot import StdBot
from std_bot.ui.cancel_poll import OpenPollSelect, open_polls_in
from std_bot.ui.forget import FORGET_PROMPT, ForgetView
from std_bot.ui.one_time import EventModal
from std_bot.ui.recurring.manage import ManageRecurringView
from std_bot.ui.recurring.setup import RecurringSetupModal


class PollTypeView(discord.ui.View):
    """Buttons for choosing what to do."""

    def __init__(self, bot: StdBot) -> None:
        """Create the view."""
        super().__init__(timeout=120)
        self.bot = bot

    @discord.ui.button(label="One-time Poll", style=discord.ButtonStyle.primary, row=0)
    async def one_time(self, interaction: discord.Interaction, _button: discord.ui.Button[Self]) -> None:
        """Start creating a one-time poll."""
        await interaction.response.send_modal(EventModal(self.bot))

    @discord.ui.button(label="Weekly Recurring Poll", style=discord.ButtonStyle.secondary, row=0)
    async def recurring(self, interaction: discord.Interaction, _button: discord.ui.Button[Self]) -> None:
        """Start setting up a weekly recurring poll."""
        await interaction.response.send_modal(RecurringSetupModal(self.bot))

    @discord.ui.button(label="Manage Polls", style=discord.ButtonStyle.danger, row=1)
    async def manage(self, interaction: discord.Interaction, _button: discord.ui.Button[Self]) -> None:
        """List this server's recurring polls and open polls."""
        configs = [config for config in self.bot.state.recurring.values() if config.guild_id == interaction.guild_id]
        polls = open_polls_in(self.bot, interaction.guild_id)
        if not configs and not polls:
            await interaction.response.send_message("No recurring or open polls in this server.", ephemeral=True)
            return
        view = ManageRecurringView(self.bot, configs) if configs else discord.ui.View(timeout=120)
        if polls:
            view.add_item(OpenPollSelect(self.bot, polls))
        await interaction.response.send_message("Manage polls:", view=view, ephemeral=True)

    @discord.ui.button(label="Forget Me", style=discord.ButtonStyle.secondary, row=2)
    async def forget(self, interaction: discord.Interaction, _button: discord.ui.Button[Self]) -> None:
        """Explain what would be deleted about the user, and ask to confirm."""
        await interaction.response.send_message(FORGET_PROMPT, view=ForgetView(self.bot), ephemeral=True)
