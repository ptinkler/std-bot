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
            "Works for everyone:\n- Monday, <t:1043200:D>\n- Tuesday, <t:1129600:D>",
        ),
        (
            {0: {10}, 1: {10, 11}},
            [10, 11, 12],
            "No date works for everyone. Closest (2 of 3):\n- Tuesday, <t:1129600:D>",
        ),
        ({0: {10, 98, 99}}, [10, 11], "No date works for everyone. Closest (1 of 2):\n- Monday, <t:1043200:D>"),
        ({0: {10}}, [], "Most votes (1 person):\n- Monday, <t:1043200:D>"),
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


@pytest.mark.parametrize("votes", [{}, {0: {10}}])
def test_nobody_is_asked_to_pick_without_a_date_for_everyone(votes: dict[int, set[int]]) -> None:
    """The last person is not pinged to pick a date that leaves someone out."""
    poll = make_poll(votes=votes, cannot_attend={11}, expected_respondent_ids=[10, 11], answered_by=11)
    assert "<@11>" not in answered_text(poll)
