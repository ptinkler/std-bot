# Privacy policy

Effective 2 January 2027. This covers std-bot, a Discord bot that runs availability polls. "The operator" is whoever runs the copy of the bot in your server.

## What the bot stores

The bot knows you only by your Discord user ID. It does not store your name, your messages or your email address.

| Data | Why | Kept until |
|---|---|---|
| Your votes, and "can't make any" | To show who can attend each date | The poll is finalized with no other date left to schedule, is cancelled, or its dates have passed |
| That you are expected to answer, were reminded, or answered last | To remind you and to tell when everyone has answered | As above; a weekly poll's own list lasts until it is changed or cancelled |
| That you created a poll | To decide who may manage it | The poll is deleted |
| The timezone and start time you last entered | To fill in the form for you next time | You leave every server you share with the bot |

It also stores the polls themselves (name, description, dates) and the IDs of the server, channel, roles and messages they belong to.

The bot sees who is in a server and which roles they have, to work out who is expected to answer. Its logs do not record who voted.

## Backups

The bot makes regular copies of its database and keeps only the newest ones (by default one a day, seven in total). When your data is erased, it is erased from these copies too.

The operator may also back up the whole server the bot runs on, to recover from a disaster. Those backups cannot be edited, so data erased from the bot stays in them until they expire. For the copy run by this project's author they are encrypted and expire after at most nine months. A copy of them is stored in the EU with Backblaze, a storage company, which cannot read it. They are only used to rebuild the server; if that ever brings erased data back, it can be erased again in the same way.

## Who it is shared with

Nobody can read it except the operator, and the only company storing it is the one named under Backups. Polls are shown in your Discord server, where its members can see your votes, and Discord handles them under [its own privacy policy](https://discord.com/privacy). The data is not sold, used for advertising or analysed.

## Changing or deleting your data

- **Change** a vote by pressing its button again. Change your timezone the next time you finalize a poll.
- **Delete everything** with `/std` → **Forget Me** in Discord. It takes effect immediately, in every server, except in the whole-server backups described above.
- **Leaving a server** erases your data for that server. If you share no other server with the bot, everything is erased.
- **Removing the bot** from a server erases everything about that server.

If a weekly poll expects everyone in a role, its next poll will include you again while you have that role.

You may have further rights under the law where you live, such as getting a copy of your data or complaining to a data protection authority.

## Security

The database and its backups are encrypted when the operator sets a key, as this project's author does. Access to them is limited to the operator. If your data is ever exposed, the operator will tell you and Discord where that is required.

## Contact

Ask the operator of the bot in your server, or [open an issue](https://github.com/ptinkler/std-bot/issues). Issues are public, so do not put personal details in one.
