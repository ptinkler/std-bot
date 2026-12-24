"""The wording of a poll's result."""

import pytest

from std_bot.outcomes import answered_text, describe_result
from tests.factories import make_poll


@pytest.mark.parametrize(
    ("votes", "expected", "text"),
    [
        (
            {0: {10, 11}, 1: {10, 11}},
            [10, 11],
            "Works for everyone: **Monday, <t:1043200:D>**, **Tuesday, <t:1129600:D>**",
        ),
        ({0: {10}, 1: {10, 11}}, [10, 11, 12], "No date works for everyone. Best: **Tuesday, <t:1129600:D>** (2 of 3)"),
        ({0: {10, 98, 99}}, [10, 11], "No date works for everyone. Best: **Monday, <t:1043200:D>** (1 of 2)"),
        ({0: {10}}, [], "Most votes: **Monday, <t:1043200:D>** (1 person)"),
        ({}, [10], "No date works for anyone."),
    ],
)
def test_describe_result(votes: dict[int, set[int]], expected: list[int], text: str) -> None:
    """Winners are named, else the closest dates; only expected people count when there are any."""
    assert describe_result(make_poll(votes=votes, expected_respondent_ids=expected)) == text


def test_answered_text_follows_the_poll() -> None:
    """The message pings the last person, then says who is missing again, then when it is on."""
    poll = make_poll(votes={0: {10}}, expected_respondent_ids=[10], answered_by=10)
    assert "<@10> you were last" in answered_text(poll)
    poll.votes[0].clear()
    poll.votes[1] = {99}
    assert answered_text(poll) == "⏳ **Game night** is waiting on <@10> again."
    poll.scheduled = {1: 2000, 0: 1000}
    assert answered_text(poll) == "✅ **Game night** is on <t:1000:F>, <t:2000:F>"


def test_nobody_is_asked_to_pick_when_no_date_has_votes() -> None:
    """If everyone ticked "can't make any" there is nothing to pick."""
    poll = make_poll(cannot_attend={10}, expected_respondent_ids=[10], answered_by=10)
    assert "you were last" not in answered_text(poll)
