"""The buttons under a poll message."""

from typing import Any

import discord
import pytest

from std_bot.bot import StdBot
from std_bot.storage.polls import load_polls, save_poll
from std_bot.ui.poll_mentions import allowed_mentions
from std_bot.ui.poll_view import PollView, VoteButton
from tests.factories import layout_text, make_interaction, make_poll

CREATOR = 1


def _view(bot: StdBot, **changes: object) -> PollView:
    poll = make_poll(dates=[100, 200, 300], creator_id=CREATOR, **changes)
    save_poll(555, poll)
    return PollView(bot, poll)


def _buttons(view: PollView) -> list[discord.ui.Button[PollView]]:
    return [item for item in view.walk_children() if isinstance(item, discord.ui.Button)]


def _custom_ids(view: PollView) -> list[str]:
    return [str(button.custom_id) for button in _buttons(view)]


async def test_buttons_have_unique_custom_ids_and_fit_discords_limits(bot: StdBot) -> None:
    """Persistent views need stable, unique ids of at most 100 characters."""
    view = _view(bot)
    ids = _custom_ids(view)
    assert len(ids) == len(set(ids))
    assert set(ids) == {"vote_0", "vote_1", "vote_2", "cannot_attend", "finalize"}
    assert all(len(custom_id) <= 100 for custom_id in ids)
    assert view.timeout is None


async def test_cannot_attend_button_is_optional(bot: StdBot) -> None:
    """Polls created without the option have no such button."""
    assert "cannot_attend" not in _custom_ids(_view(bot, allow_cannot_attend=False))


@pytest.mark.parametrize("count", [0, 7, 9, 10, 20])
async def test_the_fullest_poll_fits_in_one_message(bot: StdBot, count: int) -> None:
    """Any number of dates stays within Discord's limits on components and text, with everything at its longest."""
    crowd = {10**18 + number for number in range(100)}
    poll = make_poll(
        event_name="n" * 100,
        description="d" * 300,
        dates=[1_800_000_000 + index * 86400 for index in range(count)],
        votes=dict.fromkeys(range(count), crowd),
        cannot_attend=crowd,
        expected_respondent_ids=[2 * 10**18 + number for number in range(100)],
        mention_role_id=10**18,
    )
    view = PollView(bot, poll)
    assert len(list(view.walk_children())) <= 40
    assert view.content_length() <= 4000
    assert view.is_persistent()
    assert sum(custom_id.startswith("vote_") for custom_id in _custom_ids(view)) == count
    assert all(len(row["components"]) <= 5 for row in _action_rows(view))


def _action_rows(view: PollView) -> list[Any]:
    return [part for part in view.to_components()[-1]["components"] if part["type"] == 1]


async def test_a_date_sits_beside_its_button(bot: StdBot) -> None:
    """The button shows the count and turns green once everyone expected can make the date."""
    view = _view(bot, votes={0: {10, 11}, 1: {10}}, expected_respondent_ids=[10, 11])
    sections = [item for item in view.walk_children() if isinstance(item, discord.ui.Section)]
    buttons = [section.accessory for section in sections if isinstance(section.accessory, VoteButton)]
    assert [button.label for button in buttons] == ["2/2", "1/2", "0/2"]
    assert [button.style for button in buttons] == [
        discord.ButtonStyle.success,
        discord.ButtonStyle.secondary,
        discord.ButtonStyle.secondary,
    ]


async def test_long_polls_number_their_dates(bot: StdBot) -> None:
    """Above nine dates the buttons carry the number of the line they belong to."""
    view = PollView(bot, make_poll(dates=[index * 86400 for index in range(12)]))
    assert [button.label for button in _buttons(view)][:12] == [str(number) for number in range(1, 13)]
    assert "**12.**" in layout_text(view)


async def test_see_votes_appears_only_when_names_are_hidden(bot: StdBot) -> None:
    """The poll itself already shows every name of a small group."""
    assert "see_votes" not in _custom_ids(_view(bot, votes={0: {10}}))
    assert "see_votes" in _custom_ids(_view(bot, votes={0: set(range(100, 120))}))


