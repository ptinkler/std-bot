"""Step 1: one form with the date, start time, timezone and voice channel."""

from datetime import UTC, datetime
from typing import Self

import discord

from std_bot.domain.poll import PollData
from std_bot.domain.schedule import is_past
from std_bot.domain.start_time import StartTime
from std_bot.domain.timezones import TIMEZONES
from std_bot.parsing import parse_time
from std_bot.poll_text import vote_count
from std_bot.storage.preferences import load_member_start
from std_bot.timestamps import date_label
from std_bot.ui.fields import TextField
from std_bot.ui.finalize.confirm import ChangeView, ConfirmView
from std_bot.ui.finalize.context import EventChoice, FinalizeContext, FormValues

BAD_TIME = "Couldn't read the time **{time}**. Use something like `19:00` or `7:00 PM`."
IN_THE_PAST = "<t:{event_ts}:F> has already passed. Pick a later date or time."
CONFIRM = (
    "**{name}**: <t:{event_ts}:F>{place}\n"
    "-# Shown in your local time. If that's not the time you meant, press Change and check the timezone."
)


def available_dates(poll: PollData, now: datetime) -> list[int]:
    """Return the indexes of the dates worth offering, best first.

    Leaves out dates that are over or already have an event, and dates nobody can make unless that is all of them.
    """
    free = [index for index, date in enumerate(poll.dates) if index not in poll.scheduled and not is_past(date, now)]
    voted = [index for index in free if poll.attendees(index)]
    return sorted(voted or free, key=lambda index: -len(poll.attendees(index)))


class FinalizeForm(discord.ui.Modal):
    """The form; dates and timezones are plain text because Discord menus cannot show timestamps."""

    def __init__(self, context: FinalizeContext, dates: list[int], values: FormValues, *, editing: bool) -> None:
        """Create the form offering `dates`, filled in with `values`.

        Args:
            context: The poll being finalised.
            dates: Indexes of the dates to offer, best first; must not be empty.
            values: What to fill in.
            editing: Whether the form was opened from the private confirmation, which it then replaces.
        """
        super().__init__(title="Finalize Event")
        self.context = context
        self.dates = dates
        self.editing = editing
        poll = context.poll
        chosen = values.date_index if values.date_index in dates else dates[0]
        self.date: discord.ui.Select[Self] = discord.ui.Select(
            options=[
                discord.SelectOption(
                    label=date_label(poll.dates[index]),
                    description=f"{vote_count(poll, index)} can make it",
                    value=str(index),
                    default=index == chosen,
                )
                for index in dates
            ],
        )
        self.time_input = TextField(
            placeholder="e.g. 19:00 or 7:00 PM", max_length=10, default=values.time_text or None
        )
        self.zone: discord.ui.Select[Self] = discord.ui.Select(
            placeholder="Your timezone...",
            options=[
                discord.SelectOption(label=label, value=zone, default=zone == values.zone) for zone, label in TIMEZONES
            ],
        )
        self.voice: discord.ui.ChannelSelect[Self] = discord.ui.ChannelSelect(
            placeholder="No voice channel",
            channel_types=[discord.ChannelType.voice],
            min_values=0,
            required=False,
        )
        if values.voice_channel is not None:
            self.voice.default_values = [
                discord.SelectDefaultValue(id=values.voice_channel.id, type=discord.SelectDefaultValueType.channel)
            ]
        self.add_item(discord.ui.Label(text="Date", description="In the timezone below", component=self.date))
        self.add_item(discord.ui.Label(text="Start time", component=self.time_input))
        self.add_item(discord.ui.Label(text="Timezone", description="Remembered for you", component=self.zone))
        self.add_item(discord.ui.Label(text="Voice channel (optional)", component=self.voice))

    def _values(self) -> FormValues:
        return FormValues(
            date_index=int(self.date.values[0]),
            time_text=self.time_input.value,
            zone=self.zone.values[0],
            voice_channel=self.voice.values[0] if self.voice.values else None,
        )

    async def _reply(self, interaction: discord.Interaction, text: str, view: discord.ui.View) -> None:
        if self.editing:
            await interaction.response.edit_message(content=text, view=view)
        else:
            await interaction.response.send_message(text, view=view, ephemeral=True)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        """Check the time, then ask to confirm it as the user's own Discord shows it."""
        values = self._values()

        async def change(again: discord.Interaction) -> None:
            await open_form(self.context, again, values, editing=True)

        at = parse_time(values.time_text)
        if at is None or values.date_index is None or values.zone is None:
            await self._reply(interaction, BAD_TIME.format(time=values.time_text), ChangeView(change))
            return
        choice = EventChoice(values.date_index, StartTime(at, values.zone), values.voice_channel)
        event_ts = choice.event_ts(self.context.poll)
        if event_ts <= datetime.now(UTC).timestamp():
            await self._reply(interaction, IN_THE_PAST.format(event_ts=event_ts), ChangeView(change))
            return
        place = f" in <#{values.voice_channel.id}>" if values.voice_channel else ""
        text = CONFIRM.format(name=self.context.poll.event_name, event_ts=event_ts, place=place)
        await self._reply(interaction, text, ConfirmView(self.context, choice, change))


async def open_form(
    context: FinalizeContext, interaction: discord.Interaction, values: FormValues | None = None, *, editing: bool
) -> None:
    """Show the form, filled in with `values` or else with what this member used last time."""
    dates = available_dates(context.poll, datetime.now(UTC))
    if not dates:
        await interaction.response.send_message("There are no dates left to schedule.", ephemeral=True)
        return
    if values is None:
        last = load_member_start(interaction.user.id)
        values = FormValues(time_text=last.text, zone=last.zone) if last else FormValues()
    await interaction.response.send_modal(FinalizeForm(context, dates, values, editing=editing))
