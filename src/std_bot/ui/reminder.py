"""The "please respond" message: posting it, and removing it once nobody needs reminding."""

import logging
from contextlib import suppress

import discord

from std_bot.bot import StdBot
from std_bot.domain.poll import PollData, Reminder
from std_bot.formatting import mention_users
from std_bot.guilds import poll_channel
from std_bot.storage.polls import save_poll

log = logging.getLogger(__name__)


def _text(poll: PollData, resets_at: int, pending: list[int]) -> str:
    return (
        f"⏰ Reminder for **{poll.event_name}** — the poll resets <t:{resets_at}:R>. "
        f"Please respond (pick dates or 🚫 can't make any): {mention_users(pending)}"
    )


async def post_reminder(
    bot: StdBot, channel: discord.abc.Messageable, msg_id: int, *, resets_at: int, pending: list[int]
) -> None:
    """Ping the `pending` people about the open poll posted as `msg_id`, and remember the message."""
    poll = bot.state.polls[msg_id]
    message = await channel.send(_text(poll, resets_at, pending))
    poll.reminder = Reminder(msg_id=message.id, resets_at=resets_at, user_ids=pending)
    if msg_id in bot.state.polls:
        save_poll(msg_id, poll)
    # Someone may have answered, or the poll ended, while the message was being sent.
    await update_reminder(bot, poll, msg_id)


async def update_reminder(bot: StdBot, poll: PollData, msg_id: int) -> None:
    """Name only the reminded people who still have to answer; delete the message if there are none or voting ended."""
    channel = poll_channel(bot, poll)
    if channel is None:
        return
    async with bot.result_lock:
        reminder = poll.reminder
        if reminder is None:
            return
        tracked = msg_id in bot.state.polls
        pending = poll.pending_among(reminder.user_ids) if tracked and poll.is_open else []
        if not pending:
            poll.reminder = None
            if tracked:
                save_poll(msg_id, poll)
        with suppress(discord.HTTPException):
            message = await channel.fetch_message(reminder.msg_id)
            text = _text(poll, reminder.resets_at, pending)
            if not pending:
                await message.delete()
                log.info("reminder removed poll=%d", msg_id)
            elif message.content != text:
                await message.edit(content=text)
