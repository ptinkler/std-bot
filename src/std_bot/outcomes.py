"""Wording of a poll's result: which dates won, and what has been scheduled."""

from collections.abc import Iterable

from std_bot.domain.poll import PollData
from std_bot.formatting import mention_users, person_count
from std_bot.timestamps import format_candidate


def _date_list(poll: PollData, indexes: Iterable[int]) -> str:
    return "\n".join(f"- {format_candidate(poll, index)}" for index in indexes)


def describe_result(poll: PollData) -> str:
    """Return the dates that work for everyone, or else the closest ones, as a list under a short heading."""
    winners = poll.winning_dates()
    if winners:
        return f"Works for everyone:\n{_date_list(poll, winners)}"
    best = poll.best_dates()
    if not best:
        return "No date works for anyone."
    count = len(poll.attendees(best[0]))
    if poll.expected_respondent_ids:
        heading = f"No date works for everyone. Closest ({count} of {len(poll.expected_respondent_ids)}):"
    else:
        heading = f"Most votes ({count} {person_count(count)}):"
    return f"{heading}\n{_date_list(poll, best)}"


def describe_scheduled(poll: PollData) -> str:
    """Return the start times of the events created from the poll, earliest first."""
    return ", ".join(f"<t:{event_ts}:F>" for event_ts in sorted(poll.scheduled.values()))


def answered_text(poll: PollData) -> str:
    """Return the text of the "everyone has answered" message for the poll as it is now.

    The last person is only asked to pick a date if one works for everyone; without one, most groups will not play.
    """
    if poll.scheduled:
        return f"✅ **{poll.event_name}** is on {describe_scheduled(poll)}"
    pending = poll.pending()
    if pending:
        return f"⏳ **{poll.event_name}** is waiting on {mention_users(pending)} again."
    if not poll.winning_dates():
        return f"🗳️ Everyone's answered **{poll.event_name}**.\n{describe_result(poll)}"
    request = f" <@{poll.answered_by}> you were last, so pick a date!" if poll.answered_by is not None else ""
    return f"🎉 Everyone's answered **{poll.event_name}**!{request}\n{describe_result(poll)}"
