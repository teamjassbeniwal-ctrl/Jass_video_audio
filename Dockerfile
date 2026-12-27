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
        libstdc++6 \
    && rm -rf /var/lib/apt/lists/*

# 2. Download prebuilt glibc telegram-bot-api binary
#    Source: https://github.com/aiskendi/telegram-bot-api-build
ARG TG_API_TAG=tdlib-10.5-5df614c
ARG TG_API_URL=https://github.com/aiskendi/telegram-bot-api-build/releases/download/${TG_API_TAG}/telegram-bot-api

RUN curl -fL --retry 3 --retry-delay 2 "${TG_API_URL}" -o /usr/local/bin/telegram-bot-api \
    && chmod +x /usr/local/bin/telegram-bot-api \
    && /usr/local/bin/telegram-bot-api --version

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
