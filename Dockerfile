FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DEBIAN_FRONTEND=noninteractive

# 1. Install runtime dependencies + build tools for Local Bot API
RUN apt-get update && apt-get install -y --no-install-recommends \
        ffmpeg \
        p7zip-full \
        zip \
        unzip \
        curl \
        ca-certificates \
        build-essential \
        cmake \
        gperf \
        git \
        zlib1g-dev \
        libssl-dev \
        libc++-dev \
        libc++abi-dev \
    && rm -rf /var/lib/apt/lists/*

# 2. Build & install official Telegram Local Bot API Server from source
#    NOTE: --recursive is REQUIRED to pull the `td` (TDLib) submodule.
RUN git clone --recursive https://github.com/tdlib/telegram-bot-api.git /tmp/tgapi \
    && mkdir -p /tmp/tgapi/build \
    && cd /tmp/tgapi/build \
    && cmake -DCMAKE_BUILD_TYPE=Release .. \
    && cmake --build . --target install -j"$(nproc)" \
    && rm -rf /tmp/tgapi

# 3. Remove build-only packages to shrink final image
RUN apt-get purge -y --auto-remove \
        build-essential \
        cmake \
        gperf \
        git \
        zlib1g-dev \
        libssl-dev \
        libc++-dev \
        libc++abi-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 4. Install Python dependencies
COPY requirements.txt .
RUN pip install -r requirements.txt

# 5. Copy project files
COPY . .

# 6. Create storage directory for Local Bot API
RUN mkdir -p /var/lib/telegram-bot-api

# 7. Make entrypoint executable
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

EXPOSE 8000

CMD ["/entrypoint.sh"]
