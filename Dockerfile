FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
        ffmpeg \
        p7zip-full \
        zip \
        unzip \
        curl \
        ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# ---- Install official Telegram Local Bot API Server binary ----
# Built from https://github.com/tdlib/telegram-bot-api
ARG TG_API_VERSION=1.0
RUN set -eux; \
    ARCH="$(dpkg --print-architecture)"; \
    case "$ARCH" in \
        amd64) TG_ARCH="x86_64" ;; \
        arm64) TG_ARCH="aarch64" ;; \
        *) echo "Unsupported arch: $ARCH"; exit 1 ;; \
    esac; \
    curl -fsSL "https://github.com/tdlib/telegram-bot-api/releases/download/v${TG_API_VERSION}/telegram-bot-api-linux-${TG_ARCH}" \
        -o /usr/local/bin/telegram-bot-api; \
    chmod +x /usr/local/bin/telegram-bot-api; \
    telegram-bot-api --version || true

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .

# Local Bot API server writes here; must be persistent for Koyeb volume
RUN mkdir -p /var/lib/telegram-bot-api

# Entrypoint: start API server in background, then bot in foreground
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

EXPOSE 8000
CMD ["/entrypoint.sh"]
