#!/usr/bin/env bash
set -e

API_ID="${TELEGRAM_API_ID:?TELEGRAM_API_ID is required}"
API_HASH="${TELEGRAM_API_HASH:?TELEGRAM_API_HASH is required}"
DATA_DIR="/var/lib/telegram-bot-api"

mkdir -p "${DATA_DIR}"

echo "▶ Starting Local Bot API Server on 127.0.0.1:8081…"
/usr/local/bin/telegram-bot-api --api-id="${API_ID}" --api-hash="${API_HASH}" --local --http-port=8081 --dir="${DATA_DIR}" --log=/dev/stdout &

API_PID=$!

READY=0
for i in $(seq 1 30); do
    if ! kill -0 "${API_PID}" 2>/dev/null; then
        echo "❌ Local Bot API Server crashed!"
        exit 1
    fi
    if curl -s -o /dev/null "http://127.0.0.1:8081"; then
        echo "✅ Local Bot API Server is up."
        READY=1
        break
    fi
    sleep 1
done

if [ "${READY}" -ne 1 ]; then
    echo "❌ Local Bot API Server timeout!"
    kill "${API_PID}" 2>/dev/null || true
    exit 1
fi

trap "echo 'Stopping…'; kill ${API_PID} 2>/dev/null || true; exit 0" SIGTERM SIGINT

echo "▶ Starting bot…"
python main.py
