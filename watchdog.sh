#!/data/data/com.termux/files/usr/bin/bash
# Скрипт автоматически перезапускает cloudflared, если он упал

while true; do
    # Проверить, работает ли cloudflared
    if ! pgrep -f "cloudflared tunnel" > /dev/null; then
        echo "[$(date)] Cloudflared упал, перезапускаю..." >> watchdog.log
        nohup cloudflared tunnel --url http://localhost:5000 > tunnel.log 2>&1 &
        sleep 10
        NEW_URL=$(grep -o "https://[a-z0-9-]*\.trycloudflare\.com" tunnel.log | head -1)
        echo "[$(date)] Новая ссылка: $NEW_URL" >> watchdog.log
        echo "[$(date)] Новая ссылка: $NEW_URL"
    fi
    sleep 30
done
