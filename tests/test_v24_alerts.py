import json, os, shutil, sys, tempfile, time, unittest
from types import SimpleNamespace as NS
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import alerts, watcher
from execution.paper_portfolio import PaperPortfolio
from tests.test_v22_watcher import MemStore

SECRET = "123:SECRET"


class AlertsTest(unittest.TestCase):
    def setUp(self):
        self.old, self.tmp = os.getcwd(), tempfile.mkdtemp()
        os.chdir(self.tmp)
        env = mock.patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": SECRET, "TELEGRAM_CHAT_ID": "42"})
        env.start(); self.addCleanup(env.stop)
        self.sent, self.code, self.now = [], 200, time.time()
        self.store = MemStore()

    def tearDown(self):
        os.chdir(self.old)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def post(self, url, json, timeout):
        if self.code == 200:
            self.sent.append(json["text"])
        return NS(status_code=self.code)

    def alerts(self):
        return alerts.Alerts(self.store, post=self.post, clock=lambda: self.now)

    def watcher(self, price=None, cycle=lambda: None):
        w = watcher.Watcher(self.store, price_fn=lambda t: price, cycle_fn=cycle)
        w.alerts = self.alerts()
        return w

    def buy(self):
        d = NS(risk_gate="PASS", decision="BUY_CANDIDATE", token_address="T", symbol="ABC")
        self.assertTrue(PaperPortfolio().open_position(d, 0.00123, 1_000_000)["ok"])

    def test_open_and_close_once_even_after_restart(self):
        self.watcher(cycle=self.buy).step()          # первое включение, затем покупка в цикле
        self.assertIn("включены", self.sent[0])
        self.assertIn("Открыта сделка: ABC", self.sent[1])
        self.assertEqual(len(self.sent), 2)
        self.watcher(price=0.0010).step()
        self.assertEqual(len(self.sent), 3)
        self.assertIn("Закрыта сделка: ABC", self.sent[2])
        self.assertIn("Результат: −$", self.sent[2])
        self.assertIn("сработал стоп", self.sent[2])
        self.watcher().step()
        self.assertEqual(len(self.sent), 3)

    def test_undelivered_trade_is_sent_later(self):
        self.watcher(cycle=self.buy).step()
        self.code = 500
        w = self.watcher(price=0.0010)
        self.assertTrue(w.step())                    # сбой Telegram не мешает закрыть сделку
        self.assertEqual(PaperPortfolio().state["positions"], {})
        self.code = 200
        w.step()
        self.assertIn("Закрыта сделка", self.sent[-1])

    def test_old_trades_are_not_retold(self):
        self.buy()
        self.now = time.time()
        self.watcher(price=0.00123).step()
        self.assertEqual(len(self.sent), 1)

    def test_failure_alert_once_then_recovery(self):
        a = self.alerts()
        a.failed("OSError"); a.failed("OSError")
        self.assertEqual(self.sent, [])
        a.failed("OSError"); a.failed("OSError")
        self.assertEqual(len(self.sent), 1)
        a.recovered(); a.recovered()
        self.assertEqual(len(self.sent), 2)

    def test_position_without_price(self):
        self.buy()
        w = self.watcher()
        w.step()
        self.now += 601
        w.step(); w.step()
        lost = [t for t in self.sent if "нет цены" in t]
        self.assertEqual(len(lost), 1)
        w.price_fn = lambda t: 0.00123
        w.step(); w.step()
        self.assertEqual(len([t for t in self.sent if "цена снова есть" in t]), 1)

    def test_long_downtime_reported_after_restart(self):
        self.watcher().step()
        for down, expected in ((120, 0), (7200, 1)):
            self.now = time.time() + down
            w = self.watcher()
            w.step(); w.alerts.recovered(); w.alerts.recovered()
            self.assertEqual(len([t for t in self.sent if "не работал" in t]), expected)

    def test_token_never_printed(self):
        def boom(url, **k):
            raise OSError(url)
        a = alerts.Alerts(self.store, post=boom)
        with mock.patch("builtins.print") as p:
            self.assertFalse(a.send("x"))
        self.assertNotIn("SECRET", str(p.call_args_list) + a.status)

    def test_off_without_variables(self):
        with mock.patch.dict(os.environ, {"TELEGRAM_CHAT_ID": ""}):
            w = self.watcher(cycle=self.buy)
        self.assertTrue(w.step())
        for _ in range(4):
            w.alerts.failed("OSError")
        self.assertEqual((self.sent, w.alerts.status), ([], "off"))


if __name__ == "__main__":
    unittest.main()
