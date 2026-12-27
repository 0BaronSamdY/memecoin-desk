import json, os, shutil, tempfile, time, unittest
import watcher


class MemStore:
    def __init__(self):
        self.d = {}
    def get(self, key):
        v = self.d.get(key)
        return (json.loads(v[0]), v[1]) if v else (None, None)
    def put(self, key, value):
        self.d[key] = (json.dumps(value), time.time())


class WatcherTest(unittest.TestCase):
    def setUp(self):
        self.old = os.getcwd()
        self.tmp = tempfile.mkdtemp()
        os.chdir(self.tmp)

    def tearDown(self):
        os.chdir(self.old)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _state(self):
        pos = {"id": "p1", "token": "T", "symbol": "ABC", "qty": 80.0, "entry_exec": 1.0,
               "filled_notional": 80.0, "unfilled_notional": 0.0, "fees_paid": 0.2, "ts": time.time(),
               "last_price": 1.0, "tp": 1.2, "sl": 0.94, "status": "FILLED"}
        st = {"balance_initial": 1000.0, "cash": 919.8, "positions": {"p1": pos}, "realized_pnl": 0.0,
              "day": time.strftime("%Y-%m-%d"), "day_realized": 0.0, "equity": []}
        with open("paper2_state.json", "w") as fh:
            json.dump(st, fh)

    def _load(self):
        with open("paper2_state.json") as fh:
            return json.load(fh)

    def test_stop_closes_and_survives_restart(self):
        self._state()
        store = MemStore()
        w = watcher.Watcher(store, price_fn=lambda t: 0.9, cycle_fn=lambda: None)
        self.assertTrue(w.step())
        self.assertEqual(self._load()["positions"], {})
        os.remove("paper2_state.json")          # перезапуск Render стирает диск
        self._state()                            # и возвращает старую копию из репозитория
        watcher.Watcher(store, price_fn=lambda t: None, cycle_fn=lambda: None).step()
        self.assertEqual(self._load()["positions"], {})

    def test_quiet_check_adds_no_equity_point(self):
        self._state()
        w = watcher.Watcher(MemStore(), price_fn=lambda t: 1.01, cycle_fn=lambda: None)
        w.step(); w.step()
        self.assertEqual(self._load()["equity"], [])

    def test_only_newest_instance_acts(self):
        self._state()
        store = MemStore()
        calls = []
        old = watcher.Watcher(store, price_fn=lambda t: None, cycle_fn=lambda: calls.append(1))
        old.step()
        new = watcher.Watcher(store, price_fn=lambda t: None, cycle_fn=lambda: calls.append(2))
        new.step()
        self.assertFalse(old.step())
        self.assertEqual(calls, [1])             # новый не повторяет цикл раньше срока

    def test_database_down_writes_nothing(self):
        self._state()
        class Down(MemStore):
            def put(self, k, v):
                raise OSError("down")
        w = watcher.Watcher(Down(), price_fn=lambda t: 0.5, cycle_fn=lambda: None)
        with self.assertRaises(OSError):
            w.step()
        self.assertIn("p1", self._load()["positions"])
