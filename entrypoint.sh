#!/bin/sh
set -e

.venv/bin/python -m std_bot.prepare
.venv/bin/alembic upgrade head
exec .venv/bin/python -m std_bot
