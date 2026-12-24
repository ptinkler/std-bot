"""An availability poll and its voting rules."""

from collections.abc import Iterable
from dataclasses import dataclass, field, replace

from std_bot.domain.start_time import StartTime

# Stands in for the creator of a poll who asked to be forgotten; no Discord user has this id.
NOBODY = 0


@dataclass(frozen=True, kw_only=True)
class Reminder:
    """The message that reminded people to answer a poll.

    Attributes:
        msg_id: Its message id.
        resets_at: When the poll resets (unix timestamp).
        user_ids: Everyone it pinged.
    """

    msg_id: int
    resets_at: int
    user_ids: list[int]


@dataclass(kw_only=True)
class PollData:
    """One availability poll.

    Attributes:
        event_name: Title shown on the poll.
        description: Optional text under the title.
        creator_id: Discord user who created the poll.
        guild_id: Server the poll belongs to.
        channel_id: Channel the poll was posted in.
        dates: Candidate dates as unix timestamps (midnight UTC).
        votes: Date index to the users who can attend that date.
        cannot_attend: Users who ticked "can't make any".
        set_aside: The date indexes each of those users had voted for before, to restore if they untick it.
        allow_cannot_attend: Whether the "can't make any" option is offered.
        expected_respondent_ids: Users who are expected to respond.
        mention_role_id: Role the poll message pings, if any.
        recurring_id: The recurring poll it was posted by, if any.
        usual_start: When its event would normally start, so its dates can be shown with that time.
        closed: Whether voting ended because the next weekly poll was posted.
        scheduled: Date index to the start (unix timestamp) of the event created for it.
        answered_msg_id: Message announcing that everyone expected has answered, once posted.
        answered_by: User whose answer completed the poll.
        reminder: The reminder currently in the channel, if any.
    """

    event_name: str
    description: str = ""
    creator_id: int
    guild_id: int
    channel_id: int
    dates: list[int]
    votes: dict[int, set[int]] = field(default_factory=dict)
    cannot_attend: set[int] = field(default_factory=set)
    set_aside: dict[int, list[int]] = field(default_factory=dict)
    allow_cannot_attend: bool = True
    expected_respondent_ids: list[int] = field(default_factory=list)
    mention_role_id: int | None = None
    recurring_id: int | None = None
    usual_start: StartTime | None = None
    closed: bool = False
    scheduled: dict[int, int] = field(default_factory=dict)
    answered_msg_id: int | None = None
    answered_by: int | None = None
    reminder: Reminder | None = None

    @property
    def is_open(self) -> bool:
        """Whether the poll still takes votes."""
        return not self.closed and not self.scheduled

    def voters(self, date_index: int) -> set[int]:
        """Return the users who voted for a date."""
        return self.votes.get(date_index, set())

    def responded_users(self) -> set[int]:
        """Return everyone who has responded: a date vote or a can't-attend tick."""
        users = set(self.cannot_attend)
        for voters in self.votes.values():
            users |= voters
        return users

    def pending_among(self, expected_ids: Iterable[int]) -> list[int]:
        """Return the given users who have not responded yet, in the order given."""
        responded = self.responded_users()
        return [user_id for user_id in expected_ids if user_id not in responded]

    def pending(self) -> list[int]:
        """Return the expected respondents who have not responded yet."""
        return self.pending_among(self.expected_respondent_ids)

    def attendees(self, date_index: int) -> set[int]:
        """Return the voters for a date that count towards the result: the expected ones, or all if none are."""
        voters = self.voters(date_index)
        return voters & set(self.expected_respondent_ids) if self.expected_respondent_ids else voters

    def winning_dates(self) -> list[int]:
        """Return the indexes of the dates every expected respondent can make; empty if nobody is expected."""
        expected = set(self.expected_respondent_ids)
        return [index for index in range(len(self.dates)) if expected and expected <= self.voters(index)]

    def best_dates(self) -> list[int]:
        """Return the indexes of the dates with the most attendees; empty if no date has any."""
        counts = [len(self.attendees(index)) for index in range(len(self.dates))]
        most = max(counts, default=0)
        return [index for index, count in enumerate(counts) if count == most and most > 0]

    def toggle_vote(self, date_index: int, user_id: int) -> bool:
        """Add or remove a user's vote for a date; voting clears "can't make any".

        Returns:
            True if the vote was added, False if it was removed.
        """
        voters = self.votes.setdefault(date_index, set())
        if user_id in voters:
            voters.discard(user_id)
            return False
        voters.add(user_id)
        self.cannot_attend.discard(user_id)
        self.set_aside.pop(user_id, None)
        return True

    def toggle_cannot_attend(self, user_id: int) -> bool:
        """Add or remove a user's "can't make any" mark; adding clears their date votes, removing restores them.

        Returns:
            True if the mark was added, False if it was removed.
        """
        if user_id in self.cannot_attend:
            self.cannot_attend.discard(user_id)
            for index in self.set_aside.pop(user_id, []):
                self.votes.setdefault(index, set()).add(user_id)
            return False
        self.cannot_attend.add(user_id)
        self.set_aside[user_id] = [index for index, voters in self.votes.items() if user_id in voters]
        for voters in self.votes.values():
            voters.discard(user_id)
        return True

    def known_users(self) -> set[int]:
        """Return every user the poll holds anything about."""
        reminded = self.reminder.user_ids if self.reminder else []
        answered = {self.answered_by} if self.answered_by is not None else set[int]()
        return {
            self.creator_id,
            *answered,
            *self.responded_users(),
            *self.set_aside,
            *self.expected_respondent_ids,
            *reminded,
        }

    def forget(self, user_id: int) -> bool:
        """Remove every trace of a user: their answers, being expected or reminded, and having created the poll.

        Returns:
            True if anything was removed.
        """
        if user_id not in self.known_users():
            return False
        for voters in self.votes.values():
            voters.discard(user_id)
        self.cannot_attend.discard(user_id)
        self.set_aside.pop(user_id, None)
        self.expected_respondent_ids = [other for other in self.expected_respondent_ids if other != user_id]
        if self.creator_id == user_id:
            self.creator_id = NOBODY
        if self.answered_by == user_id:
            self.answered_by = None
        if self.reminder is not None:
            others = [other for other in self.reminder.user_ids if other != user_id]
            self.reminder = replace(self.reminder, user_ids=others)
        return True
