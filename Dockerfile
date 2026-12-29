FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN uv sync --frozen --no-dev --all-extras && mkdir /data && chown nobody /data
ENV PARSER_DB=/data/parser.db PATH="/app/.venv/bin:$PATH"
VOLUME /data
USER nobody
CMD ["olx-kaspi-parser", "bot"]
