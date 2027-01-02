import time, types
import pytest
import brain4.smart_scanner as ss
from agents.scanner_agent import ScannerAgent
from execution.paper_portfolio import PaperPortfolio
import watcher

def decision(**sc):
    base = {"liquidity_usd": 100000, "price_change_h1": 2.0, "age_hours": 48.0}
    base.update(sc)
    return types.SimpleNamespace(agent_findings=[{"agent": "scanner", "status": "OK", "scores": base}])

def test_falling_young_and_unknown_age_blocked():
    assert ss._quality_block(decision()) is None
    assert ss._quality_block(decision(price_change_h1=-68.5)) == "falling_knife"
    assert ss._quality_block(decision(age_hours=1.0)) == "too_young"
    assert ss._quality_block(decision(age_hours=None)) == "age_unknown"

def test_scanner_age_uses_oldest_pool(monkeypatch):
    now = time.time()
    pairs = [{"chainId": "solana", "liquidity": {"usd": 9e5}, "pairCreatedAt": (now - 3600) * 1000},
             {"chainId": "solana", "liquidity": {"usd": 1}, "pairCreatedAt": (now - 72 * 3600) * 1000}]
    resp = types.SimpleNamespace(status_code=200, raise_for_status=lambda: None, json=lambda: {"pairs": pairs})
    monkeypatch.setattr("agents.scanner_agent.requests.get", lambda *a, **k: resp)
    assert round(ScannerAgent().analyze("m", {}).scores["age_hours"]) == 72

def test_prefilter(monkeypatch):
    now = time.time()
    def pair(m, liq=1e5, h1=1.0, age=48):
        return {"baseToken": {"address": m}, "liquidity": {"usd": liq}, "priceChange": {"h1": h1},
                "pairCreatedAt": (now - age * 3600) * 1000}
    data = [pair("ok"), pair("thin", liq=100), pair("dump", h1=-40), pair("pump", h1=90), pair("new", age=1)]
    resp = types.SimpleNamespace(raise_for_status=lambda: None, json=lambda: data)
    monkeypatch.setattr(ss.requests, "get", lambda *a, **k: resp)
    assert ss.prefilter(["ok", "thin", "dump", "pump", "new", "nodata"]) == ["ok"]

def test_smaller_size_below_start(tmp_path):
    d = types.SimpleNamespace(risk_gate="PASS", decision="BUY_CANDIDATE", token_address="t", symbol="T")
    def buy(name, cash):
        pf = PaperPortfolio(state_path=str(tmp_path / name), trades_path=str(tmp_path / (name + "l")))
        pf.state["cash"] = cash
        return pf.open_position(d, 1.0, 1e6)["position"]["filled_notional"]
    assert round(buy("a", 1000.0), 2) == 80.0
    assert round(buy("b", 800.0), 2) == 32.0

class Store:
    def __init__(self): self.d = {}
    def get(self, k): return self.d.get(k, (None, None))
    def put(self, k, v): self.d[k] = (v, time.time())

def test_stops_checked_while_search_runs(tmp_path, monkeypatch):
    import threading
    monkeypatch.chdir(tmp_path)
    release, started = threading.Event(), []
    def slow():
        started.append(1); release.wait(5)
    w = watcher.Watcher(Store(), price_fn=lambda t: 1.0, cycle_fn=slow, background=True)
    checks = []
    original = w.watch
    w.watch = lambda: checks.append(1) or original()
    t0 = time.time()
    w.step(); w.step(); w.step()
    assert time.time() - t0 < 2 and len(checks) == 3 and len(started) == 1
    release.set(); w.worker.join(2); w.step()
    assert w.worker is None

def test_search_does_not_undo_a_stop(tmp_path, monkeypatch):
    """Сторож продал позицию во время поиска: поиск не должен вернуть её обратно."""
    monkeypatch.chdir(tmp_path)
    from brain4 import autonomy
    d = types.SimpleNamespace(risk_gate="PASS", decision="BUY_CANDIDATE", token_address="t", symbol="T")
    PaperPortfolio().open_position(d, 1.0, 1e6)
    def scan(limit):
        PaperPortfolio().evaluate_exits({"t": 0.5})
        return []
    autonomy.cycle(scan_fn=scan, refresh_fn=lambda pf: ({}, [], pf.record_equity()),
                   evaluate_fn=lambda: None, digest_fn=lambda: {})
    assert PaperPortfolio().state["positions"] == {}

@pytest.mark.parametrize("price", [0.8, 1.3])   # стоп-лосс и тейк-профит
def test_no_rebuy_right_after_exit(tmp_path, price):
    d = types.SimpleNamespace(risk_gate="PASS", decision="BUY_CANDIDATE", token_address="t", symbol="T")
    pf = PaperPortfolio(state_path=str(tmp_path / "s"), trades_path=str(tmp_path / "t"))
    pf.open_position(d, 1.0, 1e6)
    assert pf.evaluate_exits({"t": price})[0]["ok"]
    assert pf.open_position(d, price, 1e6)["reason"] == "cooldown_after_exit"
    assert pf.open_position(d, price, 1e6, ts=time.time() + 7 * 3600)["ok"]


def _fake_get(gecko_ok=True):
    from brain4 import smart_scanner as ss

    class R:
        def __init__(self, data): self.data = data
        def raise_for_status(self): pass
        def json(self): return self.data

    def get(url, **kw):
        if url == ss.GECKO_URL:
            if not gecko_ok:
                raise ConnectionError("down")
            ids = ["solana_G1", "solana_So11111111111111111111111111111111111111112", "solana_B1"]
            return R({"data": [{"relationships": {"base_token": {"data": {"id": i}}}} for i in ids]})
        if url == ss.JUP_URL:
            ok = {"id": "J1", "symbol": "DOG", "mcap": 1e6, "organicScoreLabel": "medium", "tags": ["meme"]}
            return R([ok, dict(ok, id="big", mcap=5e7), dict(ok, id="stock", tags=["stocks"]),
                      dict(ok, id="low", organicScoreLabel="low"), dict(ok, id="usd", symbol="sUSD")])
        name = "B" if url == ss.BOOSTS_URL else "P"
        return R([{"chainId": "solana", "tokenAddress": name + "1"},
                  {"chainId": "base", "tokenAddress": "nope"}])
    return ss, get


def test_candidates_takes_turns_between_sources(monkeypatch):
    ss, get = _fake_get()
    monkeypatch.setattr(ss.requests, "get", get)
    assert ss.candidates() == ["G1", "J1", "B1", "P1"]


def test_candidates_survives_gecko_outage(monkeypatch):
    ss, get = _fake_get(gecko_ok=False)
    monkeypatch.setattr(ss.requests, "get", get)
    assert ss.candidates() == ["J1", "B1", "P1"]
