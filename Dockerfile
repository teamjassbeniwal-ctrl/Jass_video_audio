FROM aiogram/telegram-bot-api:latest AS tgapi

FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DEBIAN_FRONTEND=noninteractive

# 1. Runtime dependencies (FFmpeg, archives, curl)
RUN apt-get update && apt-get install -y --no-install-recommends \
        ffmpeg \
        p7zip-full \
        zip \
        unzip \
        curl \
        ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# 2. Copy prebuilt Local Bot API Server binary (no compilation, no OOM)
COPY --from=tgapi /usr/local/bin/telegram-bot-api /usr/local/bin/telegram-bot-api
RUN chmod +x /usr/local/bin/telegram-bot-api

WORKDIR /app

# 3. Python dependencies
COPY requirements.txt .
RUN pip install -r requirements.txt

# 4. Project files
COPY . .

# 5. Storage directory for Local Bot API Server
RUN mkdir -p /var/lib/telegram-bot-api

# 6. Entrypoint
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

EXPOSE 8000

CMD ["/entrypoint.sh"]
