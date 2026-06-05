FROM ghcr.io/astral-sh/uv:0.5.11-python3.12-bookworm-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV UV_COMPILE_BYTECODE=1
ENV UV_LINK_MODE=copy

WORKDIR /app

RUN apt-get update && apt-get install -y \
    gcc \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

COPY app ./app
COPY scripts ./scripts
RUN ./scripts/generate_proto.sh

EXPOSE 50051
EXPOSE 8080

CMD ["uv", "run", "python", "-m", "app.main"]
