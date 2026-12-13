"""
Монитор мемкоинов через DexScreener API.
С защитой от rate-limit (HTTP 429) — важно для Render (общий IP).
"""
import threading
import asyncio
import aiohttp
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

CHECK_INTERVAL = 30          # ↑ подняли с 15 до 30 сек
BACKOFF_ON_429 = 60          # при 429 отступаем на 60 сек

WATCH_TOKENS = [
    {"symbol": "BONK", "address": "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"},
    {"symbol": "WIF", "address": "EKpQGSJtjMFqKZ9KQanSqYXRcF8fBopzLHYxdM65zcjm"},
    {"symbol": "POPCAT", "address": "7GCihgDB8fe6KNjn2MYtkzZcRjQy3t9GHdC8uHYmW2hr"},
]

DEXSCREENER_URL = "https://api.dexscreener.com/latest/dex/tokens/"


class CoinMonitor:
    def __init__(self):
        self.last_prices = {}
        self.alerts = []
        self.running = False
        self._thread = None
        self._check_count = 0
        self._backoff = 0

    def get_status(self):
        return {
            "running": self.running,
            "last_prices": self.last_prices,
            "recent_alerts": self.alerts[-10:],
            "check_count": self._check_count,
        }

    def start(self):
        if self.running:
            return {"ok": False, "message": "Уже запущен"}
        self.running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        logger.info("Monitor started")
        return {"ok": True, "message": "Monitor started"}

    def stop(self):
        if not self.running:
            return {"ok": False, "message": "Уже остановлен"}
        self.running = False
        if self._thread:
            self._thread.join(timeout=5)
        logger.info("Monitor stopped")
        return {"ok": True, "message": "Monitor stopped"}

    def _run_loop(self):
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self._async_loop())
        except Exception as e:
            logger.error(f"Critical: {e}")
            self.alerts.append(f"{datetime.now()}: {e}")
        finally:
            self.running = False
            loop.close()

    async def _async_loop(self):
        async with aiohttp.ClientSession() as session:
            while self.running:
                got_429 = False
                for token in WATCH_TOKENS:
                    if not self.running:
                        break
                    try:
                        price = await self._get_price(session, token["address"])
                        self.last_prices[token["symbol"]] = price
                        logger.info(f"{token['symbol']}: ${price:.8f}")
                    except RateLimited as e:
                        got_429 = True
                        logger.warning(f"{token['symbol']}: rate limited")
                    except Exception as e:
                        logger.error(f"{token['symbol']}: {e}")
                        self.alerts.append(f"{datetime.now()}: {e}")
                self._check_count += 1
                wait = CHECK_INTERVAL + (BACKOFF_ON_429 if got_429 else 0)
                await asyncio.sleep(wait)

    async def _get_price(self, session, token_address):
        url = DEXSCREENER_URL + token_address
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
            if resp.status == 429:
                raise RateLimited("429")
            if resp.status == 200:
                data = await resp.json()
                pairs = data.get("pairs") or []
                if not pairs:
                    raise Exception("No pairs")
                best = max(pairs, key=lambda p: float((p.get("liquidity") or {}).get("usd", 0) or 0))
                price = float(best.get("priceUsd", 0) or 0)
                if price <= 0:
                    raise Exception("Price=0")
                return price
            raise Exception(f"HTTP {resp.status}")


class RateLimited(Exception):
    pass


monitor = CoinMonitor()
