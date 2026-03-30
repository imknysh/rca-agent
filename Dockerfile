FROM ghcr.io/astral-sh/uv:python3.13-trixie-slim

WORKDIR /app

COPY pyproject.toml uv.lock ./
COPY rca_agent/ rca_agent/
RUN uv sync --locked --no-dev

ENTRYPOINT ["uv", "run", "python", "-m", "rca_agent.cli"]
