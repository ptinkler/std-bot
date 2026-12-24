"""The form that picks the date, time, timezone and voice channel of an event."""

from datetime import UTC, datetime, time, timedelta
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from std_bot.bot import StdBot
from std_bot.domain.start_time import StartTime
from std_bot.storage.preferences import save_member_start
from std_bot.ui.finalize.confirm import ChangeView, ConfirmView
from std_bot.ui.finalize.context import FinalizeContext, FormValues
from std_bot.ui.finalize.form import FinalizeForm, available_dates, open_form
from tests.factories import make_interaction, make_poll

NOW = datetime.now(UTC)
TODAY = NOW.replace(hour=0, minute=0, second=0, microsecond=0)
LONDON_19 = StartTime(time(19, 0), "Europe/London")


def _dates(*days: int) -> list[int]:
    return [int((TODAY + timedelta(days=day)).timestamp()) for day in days]


def _context(bot: StdBot, **changes: object) -> FinalizeContext:
    poll = make_poll(**{"dates": _dates(3, 4, 5), "expected_respondent_ids": [10, 11], **changes})
    return FinalizeContext(bot, poll, 555, AsyncMock())


async def _opened(context: FinalizeContext, user_id: int = 1) -> FinalizeForm:
    interaction = make_interaction(user_id)
    await open_form(context, interaction, editing=False)
    return interaction.response.send_modal.await_args.args[0]


def _defaults(select: discord.ui.Select[Any]) -> list[str]:
    return [option.value for option in select.options if option.default]


def _fill(monkeypatch: pytest.MonkeyPatch, form: FinalizeForm, *, at: str, day: int = 0, voice: Any = None) -> None:
    """Make the form's fields return what a member entered, with London as the timezone."""
    picked: dict[object, list[Any]] = {
        form.date: [str(day)],
        form.zone: ["Europe/London"],
        form.voice: [voice] if voice else [],
    }
    for kind in (discord.ui.Select, discord.ui.ChannelSelect):
        monkeypatch.setattr(kind, "values", property(lambda item: picked[item]))
    monkeypatch.setattr(discord.ui.TextInput, "value", property(lambda _item: at))


def test_dates_are_offered_best_first() -> None:
    """Dates that are over, scheduled or without votes are left out."""
    votes = {0: {10}, 1: {10}, 2: {10, 11}, 3: {10, 11}}
    poll = make_poll(dates=_dates(-3, 1, 2, 3, 4), votes=votes, scheduled={3: 1}, expected_respondent_ids=[10, 11])
    assert available_dates(poll, NOW) == [2, 1]


def test_every_date_is_offered_when_nobody_voted() -> None:
    """Someone may still settle on a date by talking about it."""
    assert available_dates(make_poll(dates=_dates(1, 2)), NOW) == [0, 1]


async def test_the_first_form_preselects_the_winner_but_no_timezone(bot: StdBot) -> None:
    """A wrong guess at the timezone would go unnoticed, so it has to be chosen once."""
    form = await _opened(_context(bot, votes={0: {10}, 1: {10, 11}}))
    assert _defaults(form.date) == ["1"]
    assert form.date.options[0].description == "2/2 can make it"
    assert _defaults(form.zone) == []
    assert form.time_input.default is None
    assert len(form.to_dict()["components"]) == 4


async def test_each_member_gets_their_own_time_and_timezone(bot: StdBot) -> None:
    """What one member used is not suggested to another."""
    save_member_start(1, LONDON_19)
    save_member_start(2, StartTime(time(14, 30), "America/New_York"))
    context = _context(bot)
    mine, theirs, new = [await _opened(context, user_id) for user_id in (1, 2, 3)]
    assert (mine.time_input.default, _defaults(mine.zone)) == ("19:00", ["Europe/London"])
    assert (theirs.time_input.default, _defaults(theirs.zone)) == ("14:30", ["America/New_York"])
    assert (new.time_input.default, _defaults(new.zone)) == (None, [])


async def test_submitting_asks_to_confirm_in_the_members_local_time(
    bot: StdBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Discord renders the timestamp, so a wrong timezone shows up as a wrong time."""
    context = _context(bot)
    form = await _opened(context)
    voice = MagicMock(id=44)
    _fill(monkeypatch, form, at="7pm", day=1, voice=voice)
    interaction = make_interaction()

    await form.on_submit(interaction)

    args, kwargs = interaction.response.send_message.await_args
    assert f"<t:{LONDON_19.on(context.poll.dates[1])}:F> in <#44>" in args[0]
    assert kwargs["ephemeral"] is True
    view = kwargs["view"]
    assert isinstance(view, ConfirmView)
    assert (view.choice.date_index, view.choice.start, view.choice.voice_channel) == (1, LONDON_19, voice)


@pytest.mark.parametrize(
    ("at", "day", "message"), [("late", 0, "Couldn't read the time"), ("00:00", 0, "already passed")]
)
async def test_an_unusable_time_can_be_changed(
    bot: StdBot, monkeypatch: pytest.MonkeyPatch, at: str, day: int, message: str
) -> None:
    """The problem is explained, and Change reopens the form with everything still filled in."""
    context = _context(bot, dates=_dates(0, 1))
    form = await _opened(context)
    _fill(monkeypatch, form, at=at, day=day)
    interaction = make_interaction()
    await form.on_submit(interaction)
    assert message in interaction.response.send_message.await_args.args[0]
    view = interaction.response.send_message.await_args.kwargs["view"]
    assert isinstance(view, ChangeView)

    again = make_interaction()
    await view.change.callback(again)

    reopened = again.response.send_modal.await_args.args[0]
    assert (reopened.time_input.default, _defaults(reopened.zone)) == (at, ["Europe/London"])
    assert reopened.editing


async def test_a_changed_form_replaces_the_confirmation(bot: StdBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """Going back does not leave a trail of private messages."""
    context = _context(bot)
    values = FormValues(date_index=2, voice_channel=MagicMock(id=44))
    form = FinalizeForm(context, [0, 1, 2], values, editing=True)
    assert _defaults(form.date) == ["2"]
    assert [default.id for default in form.voice.default_values] == [44]
    _fill(monkeypatch, form, at="19:00", day=2)
    interaction = make_interaction()
    await form.on_submit(interaction)
    interaction.response.edit_message.assert_awaited_once()
    interaction.response.send_message.assert_not_awaited()


async def test_nothing_left_to_schedule_is_explained(bot: StdBot) -> None:
    """An empty menu would be refused by Discord."""
    interaction = make_interaction()
    await open_form(_context(bot, dates=_dates(-5)), interaction, editing=False)
    interaction.response.send_modal.assert_not_awaited()
    assert "no dates left" in interaction.response.send_message.await_args.args[0]
