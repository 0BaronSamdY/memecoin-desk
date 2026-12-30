"""Сторож PAPER на Render: каждую минуту проверяет стоп/цель, раз в 10 минут
запускает полный цикл бота. Состояние хранится в Supabase (таблица md_kv),
поэтому переживает перезапуск. Реальной торговли нет.

Хозяин счёта один: тот, кто записан в watch:owner. Без базы сторож ничего не пишет."""
import base64, gzip, hashlib, json, os, threading, time, uuid

import alerts
import db

CHECK_SEC = 60
CYCLE_SEC = 600
SYNC_SEC = 600       # как часто сохранять состояние без сделок
OWNER_STALE_SEC = 600
# файл -> сколько последних строк хранить (None = файл целиком)
FILES = {
    "paper2_state.json": None,
    "paper2_trades.jsonl": 1000,
    "v4_decision_log.jsonl": 600,
    os.path.join("monitoring", "daily_log.jsonl"): 400,
    "learning_report.json": None,
    "strategy_versions.json": None,
    "live_readiness.json": None,
}

STATUS = {"enabled": False, "active": False, "db": "not_checked", "hint": None,
          "last_check": None, "last_cycle": None, "open": None, "error": None,
          "telegram": "off"}


class Store:
    """Ключ-значение в md_kv. Ошибки базы не глотаются."""
    def __init__(self):
        self._conn = None

    def _run(self, q, args, fetch=False):
        try:
            if self._conn is None or getattr(self._conn, "closed", False):
                self._conn = db._connect()
            c = self._conn.cursor()
            c.execute(q, args)
            out = c.fetchall() if fetch else None
            c.close()
            return out
        except Exception:
            try:
                if self._conn:
                    self._conn.close()
            except Exception:
                pass
            self._conn = None
            raise

    def get(self, key):
        r = self._run("select value, updated from md_kv where key=%s", (key,), True)
        if not r:
            return None, None
        v = r[0][0]
        return (json.loads(v) if isinstance(v, str) else v), r[0][1]

    def put(self, key, value):
        self._run("insert into md_kv(key,value,updated) values(%s,%s::jsonb,%s) "
                  "on conflict(key) do update set value=excluded.value, updated=excluded.updated",
                  (key, json.dumps(value), time.time()))


def _key(path):
    return "watch:" + path.replace(os.sep, "/")


def _read(path, keep):
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    if keep:
        text = "".join(text.splitlines(True)[-keep:])
    return text


