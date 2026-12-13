import os
from dotenv import load_dotenv

load_dotenv() # Загружает переменные из файла .env

# Solana RPC
RPC_URL = "https://api.mainnet-beta.solana.com"

# Приватный ключ (теперь берется из .env)
PRIVATE_KEY = os.getenv("SOLANA_PRIVATE_KEY")

# Настройки торговли
TRADING_CONFIG = {
    "max_position_sol": 0.1,        # Максимум 0.1 SOL на сделку
    "slippage_bps": 50,             # Проскальзывание 0.5%
    "check_interval": 30,           # Проверка каждые 30 секунд
    
    # Токены для мониторинга (пример)
    "watch_tokens": [
        {
            "symbol": "BONK",
            "address": "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",
            "buy_below": 0.00001,
            "sell_above": 0.00002,
        },
    ],
    
    "stop_loss_percent": 20,
    "take_profit_percent": 50,
}

LOG_DIR = "logs"
os.makedirs(LOG_DIR, exist_ok=True)
