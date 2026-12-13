import json
import os
from datetime import datetime
from config import TRADING_CONFIG, LOG_DIR


class TradingLogic:
    def __init__(self):
        self.positions = self._load_positions()
    
    def _load_positions(self) -> dict:
        path = os.path.join(LOG_DIR, "positions.json")
        if os.path.exists(path):
            with open(path, 'r') as f:
                return json.load(f)
        return {}
    
    def _save_positions(self):
        path = os.path.join(LOG_DIR, "positions.json")
        with open(path, 'w') as f:
            json.dump(self.positions, f, indent=2)
    
    def _log_trade(self, action, token, amount, price, tx):
        log_file = os.path.join(LOG_DIR, "trades.log")
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        entry = f"[{timestamp}] {action} | {token} | {amount} | {price} | {tx}\n"
        with open(log_file, 'a') as f:
            f.write(entry)
        print(entry.strip())
    
    def should_buy(self, token_config, current_price):
        symbol = token_config["symbol"]
        if symbol in self.positions:
            return False
        buy_below = token_config.get("buy_below")
        return buy_below and current_price <= buy_below
    
    def should_sell(self, token_config, current_price):
        symbol = token_config["symbol"]
        if symbol not in self.positions:
            return False
        position = self.positions[symbol]
        entry_price = position["entry_price"]
        
        sell_above = token_config.get("sell_above")
        if sell_above and current_price >= sell_above:
            return True
        
        loss_percent = ((entry_price - current_price) / entry_price) * 100
        if loss_percent >= TRADING_CONFIG["stop_loss_percent"]:
            return True
        return False
    
    def record_buy(self, symbol, amount, price, tx):
        self.positions[symbol] = {
            "amount": amount,
            "entry_price": price,
            "entry_time": datetime.now().isoformat(),
            "tx": tx
        }
        self._save_positions()
        self._log_trade("BUY", symbol, amount, price, tx)
    
    def record_sell(self, symbol, amount, price, tx):
        self._log_trade("SELL", symbol, amount, price, tx)
        if symbol in self.positions:
            del self.positions[symbol]
            self._save_positions()
    
    def get_position(self, symbol):
        return self.positions.get(symbol)

