"""The text of a poll's own message."""

import pytest

from std_bot.poll_text import date_text, has_hidden_names, names_shown, result_text, status_text, vote_count
from tests.factories import make_poll


def test_the_count_is_out_of_the_expected_people() -> None:
    """Without expected people it is a plain number of votes."""
    votes = {0: {10, 99}}
    assert vote_count(make_poll(votes=votes, expected_respondent_ids=[10, 11]), 0) == "1/2"
    assert vote_count(make_poll(votes=votes), 0) == "2"


def test_only_dates_everyone_can_make_are_green() -> None:
    """Having the most votes is not enough, and an empty date says so."""
    poll = make_poll(votes={1: {10}}, expected_respondent_ids=[10, 11])
    assert date_text(poll, 1) == "Tuesday, <t:1129600:D>\n<@10>"
    poll.expected_respondent_ids = [10]
    assert date_text(poll, 0) == "Monday, <t:1043200:D>\n*no votes yet*"
    assert date_text(poll, 1) == "🟢 Tuesday, <t:1129600:D>\n<@10>"
    assert date_text(poll, 1, numbered=True) == "🟢 **2.** Tuesday, <t:1129600:D> — **1/1**\n<@10>"


def test_status_says_who_is_missing_and_who_cannot_come() -> None:
    """The waiting line turns into a tick once everyone has answered; without expected people there is none."""
    poll = make_poll(cannot_attend={11}, expected_respondent_ids=[11, 12])
    assert status_text(poll) == "🚫 **Can't make any (1):** <@11>\n⏳ **Waiting on:** <@12>"
    poll.cannot_attend.add(12)
    assert "Everyone expected has responded" in status_text(poll)
    assert not status_text(make_poll())


@pytest.mark.parametrize(("voters", "hidden"), [(15, False), (16, True)])
def test_names_are_hidden_above_the_limit(voters: int, hidden: bool) -> None:
    """Fifteen names fit; the sixteenth is counted instead."""
    poll = make_poll(votes={0: set(range(100, 100 + voters))})
    assert names_shown(poll) == 15
    assert has_hidden_names(poll) is hidden
    assert ("*+1 more…*" in date_text(poll, 0)) is hidden


def test_result_text() -> None:
    """A closed poll names its winners; a scheduled one gives the time."""
    poll = make_poll(votes={1: {10}}, expected_respondent_ids=[10], description="bring snacks")
    assert "Poll Closed\nNot finalized. Works for everyone: **Tuesday, <t:1129600:D>**" in result_text(poll)
    poll.scheduled = {1: 1234}
    assert "bring snacks" in result_text(poll)
    assert "Event scheduled for <t:1234:F>" in result_text(poll)