class Watcher:
    def __init__(self, store, price_fn=None, cycle_fn=None, background=False):
        self.store = store
        self.me = uuid.uuid4().hex
        self.price_fn = price_fn or _price
        self.cycle_fn = cycle_fn or _full_cycle
        self.restored = False
        self.hashes = {}
        self.last_cycle = 0.0
        self.last_sync = 0.0
        self.alerts = alerts.Alerts(store)
        self.standby = False
        self.background = background   # поиск в отдельном потоке, стопы не ждут
        self.worker = None
        self.worker_error = None

    def claim(self):
        self.store.put("watch:owner", {"id": self.me})

    def is_owner(self):
        v, updated = self.store.get("watch:owner")
        if v and v.get("id") == self.me:
            return True
        # хозяин пропал (например, неудачный деплой): забираем счёт обратно
        if not v or time.time() - (updated or 0) > OWNER_STALE_SEC:
            self.alerts.silence(updated)
            self.claim()
            self.restored = False
            return True
        return False

    def restore(self):
        from execution.paper_portfolio import ACCOUNT_LOCK
        with ACCOUNT_LOCK:
            self._restore()

    def _restore(self):
        for path in FILES:
            v, _ = self.store.get(_key(path))
            if v is None:
                continue
            text = gzip.decompress(base64.b64decode(v["gz"])).decode("utf-8")
            if os.path.dirname(path):
                os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
            self.hashes[path] = hashlib.sha256(text.encode()).hexdigest()
        meta, _ = self.store.get("watch:meta")
        self.last_cycle = (meta or {}).get("last_cycle", 0.0)
        self.restored = True

    def sync(self):
        for path, keep in FILES.items():
            text = _read(path, keep)
            if text is None:
                continue
            digest = hashlib.sha256(text.encode()).hexdigest()
            if self.hashes.get(path) == digest:
                continue
            packed = base64.b64encode(gzip.compress(text.encode("utf-8"))).decode("ascii")
            self.store.put(_key(path), {"gz": packed})
            self.hashes[path] = digest
        self.store.put("watch:meta", {"last_cycle": self.last_cycle})
        self.last_sync = time.time()

    def watch(self):
        """Только цены и выходы. Точку графика пишем лишь при закрытии."""
        from execution.paper_portfolio import PaperPortfolio, ACCOUNT_LOCK
        prices = {}
        for pos in list(PaperPortfolio().state["positions"].values()):
            p = self.price_fn(pos["token"])
            if p:
                prices[pos["token"]] = p
        with ACCOUNT_LOCK:
            pf = PaperPortfolio()   # свежий счёт: пока брали цены, мог пройти поиск
            self.alerts.prices(dict(pf.state["positions"]), prices)
            closed = []
            if prices:
                pf.mark(prices)
                closed = [c for c in pf.evaluate_exits(prices) if c.get("ok")]
                if closed:
                    pf.record_equity(prices)
            STATUS["open"] = len(pf.state["positions"])
        return closed

    def _cycle_job(self):
        try:
            self.cycle_fn()
        except Exception as e:
            self.worker_error = e

    def _after_cycle(self):
        if self.is_owner() and self.restored:
            self.sync()
            self.alerts.trades()

    def _cycle(self):
        if self.worker is not None:
            if self.worker.is_alive():
                return
            self.worker = None
            err, self.worker_error = self.worker_error, None
            if err:
                raise err
            self._after_cycle()
        if time.time() - self.last_cycle >= CYCLE_SEC:
            self.last_cycle = time.time()
            if self.background:
                self.worker = threading.Thread(target=self._cycle_job, daemon=True)
                self.worker.start()
            else:
                self.cycle_fn()
                self._after_cycle()
        elif time.time() - self.last_sync >= SYNC_SEC:
            self.sync()

    def step(self):
        if not self.restored:
            _, alive = self.store.get("watch:owner")
            self.alerts.silence(alive)
            self.claim()
            self.restore()
        self.standby = not self.is_owner()
        if self.standby:
            STATUS.update(active=False, db="ok")
            return False
        if not self.restored:
            self.restore()
        self.claim()  # отметка «жив»
        closed = self.watch()
        STATUS.update(active=True, db="ok", last_check=time.time(), error=None)
        if closed:
            self.sync()
        self.alerts.trades()  # после sync: сообщаем только о сохранённых сделках
        self._cycle()
        STATUS["last_cycle"] = self.last_cycle
        return True

    def run(self):
        while True:
            try:
                if self.step():
                    self.alerts.recovered()
            except Exception as e:
                # только тип ошибки: в тексте могут быть адрес и логин базы
                STATUS.update(active=False, db="error", error=type(e).__name__)
                print("[watcher] error:", type(e).__name__)
                if not self.standby:  # счёт ведёт другой экземпляр, он и сообщит
                    self.alerts.failed(type(e).__name__)
            STATUS["telegram"] = self.alerts.status
            time.sleep(CHECK_SEC)


_agent = None

def _price(token):
    global _agent
    if _agent is None:
        from agents.scanner_agent import ScannerAgent
        _agent = ScannerAgent()
    f = _agent.safe_run(token, {})
    return (f.scores or {}).get("price_usd") if f.status == "OK" else None


def _full_cycle():
    """Тот же один цикл, что раньше запускал GitHub."""
    from core import feature_flags as FF
    from brain4 import autonomy
    FF.V4_AUTONOMY = True
    autonomy.main(["--once"])


def _hint():
    url = db.URL
    if "@db." in url and ".supabase.co" in url:
        return "use_session_pooler"
    return None


def start():
    """Запуск из app.py. Выключить: переменная WATCHER=off."""
    if os.environ.get("WATCHER", "").strip().lower() == "off":
        return False
    if not db.URL or not db.DRIVER:
        STATUS["db"] = "not_configured"
        return False
    STATUS.update(enabled=True, hint=_hint())
    w = Watcher(Store(), background=True)
    threading.Thread(target=w.run, daemon=True).start()
    print("[watcher] started")
    return True
