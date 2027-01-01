FROM ghcr.io/astral-sh/uv:0.13.14 AS uv

FROM python:3.15-slim
WORKDIR /app
COPY --from=uv /uv /usr/local/bin/
COPY pyproject.toml uv.lock ./
RUN uv sync --no-dev --frozen
COPY src/ ./src/
COPY migrations/ ./migrations/
COPY alembic.ini ./
ENV PYTHONPATH=/app/src
COPY entrypoint.sh ./
RUN chmod +x entrypoint.sh
CMD ["sh", "entrypoint.sh"]
