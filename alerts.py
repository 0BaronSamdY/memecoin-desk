"""Уведомления сторожа в Telegram: сделки нового бота и сбои проверки.

Настройки только из переменных окружения TELEGRAM_BOT_TOKEN и TELEGRAM_CHAT_ID.
Имена намеренно не TG_*: их читает старый memecoin_desk.py со своим отдельным
счётом, и сделки двух ботов смешались бы в одном чате."""
import json, math, os, time

import requests

API = "https://api.telegram.org/bot%s/sendMessage"
TRADES = "paper2_trades.jsonl"
STATE = "paper2_state.json"
CURSOR = "watch:telegram"
FAILS_BEFORE_ALERT = 3      # подряд неудачных проверок (примерно минута на каждую)
NO_PRICE_SEC = 600          # позиция без цены дольше этого = никто не следит за стопом
GAP_SEC = 600               # перерыв в работе, о котором стоит сообщить

REASONS = {"take_profit": "цель достигнута", "stop_loss": "сработал стоп",
           "trailing_stop": "сработал скользящий стоп"}


def _clean(text):
    return " ".join(str(text or "?").split())[:40]


def _price(p):
    if not p or p <= 0:
        return "?"
    digits = 4 if p >= 1 else 3 - math.floor(math.log10(p))
    return "$%.*f" % (digits, p)


def _money(v, sign=False):
    mark = "−" if v < 0 else ("+" if sign else "")
    return "%s$%.2f" % (mark, abs(v))


