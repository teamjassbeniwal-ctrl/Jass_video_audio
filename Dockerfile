FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DEBIAN_FRONTEND=noninteractive

# 1. Runtime dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
        ffmpeg \
        p7zip-full \
        zip \
        unzip \
        curl \
        ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# 2. Download prebuilt telegram-bot-api binary for glibc (Debian)
RUN curl -L https://github.com/lukaszraczylo/tdlib-telegram-bot-api-docker/releases/download/v1.0.310/telegram-bot-api-linux-amd64 \
        -o /usr/local/bin/telegram-bot-api \
    && chmod +x /usr/local/bin/telegram-bot-api

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .

RUN mkdir -p /var/lib/telegram-bot-api

COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

EXPOSE 8000
CMD ["/entrypoint.sh"]
