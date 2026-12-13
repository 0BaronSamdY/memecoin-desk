import threading
import asyncio
import logging
from datetime import datetime
from config import TRADING_CONFIG, PRIVATE_KEY
from jupiter_api import JupiterAPI
from trading_logic import TradingLogic

logger = logging.getLogger(__name__)


class MemecoinRobot:
    def __init__(self):
        self.logic = TradingLogic()
        self._thread = None
        self._running = False
        self._last_check = None
        self._last_prices = {}
        self._errors = []
    
    @property
    def is_running(self):
        return self._running
    
    def get_status(self):
        return {
            "running": self._running,
            "last_check": self._last_check,
            "last_prices": self._last_prices,
            "positions": self.logic.positions,
            "recent_errors": self._errors[-5:]
        }
    
    def start(self):
        if self._running:
            return {"ok": False, "message": "Уже запущен"}
        self._running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        logger.info("🤖 Робот запущен")
        return {"ok": True, "message": "Робот запущен"}
    
    def stop(self):
        if not self._running:
            return {"ok": False, "message": "Уже остановлен"}
        self._running = False
        if self._thread:
            self._thread.join(timeout=5)
        logger.info("⏹️ Робот остановлен")
        return {"ok": True, "message": "Робот остановлен"}
    
    def _run_loop(self):
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self._async_loop())
        except Exception as e:
            logger.error(f"Критическая ошибка: {e}")
            self._errors.append(f"{datetime.now()}: {e}")
        finally:
            self._running = False
            loop.close()
    
    async def _async_loop(self):
        if not PRIVATE_KEY or PRIVATE_KEY == "твой_ключ_сюда":
            self._errors.append("PRIVATE_KEY не установлен!")
            self._running = False
            return
        
        async with JupiterAPI(PRIVATE_KEY) as jupiter:
            while self._running:
                try:
                    await self._check_all_tokens(jupiter)
                    self._last_check = datetime.now().isoformat()
                    await asyncio.sleep(TRADING_CONFIG["check_interval"])
                except Exception as e:
                    logger.error(f"Ошибка цикла: {e}")
                    self._errors.append(f"{datetime.now()}: {e}")
                    await asyncio.sleep(5)
    
    async def _check_all_tokens(self, jupiter):
        for token_config in TRADING_CONFIG["watch_tokens"]:
            if not self._running:
                break
            try:
                await self._process_token(jupiter, token_config)
            except Exception as e:
                logger.error(f"Ошибка {token_config['symbol']}: {e}")
                self._errors.append(f"{datetime.now()}: {e}")
    
    async def _process_token(self, jupiter, token_config):
        symbol = token_config["symbol"]
        address = token_config["address"]
        
        current_price = await jupiter.get_price(address)
        self._last_prices[symbol] = current_price
        logger.info(f"📊 {symbol}: ${current_price:.8f}")
        
        if self.logic.should_buy(token_config, current_price):
            await self._execute_buy(jupiter, token_config, current_price)
        elif self.logic.should_sell(token_config, current_price):
            await self._execute_sell(jupiter, token_config, current_price)
    
    async def _execute_buy(self, jupiter, token_config, price):
        symbol = token_config["symbol"]
        address = token_config["address"]
        sol_amount = TRADING_CONFIG["max_position_sol"]
        
        logger.info(f"🟢 ПОКУПКА {symbol} за {sol_amount} SOL")
        try:
            tx = await jupiter.buy_token(address, sol_amount)
            estimated_tokens = sol_amount / price
            self.logic.record_buy(symbol, estimated_tokens, price, tx)
        except Exception as e:
            logger.error(f"Ошибка покупки {symbol}: {e}")
            self._errors.append(f"{datetime.now()}: BUY {symbol} - {e}")
    
    async def _execute_sell(self, jupiter, token_config, price):
        symbol = token_config["symbol"]
        address = token_config["address"]
        position = self.logic.get_position(symbol)
        if not position:
            return
        
        logger.info(f"🔴 ПРОДАЖА {symbol}")
        try:
            decimals = 6
            tx = await jupiter.sell_token(address, position["amount"], decimals)
            self.logic.record_sell(symbol, position["amount"], price, tx)
        except Exception as e:
            logger.error(f"Ошибка продажи {symbol}: {e}")
            self._errors.append(f"{datetime.now()}: SELL {symbol} - {e}")


# Глобальный экземпляр
robot = MemecoinRobot()