def _span(sec):
    m = max(1, int(sec // 60))
    days, rest = divmod(m, 1440)
    h, m = divmod(rest, 60)
    if days:
        return "%d д %d ч" % (days, h)
    return "%d ч %d мин" % (h, m) if h else "%d мин" % m


def _account():
    """(капитал, число открытых позиций) из сохранённого счёта."""
    try:
        with open(STATE, encoding="utf-8") as fh:
            st = json.load(fh)
        pos = st["positions"].values()
        eq = st["cash"] + sum(p["qty"] * (p.get("last_price") or p["entry_exec"]) for p in pos)
        return eq, len(pos)
    except (OSError, ValueError, KeyError):
        return None


def _trades():
    if not os.path.exists(TRADES):
        return []
    out = []
    with open(TRADES, encoding="utf-8") as fh:
        for line in fh:
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if isinstance(rec, dict) and rec.get("kind") in ("OPEN", "CLOSE") and rec.get("ts"):
                out.append(rec)
    return out


def trade_text(rec, opened_at=None, account=None):
    sym = _clean(rec.get("symbol"))
    if rec["kind"] == "OPEN":
        lines = ["🔵 Открыта сделка: %s" % sym,
                 "Сумма: %s" % _money(rec.get("notional") or 0),
                 "Цена входа: %s" % _price(rec.get("exec_price"))]
    else:
        pnl = rec.get("realized_pnl") or 0
        pct = rec.get("return_pct") or 0
        lines = ["%s Закрыта сделка: %s" % ("🟢" if pnl >= 0 else "🔴", sym),
                 "Результат: %s (%s%.1f%%)" % (_money(pnl, True), "−" if pct < 0 else "+", abs(pct)),
                 "Причина: %s" % REASONS.get(rec.get("reason"), _clean(rec.get("reason")))]
        if opened_at:
            lines.append("Держали: %s" % _span(rec["ts"] - opened_at))
    if account:
        lines.append("Капитал: %s, открытых позиций: %d" % (_money(account[0]), account[1]))
    lines.append("Бумажная торговля")
    return "\n".join(lines)


class Alerts:
    """Сбой Telegram никогда не мешает сторожу: send возвращает False, а не ошибку."""
    def __init__(self, store, post=None, clock=time.time):
        self.store = store
        self.post = post or requests.post
        self.clock = clock
        self.token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
        self.chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
        self.enabled = bool(self.token and self.chat)
        self.status = "not_sent_yet" if self.enabled else "off"
        self.cursor = None
        self.fails = 0
        self.fail_since = None
        self.fail_told = False
        self.gap = 0
        self.no_price = {}      # id позиции -> [с какого времени, сообщили ли]

    def send(self, text):
        if not self.enabled:
            return False
        try:
            r = self.post(API % self.token, timeout=10, json={
                "chat_id": self.chat, "text": text,
                "link_preview_options": {"is_disabled": True}})
            self.status = "ok" if r.status_code == 200 else "http_%d" % r.status_code
        except Exception as e:
            # только тип ошибки: в тексте есть адрес запроса, а в нём токен
            self.status = type(e).__name__
        if self.status != "ok":
            print("[telegram] not sent:", self.status)
        return self.status == "ok"

    def trades(self):
        """Шлёт сделки новее отметки. Отметка в базе, поэтому перезапуск не даёт повторов."""
        if not self.enabled:
            return
        if self.cursor is None:
            saved, _ = self.store.get(CURSOR)
            if saved is None:
                # первое включение: старые сделки не пересказываем
                now = self.clock()
                if not self.send("✅ Уведомления Memecoin Desk включены.\n"
                                 "Буду писать о сделках и о сбоях сторожа."):
                    return
                self._save(now)
                return
            self.cursor = saved["ts"]
        recs = _trades()
        opened = {r.get("position_id"): r["ts"] for r in recs if r["kind"] == "OPEN"}
        fresh = [r for r in recs if r["ts"] > self.cursor]
        for i, rec in enumerate(fresh):
            # капитал известен только на текущий момент, поэтому лишь в последнем сообщении
            account = _account() if i == len(fresh) - 1 else None
            if not self.send(trade_text(rec, opened.get(rec.get("position_id")), account)):
                return
            self._save(rec["ts"])

    def _save(self, ts):
        self.cursor = ts
        self.store.put(CURSOR, {"ts": ts})

    def failed(self, error):
        self.fails += 1
        self.fail_since = self.fail_since or self.clock()
        if self.fails >= FAILS_BEFORE_ALERT and not self.fail_told:
            self.fail_told = self.send(
                "🚨 Сторож не работает: проверки заканчиваются ошибкой уже %s (%s).\n"
                "Стопы и цели сейчас могут не срабатывать. Напишу, когда всё восстановится."
                % (_span(self.clock() - self.fail_since), error))

    def recovered(self):
        if self.fail_told and not self.send(
                "✅ Сторож снова проверяет позиции. Перерыв: %s." % _span(self.clock() - self.fail_since)):
            return
        self.fails, self.fail_since, self.fail_told = 0, None, False
        if self.gap and self.send(
                "⚠️ Сторож не работал %s и только что запустился снова.\n"
                "Всё это время стопы и цели не проверялись." % _span(self.gap)):
            self.gap = 0

    def silence(self, last_alive):
        """Запоминает перерыв с последней отметки «жив» прошлого запуска."""
        gap = self.clock() - (last_alive or self.clock())
        if self.enabled and gap > GAP_SEC:
            self.gap = gap

    def prices(self, positions, prices):
        """Главный риск: позиция открыта, а цены нет, и стоп молча не проверяется."""
        now = self.clock()
        self.no_price = {k: v for k, v in self.no_price.items() if k in positions}
        for pid, pos in positions.items():
            sym = _clean(pos.get("symbol"))
            if prices.get(pos["token"]):
                seen = self.no_price.get(pid)
                if not seen or not seen[1] or self.send("✅ %s: цена снова есть, стоп проверяется." % sym):
                    self.no_price.pop(pid, None)
                continue
            seen = self.no_price.setdefault(pid, [now, False])
            if not seen[1] and now - seen[0] >= NO_PRICE_SEC:
                seen[1] = self.send("🚨 %s: нет цены уже %s.\nПозиция открыта, но стоп и цель "
                                    "не проверяются." % (sym, _span(now - seen[0])))
