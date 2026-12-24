"""The text of a poll's own message, open or finished.

Discord allows a limited amount of text in one message, so long lists of names are cut to what fits.
"""

from std_bot.domain.poll import PollData
from std_bot.formatting import mention_limited
from std_bot.outcomes import describe_result, describe_scheduled
from std_bot.timestamps import format_candidate

MAX_MESSAGE_TEXT = 4000
MAX_NAMES_SHOWN = 15
# Upper estimates: a mention with its space, a date's own line with its "+N more", and all the fixed text.
MENTION_LENGTH = 24
DATE_LINE_LENGTH = 90
FIXED_TEXT_LENGTH = 400


def _name_lists(poll: PollData) -> list[int]:
    dates = [len(poll.voters(index)) for index in range(len(poll.dates))]
    return [*dates, len(poll.cannot_attend), len(poll.pending())]


def names_shown(poll: PollData) -> int:
    """Return how many names each list of the poll can show without the message getting too long."""
    fixed = FIXED_TEXT_LENGTH + len(poll.event_name) + len(poll.description) + DATE_LINE_LENGTH * len(poll.dates)
    room = (MAX_MESSAGE_TEXT - fixed) // MENTION_LENGTH
    lists = _name_lists(poll)
    fitting = (limit for limit in range(MAX_NAMES_SHOWN, 1, -1) if sum(min(size, limit) for size in lists) <= room)
    return next(fitting, 1)


def has_hidden_names(poll: PollData) -> bool:
    """Return whether any list of names in the poll is cut short."""
    return max(_name_lists(poll)) > names_shown(poll)


def heading_text(poll: PollData) -> str:
    """Return the title and description of an open poll."""
    title = f"### 📅 {poll.event_name} — When can you attend?"
    return f"{title}\n*{poll.description}*" if poll.description else title


def vote_count(poll: PollData, index: int) -> str:
    """Return a date's votes: "3/5" of the expected people, or just "3" if nobody in particular is expected."""
    count = len(poll.attendees(index))
    return f"{count}/{len(poll.expected_respondent_ids)}" if poll.expected_respondent_ids else str(count)


def date_text(poll: PollData, index: int, *, numbered: bool = False) -> str:
    """Return a date and who voted for it, marked green once everyone expected can make it.

    No other date is marked: showing which ones are ahead would discourage people from ticking the rest.
    A numbered date also carries its count, because its button only shows the number.
    """
    mark = "🟢 " if index in poll.winning_dates() else ""
    day = format_candidate(poll, index)
    line = f"{mark}**{index + 1}.** {day} — **{vote_count(poll, index)}**" if numbered else f"{mark}{day}"
    voters = sorted(poll.voters(index))
    return f"{line}\n{mention_limited(voters, names_shown(poll)) if voters else '*no votes yet*'}"


def status_text(poll: PollData) -> str:
    """Return who cannot make any date and who has not answered; empty if there is nothing to say."""
    limit = names_shown(poll)
    lines: list[str] = []
    if poll.cannot_attend:
        names = mention_limited(sorted(poll.cannot_attend), limit)
        lines.append(f"🚫 **Can't make any ({len(poll.cannot_attend)}):** {names}")
    pending = poll.pending()
    if pending:
        lines.append(f"⏳ **Waiting on:** {mention_limited(pending, limit)}")
    elif poll.expected_respondent_ids:
        lines.append("✅ **Everyone expected has responded.**")
    return "\n".join(lines)


def hint_text(poll: PollData) -> str:
    """Return the small print explaining the buttons."""
    cannot = ", or 🚫 if you can't make any" if poll.allow_cannot_attend else ""
    usual = " • times are the usual start" if poll.usual_start else ""
    return f"-# Press the button for each date you can make{cannot} • anyone can Finalize to schedule{usual}"


def result_text(poll: PollData) -> str:
    """Return what the poll's message says once voting is over: the event times, or the dates that won."""
    if poll.scheduled:
        description = f"*{poll.description}*\n" if poll.description else ""
        return f"### 📅 {poll.event_name}\n{description}Event scheduled for {describe_scheduled(poll)}"
    return f"### 📅 {poll.event_name} — Poll Closed\nNot finalized. {describe_result(poll)}"