async def test_only_the_role_can_be_pinged(bot: StdBot) -> None:
    """Names in this layout would ping, so everyone but the poll's role is ruled out."""
    assert allowed_mentions(make_poll(mention_role_id=55)).to_dict() == {"parse": [], "roles": [55]}
    assert allowed_mentions(make_poll()).to_dict() == {"parse": []}
    assert "<@&55>" in layout_text(_view(bot, mention_role_id=55))


async def test_voting_toggles_and_saves(bot: StdBot) -> None:
    """The first press adds the vote, the second removes it, and both are stored."""
    view = _view(bot)
    await view.vote(make_interaction(10), 1)
    assert load_polls()[555].votes[1] == {10}
    await view.vote(make_interaction(10), 1)
    assert load_polls()[555].votes[1] == set()


async def test_vote_refreshes_the_message(bot: StdBot) -> None:
    """The poll message is edited with the new counts."""
    view = _view(bot)
    interaction = make_interaction(10)
    await view.vote(interaction, 0)
    interaction.response.edit_message.assert_awaited_once()
    kwargs = interaction.response.edit_message.await_args.kwargs
    assert "<@10>" in layout_text(kwargs["view"])
    assert kwargs["content"] is None
    assert kwargs["embed"] is None


async def test_cannot_attend_button_toggles_and_can_be_undone(bot: StdBot) -> None:
    """The button clears the user's votes; a second press, even after a restart, brings them back."""
    view = _view(bot, votes={0: {10, 11}, 2: {10}})
    await view.toggle_cannot_attend(make_interaction(10))
    assert load_polls()[555].cannot_attend == {10}
    assert load_polls()[555].votes == {0: {11}, 2: set()}

    await PollView(bot, load_polls()[555]).toggle_cannot_attend(make_interaction(10))
    assert load_polls()[555].cannot_attend == set()
    assert load_polls()[555].votes == {0: {10, 11}, 2: {10}}


async def test_cannot_attend_sits_with_the_dates_and_finalize_stands_alone(bot: StdBot) -> None:
    """The two buttons are kept apart so one is not pressed for the other."""
    view = _view(bot, cannot_attend={10, 11})
    last = [item for item in view.walk_children() if isinstance(item, discord.ui.Section)][-1]
    assert isinstance(last.accessory, discord.ui.Button)
    assert (last.accessory.custom_id, last.accessory.label) == ("cannot_attend", "2")
    assert "Can't make any of these\n<@10> <@11>" in layout_text(view)
    assert [part["custom_id"] for row in _action_rows(view) for part in row["components"]] == ["finalize"]


async def test_names_stay_when_the_option_is_switched_off(bot: StdBot) -> None:
    """People who already ticked it still count as having answered, so they are still shown."""
    view = _view(bot, cannot_attend={10}, allow_cannot_attend=False)
    assert "Can't make any of these\n<@10>" in layout_text(view)
    assert "cannot_attend" not in _custom_ids(view)


async def test_see_votes_is_private_and_lists_pending_respondents(bot: StdBot) -> None:
    """The votes embed is ephemeral and names who is still expected."""
    view = _view(bot, votes={0: {10}}, expected_respondent_ids=[10, 11])
    interaction = make_interaction(10)
    await view.actions.see_votes.callback(interaction)
    kwargs = interaction.response.send_message.await_args.kwargs
    assert kwargs["ephemeral"] is True
    pending = next(field for field in kwargs["embed"].fields if "not yet responded" in field.name)
    assert pending.value == "<@11>"


async def test_finalize_opens_the_form(bot: StdBot) -> None:
    """The button goes straight to the form, for this poll's message."""
    interaction = make_interaction(CREATOR)
    await PollView(bot, make_poll(dates=[4_000_000_000])).actions.finalize.callback(interaction)
    assert interaction.response.send_modal.await_args.args[0].context.msg_id == 555
