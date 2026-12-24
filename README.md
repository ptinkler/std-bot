# std-bot

Discord bot for scheduling events via availability polls. Use `/std` to create a poll, let people vote on dates, then finalize to create a Discord scheduled event.

## Deploy with Docker Compose

```bash
cp .env.example .env
# edit .env — set DISCORD_TOKEN, UID, GID
docker compose up -d
```

Get your UID/GID:
```bash
id -u && id -g
```

Logs:
```bash
docker compose logs -f
```

## Deploy under a stack manager

`deploy/compose.yaml` is a variant for tools that manage compose stacks and inject variables as the stack's environment (Komodo, Portainer, etc.). It pulls the published image `ghcr.io/ptinkler/std-bot` rather than building locally. The bot only connects out to Discord, so no port or reverse proxy is needed.

| Variable | Required | Default |
|---|---|---|
| `DISCORD_TOKEN` | Yes | — |
| `STD_BOT_UID` | Yes | — |
| `STD_BOT_GID` | Yes | — |
| `STD_BOT_DATA_DIR` | Yes | — |
| `STD_BOT_DB_KEY` | No | — (not encrypted) |
| `STD_BOT_VERSION` | No | `latest` |

`STD_BOT_DATA_DIR` is the host folder that holds `polls.db`. It must be owned by `STD_BOT_UID:STD_BOT_GID` and should be on local disk, not a network share.

## Environment variables

| Variable | Required | Default |
|---|---|---|
| `DISCORD_TOKEN` | Yes | — |
| `DB_PATH` | No | `/data/polls.db` |
| `DB_KEY` | No | — (not encrypted) |
| `BACKUP_INTERVAL_HOURS` | No | `24` (`0` = off) |
| `BACKUP_KEEP` | No | `7` |
| `BACKUP_DIR` | No | `backups/` beside the database |
| `UID` | No | `1000` |
| `GID` | No | `1000` |

## Data persistence

Polls are stored in a SQLite database. The `./data` directory is mounted to `/data` in the container — without this mount, all polls are lost on restart.

The bot also copies its database by itself: every `BACKUP_INTERVAL_HOURS` a consistent snapshot goes to `backups/` beside the database (`polls-<timestamp>.db`), and all but the newest `BACKUP_KEEP` are deleted. The copy is made with SQLite's `VACUUM INTO`, so it is safe while the bot is running. That guards against a bad migration or a deleted row, not a dead disk, so still copy the data directory elsewhere. Copies you make yourself are not covered when a member's data is erased. To restore: stop the bot, copy a snapshot over `polls.db`, start it.

## Privacy

What the bot stores and how members delete it is in [PRIVACY.md](PRIVACY.md). Discord requires a link to a privacy policy in the Developer Portal, and encryption of stored data. Set `DB_KEY` for the latter.

## Encryption

Set `DB_KEY` to encrypt the database and its backups with SQLCipher. Make a key with `openssl rand -hex 32` and keep a copy in a password manager: without it the data cannot be recovered. An existing database and its backups are encrypted at the next start. This protects a copy of the files, not a server that is taken together with its key.

To open an encrypted database by hand, use `sqlcipher` and enter `PRAGMA key = "x'<key>'";` first.

## Local development

```bash
pip install uv
uv sync
cp .env.example .env
# edit .env
PYTHONPATH=src .venv/bin/python -m std_bot
```

Or `make run`.

## Code layout

The code is the `std_bot` package in `src/`:

| Package | Contents |
|---|---|
| `domain/` | Polls, recurring configs, voting rules and schedule arithmetic; no Discord or database code |
| `database/`, `storage/` | SQLAlchemy engine and tables, and reading/writing polls |
| `ui/` | Views, modals and buttons (`ui/recurring/` and `ui/finalize/` are the multi-step flows) |
| `scheduler/` | The minute loop that posts recurring polls and sends reminders |
| `backup/` | Scheduled database backups |
| `commands/` | Slash commands |

Schema changes go through Alembic (`migrations/`); the container runs `alembic upgrade head` on start.

## Tests and code standards

```bash
uv sync                  # includes the dev group
make test                # pytest
make lint                # ruff check, ruff format --check, basedpyright
make format              # apply ruff fixes and formatting
```

Ruff runs with a broad rule set and basedpyright in strict mode, with no `noqa` or `type: ignore` comments. CI runs lint and the tests inside the built Docker image on every pull request, so base-image and dependency bumps are tested against what production runs.
