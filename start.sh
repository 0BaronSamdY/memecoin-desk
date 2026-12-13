#!/bin/bash
# Запустить бота в фоне
python memecoin_desk.py &
BOT_PID=$!
echo "Bot started with PID: $BOT_PID"

# Запустить Flask (основной процесс)
exec python app.py
